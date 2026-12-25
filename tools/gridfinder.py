"""Shared constants for the gridfinder mirror: upstream record, layout, URLs.

Every other script imports from here, so a path, a URL or a class break is
defined once.
"""
from __future__ import annotations

SLUG = "gridfinder"
CONTACT = "nissim@radiant.earth"
REPO = "https://github.com/portolan-mirrors/gridfinder"
HOSTING = "https://source.coop/portolan-mirrors/gridfinder"
PUBLIC = "https://data.source.coop/portolan-mirrors/gridfinder"
BROWSER = "https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder"
# A generic client name, no personal details.
USER_AGENT = "portolan-mirrors-sync/1.0 (+https://github.com/portolan-mirrors/gridfinder)"

# Zenodo: the concept record resolves to the newest gridfinder version.
CONCEPT_RECID = "3369106"
CONCEPT_DOI = "10.5281/zenodo.3369106"
ZENODO_API = "https://zenodo.org/api/records"
ZENODO_RECORD = "https://zenodo.org/records"
# The three files this mirror converts. A record without one of them stops
# the sync (the 1.0.0 record split the lines into mv.gpkg and hv.gpkg).
SOURCE_FILES = ("grid.gpkg", "lv.tif", "targets.tif")

SITE = "https://gridfinder.org"
CODE = "https://github.com/carderne/gridfinder"
CODE_PIPELINE = "https://github.com/carderne/predictive-mapping-global-power"
CODE_ACCESS = "https://github.com/carderne/access-estimator"
PAPER_DOI = "10.1038/s41597-019-0347-4"
PAPER_URL = f"https://doi.org/{PAPER_DOI}"
# The open-access full text of the paper (Europe PMC, CC BY 4.0), which the
# quotation test reads.
PAPER_XML = "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC6962213/fullTextXML"
PAPER_FILE = "paper.txt"                     # in <work>/raw, written by tools/fetch.py
RECORD_DESCRIPTION = "record_description.txt"  # in <work>/raw, written by tools/fetch.py
CITATION_PAPER = (
    "Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. Predictive mapping of the global "
    "power system using open data. Sci Data 7, 19 (2020). "
    "https://doi.org/10.1038/s41597-019-0347-4")

# Collections and the files each one publishes under <collection>/.
COLLECTIONS = ("grid", "low-voltage", "targets")
# The model runs whose files were reviewed by hand against the record and
# paper: their md5s, model year and input years (quoted from Table 1 of the
# paper). tools/sync.py stops on files that match no entry, and
# tools/make_catalog.py refuses to write the catalog for them. To accept a new
# run, append an entry (keep the old one, so CI passes until the sync moves
# tools/upstream.json), merge, and run the Sync workflow with `force`. The
# hand-written guides name no model year, so nothing else goes stale.
REVIEWED_MODELS = (
    {"md5": {"grid.gpkg": "md5:e5d0e9bd8ce4de851e65c6adae1af386",
             "lv.tif": "md5:d2e4e3078ab3d033e36b915824a93339",
             "targets.tif": "md5:14ea25c90df810e9746838ff79b125cd"},
     "model_year": 2019,
     "input_years": ("OpenStreetMap road and electricity networks of 2019, VIIRS night-time "
                     "lights of 2017, GHS-POP population and GHS-SMOD urban extents of 2015, "
                     "World Bank electrification rates of 2016")},
)


def model_for(rec: dict) -> dict | None:
    """The reviewed model run whose files are those of `rec`, or None."""
    have = {k: rec["files"].get(k, {}).get("checksum") for k in SOURCE_FILES}
    return next((m for m in REVIEWED_MODELS if m["md5"] == have), None)


def unreviewed(rec: dict) -> list[str]:
    """The source files of `rec` that differ from the newest reviewed run
    (empty when `rec` matches any reviewed run)."""
    if model_for(rec):
        return []
    return [k for k, md5 in REVIEWED_MODELS[-1]["md5"].items()
            if rec["files"].get(k, {}).get("checksum") != md5]


# The upstream file each collection is converted from.
COLLECTION_SOURCE = {"grid": "grid.gpkg", "low-voltage": "lv.tif", "targets": "targets.tif"}
GRID_PARQUET = "grid/gridfinder-grid.parquet"
GRID_PMTILES = "grid/gridfinder-grid.pmtiles"
TILE_LAYER = "grid"
# The archive's own attribution: half of the lines come from OpenStreetMap.
TILE_ATTRIBUTION = ("gridfinder (Arderne et al. 2020), CC BY 4.0; "
                    "lines tagged openstreetmap (c) OpenStreetMap contributors")
# Opening view of the PMTiles (lon, lat, zoom): Africa, where most predicted lines are.
MAP_CENTER = (20.0, 5.0, 2)
LV_COG = "low-voltage/lv.tif"
LV_VISUAL = "low-voltage/lv-visual.tif"
TARGETS_COG = "targets/targets.tif"
TARGETS_VISUAL = "targets/targets-visual.tif"
DATA_FILES = (GRID_PARQUET, GRID_PMTILES, LV_COG, LV_VISUAL, TARGETS_COG, TARGETS_VISUAL)

# The two values of the grid's `source` column, and their map colours.
GRID_SOURCES = {
    "gridfinder": ("#e8590c", "Predicted by the gridfinder model"),
    "openstreetmap": ("#1864ab", "Existing line from OpenStreetMap"),
}

# Low-voltage classes (km of low-voltage line per 250 m cell). The breaks
# follow the measured distribution (tools/build_report.json, `low-voltage.quantiles`):
# the median cell is about 0.76 km and the 99th percentile about 6.4 km.
LV_BREAKS = (0.25, 0.5, 1.0, 2.0, 4.0, 8.0)
LV_COLOURS = ("#fec44f", "#fe9929", "#ec7014", "#cc4c02", "#993404", "#662506", "#3f1a04")
TARGETS_COLOUR = "#862e9c"

# Web Mercator zoom level of the full-resolution visual COGs. z10 pixels are
# 153 m at the equator, finer than lv.tif's 250 m cells; z9 pixels (306 m)
# are finer than targets.tif's 15 arc-second (463 m) cells.
LV_VISUAL_ZOOM = 10
TARGETS_VISUAL_ZOOM = 9


def lv_class_labels() -> list[str]:
    """Readable labels of the low-voltage classes, in class order 1..7."""
    b = LV_BREAKS
    fmt = lambda v: f"{v:g}"  # noqa: E731
    out = [f"under {fmt(b[0])} km"]
    out += [f"{fmt(lo)} to {fmt(hi)} km" for lo, hi in zip(b, b[1:])]
    out.append(f"{fmt(b[-1])} km and more")
    return out
