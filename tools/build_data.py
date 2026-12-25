#!/usr/bin/env python3
"""Convert the three gridfinder files into this mirror's cloud-native files.

    python3 tools/build_data.py --work ../gridfinder-work [--only grid,low-voltage,targets]
                                [--memory 30GB] [--threads 16]

Input: <work>/raw/{grid.gpkg,lv.tif,targets.tif} (tools/fetch.py). Output,
under <work>/publish/ (the bucket's layout, tools/gridfinder.py names it):

    grid/gridfinder-grid.parquet     every line, GeoParquet 1.1, Hilbert-sorted
    grid/gridfinder-grid.pmtiles     vector tiles of the lines (layer `grid`)
    low-voltage/lv.tif               lv.tif as a COG, values and grid unchanged
    low-voltage/lv-visual.tif        lv classes, paletted, Web Mercator COG
    targets/targets.tif              targets.tif as a COG, values and grid unchanged
    targets/targets-visual.tif       targets, paletted, Web Mercator COG

and tools/build_report.json (counts, lengths, extents, statistics, class
counts, sizes and checksums), which tools/make_catalog.py reads.

The grid keeps the upstream `fid` and `source` and every geometry as it is;
it adds `length_km` (geodesic length on the WGS 84 ellipsoid, DuckDB
ST_Length_Spheroid) and the GeoParquet `bbox` covering column. The data COGs
keep each upstream pixel value, nodata value and grid (lv.tif stays in World
Mollweide, targets.tif in WGS 84). The visual COGs are pictures for maps.

Every output is written and checked under <work>/tmp, and moves into
<work>/publish (and the report is written) only after the guards of every
requested collection pass, so a failed run leaves the previous files and
report, and nothing half-built, where tools/upload_data.py looks.

Guards: each raw file's md5 equals the one tools/upstream.json records for the
mirrored record (so a build cannot label new files with an old record); the
GeoPackage has
one layer `grid` of LineStrings with unique fids, no null or empty geometry,
and only the `source` values in tools/gridfinder.py; the row count written
equals the count read; lv.tif is one Float32 band with nodata 0 and no
negative value; targets.tif is one Byte band with nodata 0 whose only valid
value is 1; each COG passes GDAL's COG layout check and embeds band
statistics.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gridfinder as gf  # noqa: E402
from fetch import md5_file  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "tools" / "build_report.json"
ROW_GROUP = 65536
TILE_ARGS = ["-Z0", "-z11", "--simplification=4", "--drop-smallest-as-needed",
             "--maximum-tile-bytes=1000000"]
TILE_COLUMNS = ["fid", "source"]
LV_QUANTILES = (0.01, 0.05, 0.25, 0.5, 0.75, 0.9, 0.95, 0.99, 0.999)


def file_multihash(path: Path) -> str:
    """sha2-256 multihash, hex, as file:checksum wants it."""
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return "1220" + h.hexdigest()


def q(path: Path) -> str:
    return "'" + str(path).replace("'", "''") + "'"


def connect(memory: str, threads: int, tmp: Path):
    import duckdb

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial")
    # DuckDB 2 reads coordinates in the CRS's axis order unless told otherwise;
    # the spheroid length wants x = longitude.
    con.execute(f"SET memory_limit='{memory}'; SET threads={threads}; "
                f"SET temp_directory='{tmp}'; SET preserve_insertion_order=false; "
                "SET geometry_always_xy = true")
    return con


def fileinfo(path: Path) -> dict:
    return {"file:size": path.stat().st_size, "file:checksum": file_multihash(path)}


# --------------------------------------------------------------------- grid

def geo_metadata(bbox: list[float]) -> str:
    """GeoParquet 1.1 metadata with the bbox covering (CRS omitted: OGC:CRS84,
    the lon/lat order of the upstream EPSG:4326 coordinates)."""
    return json.dumps({
        "version": "1.1.0", "primary_column": "geometry",
        "columns": {"geometry": {
            "encoding": "WKB", "geometry_types": ["LineString"], "bbox": bbox,
            "covering": {"bbox": {k: ["bbox", k] for k in ("xmin", "ymin", "xmax", "ymax")}}}}})


def grid_guards(con, gpkg: Path) -> dict:
    layers = subprocess.run(["ogrinfo", "-q", "-ro", str(gpkg)], capture_output=True,
                            text=True, check=True).stdout
    names = [ln.split(":", 1)[1].split("(")[0].strip() for ln in layers.splitlines()
             if ln.strip()[:1].isdigit()]
    if names != ["grid"]:
        raise SystemExit(f"guard: {gpkg.name} layers are {names}, expected ['grid']")
    cols = [r[0] for r in con.execute(f"DESCRIBE SELECT * FROM ST_Read({q(gpkg)})").fetchall()]
    if sorted(cols) != ["fid", "geom", "source"]:
        raise SystemExit(f"guard: {gpkg.name} columns are {cols}")
    n, distinct, bad, nulls, empty = con.execute(
        f"SELECT count(*), count(DISTINCT fid), "
        f"count(*) FILTER (WHERE ST_GeometryType(geom)::VARCHAR <> 'LINESTRING'), "
        f"count(*) FILTER (WHERE geom IS NULL), count(*) FILTER (WHERE ST_IsEmpty(geom)) "
        f"FROM ST_Read({q(gpkg)})").fetchone()
    if n == 0 or distinct != n or bad or nulls or empty:
        raise SystemExit(f"guard: rows={n} distinct fid={distinct} non-LineString={bad} "
                         f"null={nulls} empty={empty}")
    sources = {r[0] for r in con.execute(
        f"SELECT DISTINCT source FROM ST_Read({q(gpkg)})").fetchall()}
    if sources != set(gf.GRID_SOURCES):
        raise SystemExit(f"guard: source values {sorted(map(str, sources))}, expected "
                         f"{sorted(gf.GRID_SOURCES)}: update the styles first")
    return {"rows_read": n}


def build_grid(con, raw: Path, pub: Path, tmp: Path) -> tuple[dict, dict[Path, Path]]:
    gpkg = raw / "grid.gpkg"
    guard = grid_guards(con, gpkg)
    dst = pub / gf.GRID_PARQUET
    stage = tmp / "grid_stage.parquet"
    con.execute(f"""COPY (SELECT fid::BIGINT AS fid, source::VARCHAR AS source,
                                 round(ST_Length_Spheroid(geom) / 1000, 4) AS length_km,
                                 geom AS geometry
                          FROM ST_Read({q(gpkg)}))
                    TO {q(stage)} (FORMAT parquet)""")
    ext = [float(v) for v in con.execute(
        f"SELECT min(ST_XMin(geometry)), min(ST_YMin(geometry)), max(ST_XMax(geometry)), "
        f"max(ST_YMax(geometry)) FROM {q(stage)}").fetchone()]
    box = "{'min_x': %r, 'min_y': %r, 'max_x': %r, 'max_y': %r}::BOX_2D" % tuple(ext)
    geo = geo_metadata(ext).replace("'", "''")
    tmp_out = tmp / dst.name
    # Hilbert order over the extent, then fid, so the bytes repeat.
    con.execute(f"""
        COPY (SELECT fid, source, length_km, ST_AsWKB(geometry) AS geometry,
                     struct_pack(xmin := ST_XMin(geometry)::DOUBLE,
                                 ymin := ST_YMin(geometry)::DOUBLE,
                                 xmax := ST_XMax(geometry)::DOUBLE,
                                 ymax := ST_YMax(geometry)::DOUBLE) AS bbox
              FROM {q(stage)}
              ORDER BY ST_Hilbert(geometry, {box}), fid)
        TO {q(tmp_out)} (FORMAT parquet, COMPRESSION zstd, COMPRESSION_LEVEL 9,
                         ROW_GROUP_SIZE {ROW_GROUP}, GEOPARQUET_VERSION 'NONE',
                         KV_METADATA {{geo: '{geo}'}})""")
    n_out = con.execute(f"SELECT count(*) FROM {q(tmp_out)}").fetchone()[0]
    if n_out != guard["rows_read"]:
        raise SystemExit(f"guard: wrote {n_out} rows, read {guard['rows_read']}")
    res = subprocess.run(["gpio", "check", "all", str(tmp_out)], capture_output=True, text=True)
    if res.returncode != 0:
        raise SystemExit(f"gpio check failed on {tmp_out}:\n{res.stdout}{res.stderr}")
    by_source = {r[0]: {"rows": r[1], "length_km": round(r[2], 1)} for r in con.execute(
        f"SELECT source, count(*), sum(length_km) FROM {q(tmp_out)} GROUP BY 1 ORDER BY 1"
    ).fetchall()}
    schema = [(r[0], r[1]) for r in con.execute(f"DESCRIBE SELECT * FROM {q(tmp_out)}").fetchall()]
    lmin, lmax = con.execute(f"SELECT min(length_km), max(length_km) FROM {q(tmp_out)}").fetchone()
    tiles_tmp, tiles = build_tiles(con, tmp_out, tmp)
    stage.unlink()
    info = {"rows": n_out, "bbox": [round(v, 6) for v in ext], "by_source": by_source,
            "length_km_range": [lmin, lmax], "schema": schema,
            "parquet": fileinfo(tmp_out), "pmtiles": tiles}
    return info, {tmp_out: dst, tiles_tmp: pub / gf.GRID_PMTILES}


def build_tiles(con, parquet: Path, tmp: Path) -> tuple[Path, dict]:
    """PMTiles of the lines, via FlatGeobuf (no spatial index, so the input
    order is kept)."""
    fgb = tmp / "grid.fgb"
    fgb.unlink(missing_ok=True)
    con.execute(f"COPY (SELECT {', '.join(TILE_COLUMNS)}, geometry "
                f"FROM {q(parquet)}) TO {q(fgb)} (FORMAT gdal, DRIVER 'FlatGeobuf', "
                "LAYER_CREATION_OPTIONS 'SPATIAL_INDEX=NO')")
    tmp_out = tmp / Path(gf.GRID_PMTILES).name
    cmd = ["tippecanoe", "-o", str(tmp_out), "--force", "-l", gf.TILE_LAYER, "-P",
           "--temporary-directory", str(tmp.resolve()), "--quiet",
           "--attribution", gf.TILE_ATTRIBUTION,
           "--name", "gridfinder power lines",
           "--description", "Predicted and OpenStreetMap power lines, gridfinder (Arderne et al. 2020)",
           *TILE_ARGS, str(fgb)]
    subprocess.run(cmd, check=True)
    fgb.unlink()
    set_center(tmp_out, *gf.MAP_CENTER)
    return tmp_out, {**fileinfo(tmp_out), "layer": gf.TILE_LAYER, "columns": TILE_COLUMNS,
                     **pmtiles_header(tmp_out), "args": TILE_ARGS}


def promote(moves: dict[Path, Path]) -> None:
    """Move checked files from <work>/tmp into <work>/publish (one filesystem,
    so each rename is atomic)."""
    for src, dst in moves.items():
        dst.parent.mkdir(parents=True, exist_ok=True)
        src.replace(dst)


def set_center(path: Path, lon: float, lat: float, zoom: int) -> None:
    """Tippecanoe puts the header's center on the busiest tile at maxzoom (a z11
    view of India here). Write a world-scale opening view into the fixed v3
    header (center_zoom at byte 118, center lon/lat as int32 1e-7 at 119 and
    123). The directories and tiles do not move."""
    with path.open("r+b") as f:
        if f.read(7) != b"PMTiles":
            raise SystemExit(f"{path} is not a PMTiles v3 archive")
        f.seek(118)
        f.write(bytes([zoom]) + struct.pack("<ii", round(lon * 1e7), round(lat * 1e7)))


def pmtiles_header(path: Path) -> dict:
    with path.open("rb") as f:
        h = f.read(127)
    if h[:7] != b"PMTiles":
        raise SystemExit(f"{path} is not a PMTiles v3 archive")
    minlon, minlat, maxlon, maxlat = (struct.unpack("<i", h[i:i + 4])[0] / 1e7
                                      for i in (102, 106, 110, 114))
    clon, clat = (struct.unpack("<i", h[i:i + 4])[0] / 1e7 for i in (119, 123))
    return {"minzoom": h[100], "maxzoom": h[101], "center_zoom": h[118],
            "center": [round(clon, 6), round(clat, 6)],
            "bounds": [round(minlon, 6), round(minlat, 6), round(maxlon, 6), round(maxlat, 6)]}


# ------------------------------------------------------------------ rasters

def gdal(*args: str) -> None:
    print("+ " + " ".join(args), flush=True)
    subprocess.run(list(args), check=True)


def cog_check(path: Path) -> None:
    """GDAL's own COG layout validation (osgeo_utils.samples.validate_cloud_optimized_geotiff
    is not always installed, so read the IMAGE_STRUCTURE LAYOUT GDAL writes)."""
    info = json.loads(subprocess.run(["gdalinfo", "-json", "-nomd", "-norat", "-noct", str(path)],
                                     capture_output=True, text=True, check=True).stdout)
    out = subprocess.run(["gdalinfo", str(path)], capture_output=True, text=True, check=True).stdout
    if "LAYOUT=COG" not in out:
        raise SystemExit(f"guard: {path} is not a COG (no LAYOUT=COG)")
    if not info["bands"][0].get("overviews"):
        raise SystemExit(f"guard: {path} has no overviews")


def raster_info(path: Path) -> dict:
    import rasterio

    with rasterio.open(path) as ds:
        tags = ds.tags(1)
        out = {
            "shape": [ds.height, ds.width], "transform": list(ds.transform)[:6],
            "crs_wkt": ds.crs.to_wkt(), "epsg": ds.crs.to_epsg(),
            "bounds": list(ds.bounds), "dtype": ds.dtypes[0], "nodata": ds.nodata,
            "block": list(ds.block_shapes[0]), "overviews": ds.overviews(1),
            "compression": ds.compression.value if ds.compression else None,
        }
        stats = {k.removeprefix("STATISTICS_").lower(): float(v) for k, v in tags.items()
                 if k.startswith("STATISTICS_")}
        if not {"minimum", "maximum", "mean", "stddev", "valid_percent"} <= set(stats):
            raise SystemExit(f"guard: {path} lacks embedded band statistics (gdal -stats)")
        out["statistics"] = stats
        try:
            from rasterio.warp import transform_bounds

            out["bbox_wgs84"] = [round(v, 6) for v in transform_bounds(
                ds.crs, "EPSG:4326", *ds.bounds, densify_pts=101)]
        except Exception:  # noqa: BLE001
            pass
    return {**out, **fileinfo(path)}


def blockwise(src: Path, fn, threads: int, size: int = 4096):
    """Run fn(array, window) over windows of src's band 1 in threads; returns
    the list of results in window order."""
    import rasterio
    from rasterio.windows import Window

    with rasterio.open(src) as s:
        w, h = s.width, s.height
    wins = [Window(c, r, min(size, w - c), min(size, h - r))
            for r in range(0, h, size) for c in range(0, w, size)]
    local = threading.local()

    def work(win):
        if not hasattr(local, "ds"):
            local.ds = rasterio.open(src)
        return fn(local.ds.read(1, window=win), win)

    with ThreadPoolExecutor(threads) as ex:
        return list(ex.map(work, wins))


def classify(src: Path, dst: Path, classes, colours: list[str], threads: int) -> dict:
    """src band 1 -> dst uint8 class index (0 = nodata) with a colour table.
    `classes(array)` maps valid pixels to 1..len(colours). Returns pixel
    counts per class."""
    import numpy as np
    import rasterio

    with rasterio.open(src) as s:
        prof = dict(driver="GTiff", dtype="uint8", count=1, width=s.width, height=s.height,
                    crs=s.crs, transform=s.transform, nodata=0, tiled=True, blockxsize=512,
                    blockysize=512, compress="deflate", bigtiff="yes")
        nodata = s.nodata
    lock = threading.Lock()
    counts = np.zeros(len(colours) + 1, np.int64)
    with rasterio.open(dst, "w", **prof) as d:
        d.write_colormap(1, {0: (0, 0, 0, 0), **{
            i + 1: tuple(int(c[j:j + 2], 16) for j in (1, 3, 5)) + (255,)
            for i, c in enumerate(colours)}})

        def fn(a, win):
            valid = a != nodata
            out = np.zeros(a.shape, np.uint8)
            out[valid] = classes(a[valid])
            with lock:
                d.write(out, 1, window=win)
            return np.bincount(out.ravel(), minlength=len(colours) + 1)

        for c in blockwise(src, fn, threads):
            counts += c
    return {str(i): int(v) for i, v in enumerate(counts) if i}


def visual_cog(class_tif: Path, out: Path, zoom: int, threads: int) -> None:
    """A paletted class raster -> Web Mercator COG on the GoogleMapsCompatible
    grid at `zoom`, nearest-neighbour warp, MODE overviews (a coarse cell
    takes the most common class among its valid pixels, so sparse classes
    stay visible at low zoom). out is a staging path under <work>/tmp."""
    gdal("gdal_translate", "-q", "-of", "COG", "-stats", "-co", "TILING_SCHEME=GoogleMapsCompatible",
         "-co", f"ZOOM_LEVEL={zoom}", "-co", "WARP_RESAMPLING=NEAREST",
         "-co", "OVERVIEW_RESAMPLING=MODE", "-co", "COMPRESS=DEFLATE",
         "-co", f"NUM_THREADS={threads}", "-co", "BIGTIFF=YES", str(class_tif), str(out))
    cog_check(out)
    out.with_name(out.name + ".aux.xml").unlink(missing_ok=True)


def data_cog(src: Path, out: Path, resampling: str, threads: int) -> None:
    """Upstream GeoTIFF -> COG with the same grid, values and nodata;
    DEFLATE without predictor (smallest of DEFLATE options for these files),
    512 px blocks, overviews, and GDAL statistics in the file. out is a
    staging path under <work>/tmp; same_values() checks it before promote()."""
    gdal("gdal_translate", "-q", "-of", "COG", "-stats", "-co", "COMPRESS=DEFLATE",
         "-co", "LEVEL=9", "-co", "PREDICTOR=NO", "-co", "BLOCKSIZE=512",
         "-co", f"RESAMPLING={resampling}", "-co", f"NUM_THREADS={threads}",
         "-co", "BIGTIFF=IF_SAFER", str(src), str(out))
    cog_check(out)
    out.with_name(out.name + ".aux.xml").unlink(missing_ok=True)


def same_values(a: Path, b: Path, threads: int) -> None:
    """Every pixel of b equals a (lossless conversion guard)."""
    import numpy as np
    import rasterio

    with rasterio.open(a) as x, rasterio.open(b) as y:
        if (x.shape, x.transform, x.crs, x.nodata, x.dtypes) != \
                (y.shape, y.transform, y.crs, y.nodata, y.dtypes):
            raise SystemExit(f"guard: {b} has another grid, CRS, nodata or type than {a}")
    other = threading.local()

    def fn(arr, win):
        if not hasattr(other, "ds"):
            other.ds = rasterio.open(b)
        return int(np.count_nonzero(arr != other.ds.read(1, window=win)))

    diff = sum(blockwise(a, fn, threads))
    if diff:
        raise SystemExit(f"guard: {diff} pixels of {b} differ from {a}")


def build_lv(raw: Path, pub: Path, tmp: Path, threads: int) -> tuple[dict, dict[Path, Path]]:
    import numpy as np
    import rasterio

    src = raw / "lv.tif"
    with rasterio.open(src) as s:
        if (s.count, s.dtypes[0], s.nodata) != (1, "float32", 0.0):
            raise SystemExit(f"guard: lv.tif is {s.count} band(s) of {s.dtypes[0]}, "
                             f"nodata {s.nodata}; expected 1 float32 band, nodata 0")
        if "Mollweide" not in s.crs.to_wkt():
            raise SystemExit("guard: lv.tif is no longer in World Mollweide")
    neg = sum(blockwise(src, lambda a, w: int(np.count_nonzero(a < 0) + np.isnan(a).sum()),
                        threads))
    if neg:
        raise SystemExit(f"guard: lv.tif has {neg} negative or NaN pixels")
    out, vis = tmp / Path(gf.LV_COG).name, tmp / Path(gf.LV_VISUAL).name
    data_cog(src, out, "AVERAGE", threads)
    same_values(src, out, threads)
    # Quantiles of the valid cells, from every 4th row and column.
    with rasterio.open(out) as ds:
        sample = ds.read(1, out_shape=(ds.height // 4, ds.width // 4),
                         resampling=rasterio.enums.Resampling.nearest)
    v = sample[sample != 0]
    quant = {f"{p:g}": round(float(x), 4) for p, x in zip(LV_QUANTILES,
                                                          np.quantile(v, LV_QUANTILES))}
    breaks = np.array(gf.LV_BREAKS, np.float32)
    cls = tmp / "lv_class.tif"
    counts = classify(out, cls, lambda a: np.digitize(a, breaks) + 1, list(gf.LV_COLOURS),
                      threads)
    visual_cog(cls, vis, gf.LV_VISUAL_ZOOM, threads)
    cls.unlink()
    info = {"data": raster_info(out), "visual": raster_info(vis),
            "quantiles": quant, "class_pixels": counts,
            "valid_pixels": int(sum(counts.values()))}
    return info, {out: pub / gf.LV_COG, vis: pub / gf.LV_VISUAL}


def build_targets(raw: Path, pub: Path, tmp: Path, threads: int) -> tuple[dict, dict[Path, Path]]:
    import numpy as np
    import rasterio

    src = raw / "targets.tif"
    with rasterio.open(src) as s:
        if (s.count, s.dtypes[0], s.nodata) != (1, "uint8", 0.0):
            raise SystemExit(f"guard: targets.tif is {s.count} band(s) of {s.dtypes[0]}, "
                             f"nodata {s.nodata}; expected 1 uint8 band, nodata 0")
        if s.crs.to_epsg() != 4326:
            raise SystemExit(f"guard: targets.tif CRS is {s.crs}, expected EPSG:4326")
    hist = sum(blockwise(src, lambda a, w: np.bincount(a.ravel(), minlength=256), threads))
    values = [i for i in range(1, 256) if hist[i]]
    if values != [1]:
        raise SystemExit(f"guard: targets.tif valid values are {values}, expected [1]")
    out, vis = tmp / Path(gf.TARGETS_COG).name, tmp / Path(gf.TARGETS_VISUAL).name
    data_cog(src, out, "NEAREST", threads)
    same_values(src, out, threads)
    cls = tmp / "targets_class.tif"
    counts = classify(out, cls, lambda a: np.ones(a.shape, np.uint8), [gf.TARGETS_COLOUR],
                      threads)
    visual_cog(cls, vis, gf.TARGETS_VISUAL_ZOOM, threads)
    cls.unlink()
    info = {"data": raster_info(out), "visual": raster_info(vis),
            "target_pixels": int(hist[1]), "class_pixels": counts}
    return info, {out: pub / gf.TARGETS_COG, vis: pub / gf.TARGETS_VISUAL}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--only", default=",".join(gf.COLLECTIONS))
    ap.add_argument("--memory", default="30GB")
    ap.add_argument("--threads", type=int, default=16)
    a = ap.parse_args()
    only = [c for c in a.only.split(",") if c]
    unknown = set(only) - set(gf.COLLECTIONS)
    if unknown:
        raise SystemExit(f"unknown collections {sorted(unknown)}")
    work = a.work.resolve()
    raw, pub, tmp = work / "raw", work / "publish", work / "tmp"
    for d in (pub, tmp):
        d.mkdir(parents=True, exist_ok=True)
    report = json.loads(REPORT.read_text()) if REPORT.exists() else {}
    up = json.loads((ROOT / "tools" / "upstream.json").read_text())
    rec = up["record"]
    report.pop("record_id", None)
    report.pop("source_md5", None)
    sources = {}
    for coll in only:
        name = gf.COLLECTION_SOURCE[coll]
        md5 = "md5:" + md5_file(raw / name)
        if md5 != rec["files"][name]["checksum"]:
            raise SystemExit(f"guard: raw/{name} has {md5}, but tools/upstream.json records "
                             f"{rec['files'][name]['checksum']} for record {rec['record_id']}; "
                             "run tools/sync.py, which moves upstream.json and the raw files "
                             "together")
        sources[coll] = {"file": name, "checksum": md5}
    # Build and guard every requested collection under tmp first; only then
    # move the files into publish/ and write the report, so a failure in any
    # collection leaves publish/ and the report as they were.
    moves: dict[Path, Path] = {}
    if "grid" in only:
        con = connect(a.memory, a.threads, tmp)
        info, mv = build_grid(con, raw, pub, tmp)
        con.close()
        report["grid"] = {**info, "source": sources["grid"]}
        moves.update(mv)
    if "low-voltage" in only:
        info, mv = build_lv(raw, pub, tmp, a.threads)
        report["low-voltage"] = {**info, "source": sources["low-voltage"]}
        moves.update(mv)
    if "targets" in only:
        info, mv = build_targets(raw, pub, tmp, a.threads)
        report["targets"] = {**info, "source": sources["targets"]}
        moves.update(mv)
    promote(moves)
    REPORT.write_text(json.dumps(report, indent=1) + "\n")
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"wrote {REPORT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
