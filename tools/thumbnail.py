#!/usr/bin/env python3
"""Render the collection thumbnails and the catalog icon from the built data.

    python3 tools/thumbnail.py --data-dir ../gridfinder-work/publish

* catalog/grid/thumbnail.png: the lines of Kenya, Uganda and Tanzania in the
  default style's colours (`source`), from the GeoParquet.
* catalog/low-voltage/thumbnail.png and catalog/targets/thumbnail.png:
  Java (low-voltage) and Nigeria and its neighbours (targets), from the visual COGs (the default styles).
* catalog/_assets/icon.png: the lines around Nairobi, no basemap.

Each thumbnail is 1200 x 800 px (3:2) in Web Mercator, over the Esri World
Light Gray Base basemap (credited in the thumbnail asset's description),
framed with the portolan-thumbnails skill's frame rule (margin, then grow the
short side to 3:2). A render is kept only when its data covers at least
MIN_COVER of the frame (the skill's blank check); otherwise the previous
image stays and the script exits 1. Looking at the image stays a person's
or an agent's job.

Run tools/make_catalog.py afterwards so file:size and file:checksum follow.
"""
from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gridfinder as gf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
W, H = 1200, 800
R = 6378137.0
MIN_COVER = 0.01
BASEMAP = """<GDAL_WMS><Service name="TMS"><ServerUrl>https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/${z}/${y}/${x}</ServerUrl></Service>
<DataWindow><UpperLeftX>-20037508.34</UpperLeftX><UpperLeftY>20037508.34</UpperLeftY><LowerRightX>20037508.34</LowerRightX><LowerRightY>-20037508.34</LowerRightY><TileLevel>15</TileLevel><TileCountX>1</TileCountX><TileCountY>1</TileCountY><YOrigin>top</YOrigin></DataWindow>
<Projection>EPSG:3857</Projection><BlockSizeX>256</BlockSizeX><BlockSizeY>256</BlockSizeY><BandsCount>3</BandsCount><Cache/></GDAL_WMS>"""
# West, south, east, north of each frame, before the 3:2 fit.
FRAMES = {
    "grid": (29.0, -8.0, 42.0, 5.0),
    "low-voltage": (105.2, -8.9, 114.6, -5.8),
    "targets": (2.5, 4.2, 14.8, 13.9),
}
ICON_FRAME = (36.5, -1.6, 37.2, -1.0)


def mx(lon: float) -> float:
    return math.radians(lon) * R


def my(lat: float) -> float:
    return R * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))


def frame(w: float, s: float, e: float, n: float, target: float = W / H,
          margin: float = 0.03) -> list[float]:
    """Mercator [x0, y0, x1, y1]: the box plus a margin, short side grown to 3:2."""
    x0, x1, y0, y1 = mx(w), mx(e), my(s), my(n)
    dx, dy = (x1 - x0) * margin, (y1 - y0) * margin
    x0, x1, y0, y1 = x0 - dx, x1 + dx, y0 - dy, y1 + dy
    width, height = x1 - x0, y1 - y0
    if width / height < target:
        pad = (height * target - width) / 2
        x0, x1 = x0 - pad, x1 + pad
    else:
        pad = (width / target - height) / 2
        y0, y1 = y0 - pad, y1 + pad
    return [x0, y0, x1, y1]


def warp(src: str, b: list[float], tmp: Path, w: int = W, h: int = H,
         extra: tuple[str, ...] = ()) -> np.ndarray:
    out = tmp / "frame.tif"
    subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857",
                    "-te", *map(str, b), "-ts", str(w), str(h), *extra, src, str(out)],
                   check=True)
    import rasterio

    with rasterio.open(out) as ds:
        return ds.read()


def basemap(b: list[float], tmp: Path) -> Image.Image:
    wms = tmp / "basemap.xml"
    wms.write_text(BASEMAP)
    arr = warp(str(wms), b, tmp, extra=("-r", "bilinear"))
    return Image.fromarray(arr.transpose(1, 2, 0).astype(np.uint8), "RGB")


def raster_thumbnail(coll: str, cog: Path, tmp: Path) -> tuple[Image.Image, float]:
    """The visual COG's classes, nearest-neighbour, over the basemap."""
    b = frame(*FRAMES[coll])
    base = basemap(b, tmp)
    rgba = tmp / "rgba.vrt"
    subprocess.run(["gdal_translate", "-q", "-of", "VRT", "-expand", "rgba", str(cog),
                    str(rgba)], check=True)
    arr = warp(str(rgba), b, tmp, extra=("-r", "near"))
    over = Image.fromarray(arr.transpose(1, 2, 0).astype(np.uint8), "RGBA")
    img = base.convert("RGBA")
    img.alpha_composite(over)
    return img.convert("RGB"), float((arr[3] > 0).mean())


def lines_in(parquet: Path, w: float, s: float, e: float, n: float):
    import duckdb

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial")
    p = str(parquet).replace("'", "''")
    return con.execute(f"""
        SELECT source, ST_AsWKB(geometry) FROM read_parquet('{p}')
        WHERE bbox.xmax >= {w} AND bbox.xmin <= {e} AND bbox.ymax >= {s} AND bbox.ymin <= {n}
        ORDER BY source = 'openstreetmap'""").fetchall()


def draw_lines(img: Image.Image, rows, b: list[float], scale: int, width: int) -> float:
    """Draw (source, WKB) LineStrings onto img (size W*scale x H*scale)."""
    from shapely import from_wkb

    draw = ImageDraw.Draw(img)
    sx = img.width / (b[2] - b[0])
    sy = img.height / (b[3] - b[1])
    mask = Image.new("L", img.size, 0)
    mdraw = ImageDraw.Draw(mask)
    for source, wkb in rows:
        coords = np.asarray(from_wkb(bytes(wkb)).coords)
        x = (np.radians(coords[:, 0]) * R - b[0]) * sx
        y = (b[3] - R * np.log(np.tan(np.pi / 4 + np.radians(coords[:, 1]) / 2))) * sy
        pts = list(zip(x.tolist(), y.tolist()))
        colour = gf.GRID_SOURCES[source][0]
        draw.line(pts, fill=colour, width=width, joint="curve")
        mdraw.line(pts, fill=255, width=width)
    return float((np.asarray(mask) > 0).mean())


def grid_thumbnail(parquet: Path, tmp: Path) -> tuple[Image.Image, float]:
    b = frame(*FRAMES["grid"])
    base = basemap(b, tmp).resize((W * 2, H * 2), Image.BILINEAR)
    lon0, lat0 = math.degrees(b[0] / R), math.degrees(2 * math.atan(math.exp(b[1] / R)) - math.pi / 2)
    lon1, lat1 = math.degrees(b[2] / R), math.degrees(2 * math.atan(math.exp(b[3] / R)) - math.pi / 2)
    cover = draw_lines(base, lines_in(parquet, lon0, lat0, lon1, lat1), b, 2, 2)
    return base.resize((W, H), Image.LANCZOS), cover


def icon(parquet: Path) -> Image.Image:
    size = 256
    w, s, e, n = ICON_FRAME
    b = frame(w, s, e, n, target=1.0, margin=0.0)
    img = Image.new("RGB", (size * 4, size * 4), "#ffffff")
    draw_lines(img, lines_in(parquet, w, s, e, n), b, 4, 10)
    return img.resize((size, size), Image.LANCZOS)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, required=True)
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    data = a.data_dir.resolve()
    only = [c for c in a.only.split(",") if c] or [*gf.COLLECTIONS, "icon"]
    jobs = {
        "grid": lambda t: grid_thumbnail(data / gf.GRID_PARQUET, t),
        "low-voltage": lambda t: raster_thumbnail("low-voltage", data / gf.LV_VISUAL, t),
        "targets": lambda t: raster_thumbnail("targets", data / gf.TARGETS_VISUAL, t),
    }
    staged: dict[Path, Image.Image] = {}
    failed = []
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for coll in only:
            if coll == "icon":
                staged[CATALOG / "_assets" / "icon.png"] = icon(data / gf.GRID_PARQUET)
                continue
            img, cover = jobs[coll](tmp)
            print(f"{coll}: data covers {cover:.1%} of the frame")
            if cover < MIN_COVER:
                failed.append(coll)
                continue
            staged[CATALOG / coll / "thumbnail.png"] = img
    if failed:
        print(f"blank check failed for {failed}; no image was replaced")
        return 1
    for path, img in staged.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_suffix(".tmp.png")
        img.save(tmp_path, optimize=True)
        os.replace(tmp_path, path)
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
