#!/usr/bin/env python3
"""Generate the STAC metadata, styles and READMEs under catalog/.

    python3 tools/make_catalog.py

Inputs: tools/gridfinder.py (URLs, layout, classes), tools/build_report.json
(counts, extents, statistics, checksums; tools/build_data.py) and
tools/upstream.json (the Zenodo record and the sync times; tools/sync.py).

Writes catalog/catalog.json, catalog/README.md, and for each collection
collection.json, README.md and styles/*.json. Each collection is a
single-file collection (PORTO-CORE-017): its data is a collection-level asset
and it has no items. The root and collection AGENTS.md files are hand-written
and never touched.

Every style branch is checked against the build report: a `source` value
with no colour, a colour for a value with no rows, or a low-voltage class
with no pixels stops the script.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gridfinder as gf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
REPORT = ROOT / "tools" / "build_report.json"
UPSTREAM = ROOT / "tools" / "upstream.json"

STAC = "1.1.0"
PORTOLAN = "https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"
FILE_EXT = "https://stac-extensions.github.io/file/v2.1.0/schema.json"
TABLE_EXT = "https://stac-extensions.github.io/table/v1.2.0/schema.json"
WEB_MAP = "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json"
PROJ_EXT = "https://stac-extensions.github.io/projection/v2.0.0/schema.json"
RASTER_EXT = "https://stac-extensions.github.io/raster/v2.0.0/schema.json"
CLASS_EXT = "https://stac-extensions.github.io/classification/v2.0.0/schema.json"
RENDER_EXT = "https://stac-extensions.github.io/render/v2.0.0/schema.json"
SCI_EXT = "https://stac-extensions.github.io/scientific/v1.0.0/schema.json"
PARQUET = "application/vnd.apache.parquet"
PMTILES = "application/vnd.pmtiles"
COG = "image/tiff; application=geotiff; profile=cloud-optimized"
GEOTIFF = "image/tiff; application=geotiff"
GPKG = "application/geopackage+sqlite3"
STYLE = "application/vnd.mapbox.style+json"
LICENSE_URL = "https://creativecommons.org/licenses/by/4.0/"
TYPE_NAMES = {"BIGINT": "int64", "INTEGER": "int32", "DOUBLE": "float64", "VARCHAR": "string",
              "BLOB": "binary", "STRUCT(xmin DOUBLE, ymin DOUBLE, xmax DOUBLE, ymax DOUBLE)":
              "struct<xmin: double, ymin: double, xmax: double, ymax: double>"}
ROOT_TITLE = "gridfinder: predicted global power grid"
TITLES = {
    "grid": "gridfinder power lines (predicted and OpenStreetMap)",
    "low-voltage": "gridfinder low-voltage infrastructure (km per 250 m cell)",
    "targets": "gridfinder electrification targets",
}
def attribution(coll: str, rec: dict) -> str:
    """The credit for one collection: the paper, the version's DOI, the licence,
    and OpenStreetMap for the grid, whose lines tagged openstreetmap are OSM's."""
    out = ("gridfinder: Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. (2020), "
           "Predictive mapping of the global power system using open data, Scientific "
           f"Data 7, 19; data: gridfinder {rec['version']}, doi:{rec['doi']}. CC BY 4.0.")
    if coll == "grid":
        out += " Lines tagged openstreetmap: (c) OpenStreetMap contributors."
    return out
BASEMAP = ("https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/"
           "World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}")
BASEMAP_CREDIT = "Esri, HERE, Garmin, (c) OpenStreetMap contributors"
# Set in main() from the reviewed model run of the mirrored files
# (gridfinder.REVIEWED_MODELS).
MODEL_YEAR: int = 0
INPUT_YEARS = ""


def multihash(data: bytes) -> str:
    return "1220" + hashlib.sha256(data).hexdigest()


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n")


def link(rel: str, href: str, typ: str, title: str, **extra) -> dict:
    return {"rel": rel, "href": href, "type": typ, "title": title, **extra}


def rgb(hexcolour: str) -> list[int]:
    return [int(hexcolour[i:i + 2], 16) for i in (1, 3, 5)]


def nav_links(json_path: str, title: str) -> list[dict]:
    """The four navigation links of the catalog-navigation contract."""
    return [
        link("alternate", f"{gf.BROWSER}/{json_path}", "text/html",
             f"{title} in the Portolan data browser"),
        link("vcs", gf.REPO, "text/html", "Source repository"),
        link("issues", f"{gf.REPO}/issues", "text/html", "Issue tracker"),
        link("about", gf.HOSTING, "text/html", "Hosting page on Source Cooperative"),
    ]


def nav_markdown(json_path: str) -> str:
    return (f"[Open in data browser]({gf.BROWSER}/{json_path}) · "
            f"[Source repository]({gf.REPO}) · [Report a problem]({gf.REPO}/issues) · "
            f"[Hosting repository]({gf.HOSTING})")


def record_page(rec: dict) -> str:
    return f"{gf.ZENODO_RECORD}/{rec['record_id']}"


def doi_url(rec: dict) -> str:
    return f"https://doi.org/{rec['doi']}"


def file_url(rec: dict, key: str) -> str:
    return f"{gf.ZENODO_API}/{rec['record_id']}/files/{key}/content"


def providers() -> list[dict]:
    return [
        {"name": "gridfinder authors: Christopher Arderne, Claire Nicolas (World Bank Group), "
                 "Conrad Zorn and Elco E. Koks (University of Oxford)",
         "description": "Produced the gridfinder model and its global outputs, published on "
                        "Zenodo under CC BY 4.0 and described in Arderne et al. (2020), "
                        "Scientific Data.",
         "roles": ["producer", "licensor"], "url": gf.SITE},
        {"name": "Portolan Mirrors",
         "description": "Downloads the three files from Zenodo, converts the lines to "
                        "GeoParquet with PMTiles and the two rasters to cloud-optimized "
                        "GeoTIFFs, adds map pictures, styles and documentation, and hosts the "
                        "mirror on Source Cooperative.",
         "roles": ["processor", "host"], "url": gf.HOSTING, "email": gf.CONTACT},
    ]


def provenance_links(rec: dict) -> list[dict]:
    return [
        link("via", record_page(rec), "text/html",
             f"Zenodo record {rec['record_id']}: gridfinder {rec['version']} (original source)"),
        link("cite-as", doi_url(rec), "text/html",
             f"DOI of gridfinder {rec['version']} on Zenodo"),
        link("describedby", gf.PAPER_URL, "text/html",
             "Data descriptor: Arderne et al. (2020), Scientific Data 7, 19"),
        link("license", LICENSE_URL, "text/html", "Creative Commons Attribution 4.0 (CC BY 4.0)"),
    ]


def history_links(up: dict) -> list[dict]:
    """The newest earlier record is the predecessor; older ones are related."""
    return [link("predecessor-version" if n == 0 else "related",
                 f"{gf.ZENODO_RECORD}/{h['record_id']}", "text/html",
                 f"Earlier gridfinder version on Zenodo: record {h['record_id']}, "
                 f"{h['version']}, {h['publication_date']}")
            for n, h in enumerate(up.get("history", []))]


def upstream_file(rec: dict, key: str) -> dict:
    """file:size and file:checksum of an upstream Zenodo file, from upstream.json
    (tools/fetch.py records the sha256 of every file it downloads)."""
    f = rec["files"][key]
    if "sha256" not in f:
        raise SystemExit(f"tools/upstream.json has no sha256 for {key}: run tools/sync.py")
    return {"file:size": f["size"], "file:checksum": "1220" + f["sha256"]}


def temporal() -> dict:
    return {"interval": [[f"{MODEL_YEAR}-01-01T00:00:00Z", f"{MODEL_YEAR}-12-31T23:59:59Z"]]}


def keep_thumbnail(coll: str, where: str) -> dict:
    thumb = CATALOG / coll / "thumbnail.png"
    if not thumb.exists():
        return {}
    data = thumb.read_bytes()
    return {"thumbnail": {
        "href": "./thumbnail.png", "type": "image/png",
        "title": f"{TITLES[coll]}: {where}",
        "description": f"The default style over {where}, on the Esri World Light Gray Base "
                       f"basemap ({BASEMAP_CREDIT}), rendered by tools/thumbnail.py.",
        "roles": ["thumbnail"], "file:size": len(data), "file:checksum": multihash(data)}}


THUMB_WHERE = {
    "grid": "Kenya, Uganda and Tanzania",
    "low-voltage": "Java, Indonesia",
    "targets": "Nigeria and its neighbours",
}


# ------------------------------------------------------------------ styles

def check_classes(name: str, want: set[str], present: dict) -> None:
    populated = {k for k, v in present.items() if v}
    if want != populated:
        raise SystemExit(f"style {name}: styled {sorted(want)} but populated "
                         f"{sorted(populated)}; fix tools/gridfinder.py")


def grid_line_colour() -> list:
    expr: list = ["match", ["get", "source"]]
    for value, (colour, _) in gf.GRID_SOURCES.items():
        expr += [value, colour]
    return expr + ["#868e96"]


def line_width() -> list:
    return ["interpolate", ["linear"], ["zoom"], 2, 0.4, 6, 0.9, 10, 1.6, 14, 2.5]


def grid_styles() -> list[tuple[str, str, str, dict, bool]]:
    src = {"grid": {"type": "vector", "url": f"pmtiles://../{Path(gf.GRID_PMTILES).name}",
                    "attribution": gf.TILE_ATTRIBUTION}}
    legend = "; ".join(f"`{v}` {c} ({d[0].lower() + d[1:]})" for v, (c, d) in gf.GRID_SOURCES.items())
    by_source = {"id": "grid-by-source", "type": "line", "source": "grid", "source-layer": "grid",
                 "layout": {"line-cap": "round", "line-join": "round"},
                 "paint": {"line-color": grid_line_colour(), "line-width": line_width(),
                           "line-opacity": 0.9}}
    predicted = {**by_source, "id": "grid-predicted",
                 "filter": ["==", ["get", "source"], "gridfinder"],
                 "paint": {**by_source["paint"], "line-color": gf.GRID_SOURCES["gridfinder"][0]}}
    osm_faint = {**by_source, "id": "grid-openstreetmap-faint",
                 "filter": ["==", ["get", "source"], "openstreetmap"],
                 "paint": {"line-color": "#adb5bd", "line-width": line_width(),
                           "line-opacity": 0.6}}
    return [
        ("by-source", "Lines by source",
         f"Every line, coloured by `source`: {legend}. The data browser draws no legend for "
         "line layers; the colours are listed here and in the README.",
         {"sources": src, "layers": [by_source]}, True),
        ("predicted", "Predicted lines only",
         "The lines the gridfinder model predicted (`source` = `gridfinder`) in "
         f"{gf.GRID_SOURCES['gridfinder'][0]}, over the OpenStreetMap lines in light grey, "
         "to show where the model adds lines to what OpenStreetMap maps.",
         {"sources": src, "layers": [osm_faint, predicted]}, False),
    ]


def raster_style(coll: str, visual: str, title: str, desc: str) -> dict:
    return {"sources": {coll: {"type": "raster", "tileSize": 256,
                               "url": f"cog://{gf.PUBLIC}/{visual}",
                               "attribution": "gridfinder (Arderne et al. 2020), CC BY 4.0"}},
            "layers": [{"id": f"{coll}-classes", "type": "raster", "source": coll,
                        "paint": {"raster-resampling": "nearest"}}]}


def style_assets(coll: str, styles: list) -> dict:
    out = {}
    for sid, title, desc, body, default in styles:
        path = CATALOG / coll / "styles" / f"{sid}.json"
        doc = {"version": 8, "name": f"gridfinder {coll}: {title}",
               "metadata": {"portolan:collection": coll, "description": desc,
                            "portolan:description": desc}, **body}
        dump(path, doc)
        data = path.read_bytes()
        out[f"style-{sid}"] = {
            "href": f"./styles/{sid}.json", "type": STYLE, "title": title, "description": desc,
            "roles": ["style", "default"] if default else ["style"],
            "file:size": len(data), "file:checksum": multihash(data)}
    return out


# ------------------------------------------------------------------ rasters

def wkt2(wkt: str) -> str:
    """The CRS as WKT2:2019 (rasterio's default to_wkt() is WKT1, which
    proj:wkt2 does not allow)."""
    from rasterio.crs import CRS

    out = CRS.from_wkt(wkt).to_wkt(version="WKT2_2019")
    if not out.startswith(("PROJCRS[", "GEOGCRS[")):
        raise SystemExit(f"could not express the CRS as WKT2: {out[:40]}")
    return out


def proj_fields(info: dict) -> dict:
    out = {"proj:shape": info["shape"], "proj:transform": info["transform"],
           "proj:bbox": [round(v, 6) for v in info["bounds"]]}
    if info.get("epsg"):
        out["proj:code"] = f"EPSG:{info['epsg']}"
    else:
        out["proj:code"] = None
        out["proj:wkt2"] = wkt2(info["crs_wkt"])
    return out


def lv_classes() -> list[dict]:
    labels = gf.lv_class_labels()
    return [{"value": i + 1, "name": f"class-{i + 1}", "title": labels[i],
             "description": f"{labels[i]} of low-voltage line in the 250 m cell",
             "color_hint": gf.LV_COLOURS[i].lstrip("#")}
            for i in range(len(gf.LV_COLOURS))]


def lv_interval_colormap() -> list:
    edges = [0.0, *gf.LV_BREAKS, 1000.0]
    # The first interval starts just above 0, which is nodata.
    return [[[edges[i] if i else 1e-9, edges[i + 1]], [*rgb(c), 255]]
            for i, c in enumerate(gf.LV_COLOURS)]


def lv_assets(rep: dict, rec: dict) -> dict:
    d, v = rep["data"], rep["visual"]
    st = d["statistics"]
    return {
        "data": {
            "href": f"./{Path(gf.LV_COG).name}", "type": COG, "roles": ["data"],
            "title": "Low-voltage infrastructure, km per cell, COG (World Mollweide, 250 m)",
            "description": "lv.tif as a cloud-optimized GeoTIFF: the same 250 m World Mollweide "
                           "grid and the same Float32 values, kilometres of predicted "
                           "low-voltage line per cell; 0 is nodata (no predicted low-voltage "
                           "line). Internal overviews average the valid cells.",
            **proj_fields(d), "raster:sampling": "area", "gsd": 250,
            "bands": [{"name": "lv_km", "description": "Predicted low-voltage line length in "
                                                        "the cell", "data_type": "float32",
                       "nodata": 0, "unit": "km",
                       "statistics": {"minimum": st["minimum"], "maximum": st["maximum"],
                                      "mean": st["mean"], "stddev": st["stddev"],
                                      "valid_percent": st["valid_percent"]}}],
            "file:size": d["file:size"], "file:checksum": d["file:checksum"]},
        "visual": visual_asset(
            v, Path(gf.LV_VISUAL).name,
            "Low-voltage classes, paletted Web Mercator COG (picture for maps)",
            "The data COG in seven classes of km per cell ("
            + ", ".join(gf.lv_class_labels()) + "), as a paletted 8-bit COG on the Web "
            "Mercator GoogleMapsCompatible grid at zoom "
            f"{gf.LV_VISUAL_ZOOM} (153 m pixels at the equator), nearest-neighbour from the "
            "250 m cells; class 0 is transparent. Its overviews take the most common class "
            "among a coarse cell's valid pixels, so sparse areas stay visible at low zoom. "
            "A picture: its pixels are class numbers, not kilometres.", lv_classes()),
        "source": {"href": file_url(rec, "lv.tif"), "type": GEOTIFF, "roles": ["source"],
                   "title": "lv.tif on Zenodo (upstream source)",
                   "description": "The publisher's GeoTIFF (LZW, World Mollweide) this "
                                  "collection is converted from.",
                   **upstream_file(rec, "lv.tif")},
    }


def visual_asset(v: dict, name: str, title: str, desc: str, classes: list[dict]) -> dict:
    return {"href": f"./{name}", "type": COG, "roles": ["visual"],
            "title": title, "description": desc,
            "datetime": f"{MODEL_YEAR}-07-01T00:00:00Z",
            **proj_fields(v), "raster:sampling": "area",
            "data_type": "uint8", "nodata": 0,
            "classification:classes": [
                {"value": 0, "name": "nodata", "title": "No data", "nodata": True}, *classes],
            "file:size": v["file:size"], "file:checksum": v["file:checksum"]}


def targets_class() -> list[dict]:
    return [{"value": 1, "name": "target", "title": "Electrification target",
             "description": "Cell predicted to be connected to the distribution grid",
             "color_hint": gf.TARGETS_COLOUR.lstrip("#")}]


def targets_assets(rep: dict, rec: dict) -> dict:
    d, v = rep["data"], rep["visual"]
    return {
        "data": {
            "href": f"./{Path(gf.TARGETS_COG).name}", "type": COG, "roles": ["data"],
            "title": "Electrification targets, COG (WGS 84, 15 arc-seconds)",
            "description": "targets.tif as a cloud-optimized GeoTIFF: the same grid of "
                           "1/240 degree cells and the same values, 1 where a cell is "
                           "predicted to be connected to the distribution grid; 0 is nodata "
                           "(every other cell). Internal overviews are nearest-neighbour.",
            **proj_fields(d), "raster:sampling": "area", "gsd": 463,
            "data_type": "uint8", "nodata": 0,
            "classification:classes": [
                {"value": 0, "name": "nodata", "title": "Not a target (nodata)",
                 "nodata": True}, *targets_class()],
            "file:size": d["file:size"], "file:checksum": d["file:checksum"]},
        "visual": visual_asset(
            v, Path(gf.TARGETS_VISUAL).name,
            "Electrification targets, paletted Web Mercator COG (picture for maps)",
            "The targets as a paletted 8-bit COG on the Web Mercator GoogleMapsCompatible "
            f"grid at zoom {gf.TARGETS_VISUAL_ZOOM} (306 m pixels at the equator), "
            "nearest-neighbour from the 15 arc-second cells, in "
            f"{gf.TARGETS_COLOUR}; other cells are transparent. Its overviews mark a coarse "
            "cell as a target when targets are the most common valid value in it, so every "
            "coarse cell with a target shows at low zoom: the picture exaggerates sparse "
            "targets there.", targets_class()),
        "source": {"href": file_url(rec, "targets.tif"), "type": GEOTIFF, "roles": ["source"],
                   "title": "targets.tif on Zenodo (upstream source)",
                   "description": "The publisher's GeoTIFF (LZW, WGS 84) this collection is "
                                  "converted from.",
                   **upstream_file(rec, "targets.tif")},
    }


def grid_assets(rep: dict, rec: dict) -> dict:
    t = rep["pmtiles"]
    return {
        "data": {"href": f"./{Path(gf.GRID_PARQUET).name}", "type": PARQUET, "roles": ["data"],
                 "title": "Power lines, GeoParquet",
                 "description": "Every line of grid.gpkg with its `fid` and `source`, plus "
                                "`length_km` and a bbox column; Hilbert-sorted, zstd.",
                 "file:size": rep["parquet"]["file:size"],
                 "file:checksum": rep["parquet"]["file:checksum"]},
        "pmtiles": {"href": f"./{Path(gf.GRID_PMTILES).name}", "type": PMTILES,
                    "roles": ["visual", "overview"],
                    "title": f"Power lines, PMTiles (layer: {t['layer']})",
                    "description": (f"Vector tiles, zoom {t['minzoom']} to {t['maxzoom']}, of "
                                    "every line, with "
                                    + " and ".join(f"`{c}`" for c in t["columns"])
                                    + ". Below zoom 11 tippecanoe simplifies lines and "
                                    "drops the shortest where a tile is full; query the "
                                    "GeoParquet for complete data."),
                    "datetime": f"{MODEL_YEAR}-07-01T00:00:00Z",
                    "pmtiles:layers": [t["layer"]],
                    "file:size": t["file:size"], "file:checksum": t["file:checksum"]},
        "source": {"href": file_url(rec, "grid.gpkg"), "type": GPKG, "roles": ["source"],
                   "title": "grid.gpkg on Zenodo (upstream source)",
                   "description": "The publisher's GeoPackage (layer `grid`, WGS 84) this "
                                  "collection is converted from.",
                   **upstream_file(rec, "grid.gpkg")},
    }


GRID_COLUMNS = {
    "fid": "Feature id of the line in the upstream grid.gpkg (unique, 1 to the row count). "
           "Not stable across gridfinder versions.",
    "source": "Where the line comes from: `gridfinder` for a line the model predicted, "
              "`openstreetmap` for an existing line from OpenStreetMap. The record: "
              "\"existing OpenStreetMap lines tagged in the 'source' column\".",
    "length_km": "Geodesic length of the line on the WGS 84 ellipsoid, in km, rounded to "
                 "4 decimals. Added by this mirror (DuckDB ST_Length_Spheroid).",
    "geometry": "The line (LineString, WGS 84 longitude and latitude), unchanged from "
                "grid.gpkg.",
    "bbox": "Bounding box of the line (xmin, ymin, xmax, ymax), the GeoParquet 1.1 covering "
            "column; filter on it to read only the row groups of an area.",
}


def grid_columns(rep: dict) -> list[dict]:
    out = []
    for name, typ in rep["schema"]:
        if name not in GRID_COLUMNS:
            raise SystemExit(f"grid column {name} has no description in GRID_COLUMNS")
        out.append({"name": name, "type": TYPE_NAMES.get(typ, typ),
                    "description": GRID_COLUMNS[name]})
    return out


# ------------------------------------------------------------------ text

DESCRIPTIONS = {
    "grid": ("The global network of medium- and high-voltage power lines from "
             "[gridfinder]({site}) version {version}: lines the model predicted from night-time "
             "lights and roads, and the existing lines it took from OpenStreetMap, told apart "
             "by `source`. One GeoParquet with map tiles. Read the [agent guide](AGENTS.md) "
             "for queries such as line length by country."),
    "low-voltage": ("Predicted low-voltage (below 1 kV) infrastructure from "
                    "[gridfinder]({site}) version {version}: kilometres of low-voltage line in "
                    "each 250 m cell of a World Mollweide grid, as a cloud-optimized GeoTIFF, "
                    "with a classed Web Mercator picture for maps. Read the "
                    "[agent guide](AGENTS.md) before you sum it."),
    "targets": ("The electrification targets of [gridfinder]({site}) version {version}: the "
                "15 arc-second cells the model predicts to be connected to the distribution "
                "grid, derived from night-time lights, as a cloud-optimized GeoTIFF with a "
                "Web Mercator picture for maps. Read the [agent guide](AGENTS.md)."),
}


def processing_notes(coll: str, rec: dict) -> str:
    base = (f"Downloaded from Zenodo record {rec['record_id']} (gridfinder {rec['version']}, "
            f"published {rec['publication_date']}), md5-checked against the record, by "
            f"[tools/fetch.py]({gf.REPO}/blob/main/tools/fetch.py); converted by "
            f"[tools/build_data.py]({gf.REPO}/blob/main/tools/build_data.py). ")
    return base + {
        "grid": "grid.gpkg (layer `grid`) read with DuckDB spatial; every row, `fid`, `source` "
                "and geometry kept; `length_km` added with ST_Length_Spheroid; rows "
                "Hilbert-sorted with a bbox covering column, GeoParquet 1.1, zstd, checked with "
                "`gpio check all`. PMTiles built with tippecanoe 2.82 from the same rows.",
        "low-voltage": "lv.tif rewritten as a COG with GDAL (DEFLATE, 512 px blocks, average "
                       "overviews, statistics); every pixel compared with the source. The "
                       "visual COG classes the values and warps them to the Web Mercator "
                       "GoogleMapsCompatible grid (nearest neighbour, mode overviews).",
        "targets": "targets.tif rewritten as a COG with GDAL (DEFLATE, 512 px blocks, nearest "
                   "overviews, statistics); every pixel compared with the source. The visual "
                   "COG warps it to the Web Mercator GoogleMapsCompatible grid (nearest "
                   "neighbour, mode overviews).",
    }[coll]


def common_fields(coll: str, rec: dict, up: dict) -> dict:
    return {
        "license": "CC-BY-4.0",
        "providers": providers(),
        "attribution": attribution(coll, rec),
        "updated": up["synced"],
        "sci:doi": rec["doi"],
        "sci:citation": gf.CITATION_PAPER,
        "sci:publications": [{"doi": gf.PAPER_DOI, "citation": gf.CITATION_PAPER}],
        "gridfinder:version": rec["version"],
        "gridfinder:zenodo_record": rec["record_id"],
        "gridfinder:concept_doi": gf.CONCEPT_DOI,
        "gridfinder:model_year": MODEL_YEAR,
        "gridfinder:source_updated": rec["publication_date"],
        "processing_notes": processing_notes(coll, rec),
    }


def collection(coll: str, rep: dict, up: dict) -> dict:
    rec = up["record"]
    site = gf.SITE
    links = [
        link("root", "../catalog.json", "application/json", ROOT_TITLE),
        link("parent", "../catalog.json", "application/json", ROOT_TITLE),
        link("self", f"{gf.PUBLIC}/{coll}/collection.json", "application/json", TITLES[coll]),
        link("describedby", "./README.md", "text/markdown", "Collection README"),
        link("agents", "./AGENTS.md", "text/markdown", "Collection agent guide"),
        *provenance_links(rec),
        link("related", gf.CODE, "text/html", "gridfinder source code (GitHub)"),
    ]
    exts = [PORTOLAN, FILE_EXT, SCI_EXT]
    if coll == "grid":
        styles = grid_styles()
        check_classes("grid/source", set(gf.GRID_SOURCES),
                      {k: v["rows"] for k, v in rep["by_source"].items()})
        assets = {**grid_assets(rep, rec), **style_assets(coll, styles)}
        t = rep["pmtiles"]
        links.append(link("pmtiles", f"./{Path(gf.GRID_PMTILES).name}", PMTILES,
                          f"Power lines, PMTiles (layer: {t['layer']})",
                          **{"pmtiles:layers": [t["layer"]]}))
        exts += [TABLE_EXT, WEB_MAP]
        bbox = rep["bbox"]
        extra = {"table:columns": grid_columns(rep), "table:row_count": rep["rows"],
                 "table:primary_geometry": "geometry"}
        keywords = ["power grid", "electricity", "transmission lines", "distribution lines",
                    "medium voltage", "OpenStreetMap", "energy access", "infrastructure",
                    "global"]
    else:
        visual = gf.LV_VISUAL if coll == "low-voltage" else gf.TARGETS_VISUAL
        if coll == "low-voltage":
            check_classes("low-voltage/classes", {str(i + 1) for i in range(len(gf.LV_COLOURS))},
                          rep["class_pixels"])
            assets = lv_assets(rep, rec)
            desc = ("The low-voltage classes (" + ", ".join(gf.lv_class_labels())
                    + " of line per 250 m cell), yellow to dark red, from the paletted visual "
                    "COG; cells with no predicted low-voltage line are transparent.")
            title = "Low-voltage km per cell, seven classes"
            keywords = ["low voltage", "electricity distribution", "energy access",
                        "electrification", "power grid", "infrastructure", "global"]
        else:
            check_classes("targets/classes", {"1"}, rep["class_pixels"])
            assets = targets_assets(rep, rec)
            desc = (f"Electrification target cells in {gf.TARGETS_COLOUR} from the paletted "
                    "visual COG; other cells are transparent.")
            title = "Electrification targets"
            keywords = ["electrification", "night-time lights", "energy access",
                        "electricity access", "power grid", "global"]
        assets.update(style_assets(coll, [("default", title, desc,
                                           raster_style(coll, visual, title, desc), True)]))
        exts += [PROJ_EXT, RASTER_EXT, CLASS_EXT, RENDER_EXT]
        bbox = rep["data"]["bbox_wgs84"]
        extra = {"summaries": {"gsd": [250 if coll == "low-voltage" else 463]},
                 "renders": renders(coll)}
    assets.update(keep_thumbnail(coll, THUMB_WHERE[coll]))
    links += history_links(up) + nav_links(f"{coll}/collection.json", TITLES[coll])
    return {
        "type": "Collection", "stac_version": STAC, "stac_extensions": exts,
        "id": coll, "title": TITLES[coll],
        "description": DESCRIPTIONS[coll].format(site=site, version=rec["version"]),
        "keywords": ["gridfinder", *keywords],
        **common_fields(coll, rec, up),
        "extent": {"spatial": {"bbox": [bbox]}, "temporal": temporal()},
        "assets": assets,
        "links": links,
        **extra,
    }


def renders(coll: str) -> dict:
    if coll == "low-voltage":
        return {
            "classes": {"title": "Low-voltage km per cell, seven classes",
                        "assets": ["visual"], "bidx": [1], "nodata": 0,
                        "colormap": {str(i + 1): [*rgb(c), 255]
                                     for i, c in enumerate(gf.LV_COLOURS)}},
            "km-per-cell": {"title": "Low-voltage km per cell (data COG, same classes)",
                            "assets": ["data"], "bidx": [1], "nodata": 0,
                            "colormap": lv_interval_colormap()},
        }
    return {"targets": {"title": "Electrification targets", "assets": ["visual", "data"],
                        "bidx": [1], "nodata": 0,
                        "colormap": {"1": [*rgb(gf.TARGETS_COLOUR), 255]}}}


def column_table(cols: list[dict]) -> str:
    rows = "\n".join(f"| `{c['name']}` | {c['type']} | {c['description']} |" for c in cols)
    return "| Column | Type | Description |\n|---|---|---|\n" + rows


def style_table(c: dict) -> str:
    return "\n".join(
        f"| {a['title']}{' (default)' if 'default' in a['roles'] else ''} | "
        f"[{k.removeprefix('style-')}]({a['href']}) | {a['description']} |"
        for k, a in c["assets"].items() if "style" in a["roles"])


def asset_table(c: dict) -> str:
    rows = []
    for k, a in c["assets"].items():
        if "style" in a["roles"] or "thumbnail" in a["roles"]:
            continue
        href = a["href"]
        url = href if href.startswith("http") else f"{gf.PUBLIC}/{c['id']}/{href[2:]}"
        size = a.get("file:size")
        rows.append(f"| `{k}` | [{Path(href).name if not href.startswith('http') else href.split('/files/')[1].split('/')[0]}]({url}) "
                    f"| {', '.join(a['roles'])} | {size / 1e6:,.1f} MB | {a['title']} |")
    return "| Asset | File | Roles | Size | What it is |\n|---|---|---|---|---|\n" + "\n".join(rows)


QUOTE_RECORD = {
    "grid": "Vectorized predicted distribution and transmission line network, with existing "
            "OpenStreetMap lines tagged in the 'source' column",
    "low-voltage": "Raster of predicted low-voltage infrastructure in kilometres per cell.",
    "targets": "Binary raster showing locations predicted to be connected to distribution grid.",
}
QUOTE_PAPER = {
    "grid": ("This results in connected networks at two voltage levels we define as high "
             "voltage (HV, >70 kV) and medium voltage (MV, 10–70 kV)."),
    "low-voltage": ("A further accompanying dataset is presented representing the density of "
                    "low voltage (LV) infrastructure, herein defined as below 1 kV."),
    "targets": ("The definition of electrification targets as locations likely to be connected "
                "to a medium-voltage network informed the approach described below."),
}
LIMITS = {
    "grid": ("- The file has no voltage column: `source` tells a predicted line from an "
             "OpenStreetMap one, not HV from MV.\n"
             "- The paper: \"An important limitation is that this dataset does not attempt to "
             "replicate actual network configurations or precise structures, as would be "
             "needed for electrical modelling such as power flow modelling\".\n"
             "- Validation in the paper: \"We show an accuracy of 75% across our validation "
             "set of 14 countries\"."),
    "low-voltage": ("- A modelled density, not mapped lines: the paper builds it from "
                    "\"spatial heuristics\" because \"the small geographic scale and "
                    "prevalence of buried LV cables push the boundaries of satellite imagery "
                    "detecting abilities\".\n"
                    "- The grid is World Mollweide (equal-area); the data COG keeps it, so "
                    "reproject your area of interest, not the raster. See the "
                    "[agent guide](AGENTS.md)."),
    "targets": ("- A binary prediction from night-time lights: the paper says that a lower "
                "threshold \"creates many more false positives\".\n"
                "- Only target cells hold data; every other cell is nodata, so the file does "
                "not tell an unlit place from a place outside the model."),
}


def facts(coll: str, rep: dict) -> str:
    """Measured counts from the build report."""
    if coll == "grid":
        src = rep["by_source"]
        return (f"{rep['rows']:,} lines: {src['gridfinder']['rows']:,} predicted by the model "
                f"({src['gridfinder']['length_km']:,.0f} km) and "
                f"{src['openstreetmap']['rows']:,} from OpenStreetMap "
                f"({src['openstreetmap']['length_km']:,.0f} km).")
    d = rep["data"]
    h, w = d["shape"]
    if coll == "low-voltage":
        return (f"{h:,} x {w:,} cells, of which {d['statistics']['valid_percent']}% hold a "
                f"predicted low-voltage length (mean {d['statistics']['mean']:.2f} km, maximum "
                f"{d['statistics']['maximum']:.1f} km per cell).")
    return (f"{h:,} x {w:,} cells, of which {rep['target_pixels']:,} "
            f"({d['statistics']['valid_percent']}%) are electrification targets.")


def quickstart(coll: str) -> str:
    if coll == "grid":
        return f"""```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT source, count(*) AS lines, round(sum(length_km)) AS km
FROM read_parquet('{gf.PUBLIC}/{gf.GRID_PARQUET}')
GROUP BY source ORDER BY source;
```"""
    url, what = ((f"{gf.PUBLIC}/{gf.LV_COG}", '"km of low-voltage line in the cell"')
                 if coll == "low-voltage" else
                 (f"{gf.PUBLIC}/{gf.TARGETS_COG}", '"(1 = electrification target, 0 = nodata)"'))
    return f"""The value of the cell at a point (central Nairobi), with rasterio:

```python
import rasterio
from rasterio.warp import transform

with rasterio.open("{url}") as ds:
    x, y = transform("EPSG:4326", ds.crs, [36.82], [-1.29])   # lon, lat to the file's CRS
    print(next(ds.sample(zip(x, y)))[0], {what})
```"""


def collection_readme(coll: str, c: dict, rec: dict, rep: dict) -> str:
    cols = ""
    if coll == "grid":
        legend = "\n".join(f"| `{v}` | {col} | {d} |" for v, (col, d) in gf.GRID_SOURCES.items())
        cols = (f"\n## Columns\n\n{column_table(c['table:columns'])}\n\n"
                f"## Line colours\n\n| `source` | Colour | Meaning |\n|---|---|---|\n{legend}\n")
    else:
        classes = c["assets"]["visual"]["classification:classes"]
        rows = "\n".join(f"| {k['value']} | {k['title']} | #{k['color_hint']} |"
                         for k in classes if not k.get("nodata"))
        cols = (f"\n## Classes of the visual COG\n\n| Value | Class | Colour |\n|---|---|---|\n"
                f"{rows}\n\nThe browser draws these from `classification:classes`; `renders` "
                "in [collection.json](collection.json) holds the same colours.\n")
    return f"""# {c['title']}

{nav_markdown(f'{coll}/collection.json')}

{c['description']}

## What the data describes

The [Zenodo record]({record_page(rec)}) describes the file as: "{QUOTE_RECORD[coll]}" The [paper]({gf.PAPER_URL}): "{QUOTE_PAPER[coll]}"

{facts(coll, rep)} gridfinder {rec['version']}, model year {MODEL_YEAR}; the [catalog README](../README.md) gives the input years, the version and how the mirror stays current.

## Quickstart

{quickstart(coll)}

More queries are in the [agent guide](AGENTS.md).

## Files

{asset_table(c)}

## Uses and limits of use

{LIMITS[coll]}
{cols}
## Map styles

| Style | File | What it shows |
|---|---|---|
{style_table(c)}

## License and citation

[CC BY 4.0]({LICENSE_URL}). The credit for this collection is `attribution` in [collection.json](collection.json); the citation is in the [catalog README](../README.md#license-and-citation).

## Provenance

{c['processing_notes']}
"""


def root_readme(rec: dict) -> str:
    rows = "\n".join(
        f"| [{TITLES[c]}]({gf.BROWSER}/{c}/collection.json) ([README]({c}/README.md)) | `{c}` | "
        f"{ {'grid': 'GeoParquet + PMTiles', 'low-voltage': 'COG', 'targets': 'COG'}[c]} |"
        for c in gf.COLLECTIONS)
    return f"""# {ROOT_TITLE}

{nav_markdown('catalog.json')}

A Portolan mirror of [gridfinder]({gf.SITE}), the predicted global power grid of Arderne, Zorn, Nicolas and Koks ([Scientific Data, 2020]({gf.PAPER_URL})), version {rec['version']} ([DOI {rec['doi']}]({doi_url(rec)})), published on [Zenodo]({record_page(rec)}) on {rec['publication_date']}. The model year is {MODEL_YEAR}: among the inputs in Table 1 of the paper are {INPUT_YEARS}. The paper's abstract: "Using state-of-the-art algorithms in geospatial data analysis, we create a first composite map of the global power system with an open license."

| Collection | Id | Format |
|---|---|---|
{rows}

Start with the [agent guide](AGENTS.md).

## License and citation

[CC BY 4.0]({LICENSE_URL}), as the [Zenodo record]({record_page(rec)}) states. Cite the paper: {gf.CITATION_PAPER}, and the data ([DOI {rec['doi']}]({doi_url(rec)})).

## How this mirror stays current

A [scheduled workflow]({gf.REPO}/blob/main/.github/workflows/sync.yml) asks Zenodo once a week for the newest version of the gridfinder concept record ([{gf.CONCEPT_DOI}](https://doi.org/{gf.CONCEPT_DOI})). A new version with the same files updates the metadata only; a new version with changed files waits for a maintainer to review its model year, and is then rebuilt and republished. See the [repository README]({gf.REPO}#how-this-mirror-stays-current).
"""


# ------------------------------------------------------------------ main

def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.split("\n\n")[0]).parse_args(argv)
    report = json.loads(REPORT.read_text())
    up = json.loads(UPSTREAM.read_text())
    rec = up["record"]
    if rec.get("license") != "cc-by-4.0":
        raise SystemExit(f"the record's licence is {rec.get('license')!r}, not cc-by-4.0")
    global MODEL_YEAR, INPUT_YEARS
    model = gf.model_for(rec)
    if model is None:
        raise SystemExit(f"{', '.join(gf.unreviewed(rec))} of record {rec['record_id']} match "
                         "no reviewed model run (gridfinder.REVIEWED_MODELS): review the "
                         "model year and input years first")
    MODEL_YEAR, INPUT_YEARS = model["model_year"], model["input_years"]
    for coll in gf.COLLECTIONS:
        name = gf.COLLECTION_SOURCE[coll]
        built = report[coll].get("source", {})
        if built != {"file": name, "checksum": rec["files"][name]["checksum"]}:
            raise SystemExit(f"{coll} was built from {built or 'unrecorded files'}, not the "
                             f"{name} of record {rec['record_id']} in tools/upstream.json: "
                             "rebuild it first")
    for coll in gf.COLLECTIONS:
        c = collection(coll, report[coll], up)
        dump(CATALOG / coll / "collection.json", c)
        (CATALOG / coll / "README.md").write_text(collection_readme(coll, c, rec, report[coll]))
    root = {
        "type": "Catalog", "stac_version": STAC, "stac_extensions": [PORTOLAN],
        "id": gf.SLUG, "title": ROOT_TITLE,
        "description": (
            f"Mirror of [gridfinder]({gf.SITE}) version {rec['version']}, the predicted global "
            f"power grid (Arderne et al. 2020, model year {MODEL_YEAR}): medium- and high-voltage lines, "
            "predicted and from OpenStreetMap, as GeoParquet with map tiles; predicted "
            "low-voltage infrastructure and electrification targets as cloud-optimized "
            "GeoTIFFs. Produced by authors at the World Bank Group and the University of "
            "Oxford; CC BY 4.0. Start with the [agent guide](AGENTS.md)."),
        "updated": up["synced"],
        "links": [
            link("root", "./catalog.json", "application/json", ROOT_TITLE),
            link("self", f"{gf.PUBLIC}/catalog.json", "application/json", ROOT_TITLE),
            link("describedby", "./README.md", "text/markdown", "Catalog README"),
            link("agents", "./AGENTS.md", "text/markdown", "Catalog agent guide"),
            link("icon", "./_assets/icon.png", "image/png",
                 "Predicted power lines (drawn for this mirror, not a gridfinder logo)"),
            *provenance_links(rec),
            *[link("child", f"./{c}/collection.json", "application/json", TITLES[c])
              for c in gf.COLLECTIONS],
            *nav_links("catalog.json", ROOT_TITLE),
        ],
    }
    if not (CATALOG / "_assets" / "icon.png").exists():
        root["links"] = [lk for lk in root["links"] if lk["rel"] != "icon"]
    dump(CATALOG / "catalog.json", root)
    (CATALOG / "README.md").write_text(root_readme(rec))
    print("catalog written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
