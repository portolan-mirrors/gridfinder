#!/usr/bin/env python3
"""Check the collection layout, the item-index rule and the data assets.

Every collection here is a single-file collection (PORTO-CORE-017, rashid
PTL-COL-001): its data is a collection-level asset and it links no items, so
it needs no items.parquet. The rule is still enforced: a collection that
links items must carry an `items` asset (role collection-mirror,
./items.parquet). Both branches are tested on synthetic collections below,
so a future collection with items cannot slip through.

Structure (always): each collection has no item links and no item
directories, its data and visual assets name the files of
tools/gridfinder.py with the size and checksum of tools/build_report.json,
and the PMTiles asset and the rel:pmtiles link name the same file.

Bytes (when LAYOUT_DATA_DIR names the built publish directory, or the
default ../gridfinder-work/publish exists and CI_LIGHT is unset): every
published data file exists with that size and sha256.

    python3 tests/test_layout.py
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
sys.path.insert(0, str(ROOT / "tools"))

import gridfinder as gf  # noqa: E402

errors: list[str] = []


def needs_items_parquet(coll: dict) -> bool:
    """A collection that links items needs items.parquet; a single-file one does not."""
    return any(lk["rel"] == "item" for lk in coll["links"])


def items_parquet_ok(coll: dict) -> bool:
    a = (coll.get("assets") or {}).get("items")
    return bool(a) and a["href"] == "./items.parquet" and a["roles"] == ["collection-mirror"]


# The rule and its exemption, on synthetic collections.
assert needs_items_parquet({"links": [{"rel": "item", "href": "./a/a.json"}]})
assert not items_parquet_ok({"links": [{"rel": "item", "href": "./a/a.json"}], "assets": {}})
assert not needs_items_parquet({"links": [{"rel": "root", "href": "../catalog.json"}],
                                "assets": {"data": {"href": "./data.parquet"}}})

report = json.loads((ROOT / "tools" / "build_report.json").read_text())
data_dir = os.environ.get("LAYOUT_DATA_DIR")
default = ROOT.parent / "gridfinder-work" / "publish"
if not data_dir and not os.environ.get("CI_LIGHT") and default.exists():
    data_dir = str(default)

EXPECT = {
    "grid": {"data": (gf.GRID_PARQUET, report["grid"]["parquet"]),
             "pmtiles": (gf.GRID_PMTILES, report["grid"]["pmtiles"])},
    "low-voltage": {"data": (gf.LV_COG, report["low-voltage"]["data"]),
                    "visual": (gf.LV_VISUAL, report["low-voltage"]["visual"])},
    "targets": {"data": (gf.TARGETS_COG, report["targets"]["data"]),
                "visual": (gf.TARGETS_VISUAL, report["targets"]["visual"])},
}

for cid in gf.COLLECTIONS:
    coll = json.loads((CATALOG / cid / "collection.json").read_text())
    if needs_items_parquet(coll) and not items_parquet_ok(coll):
        errors.append(f"{cid}: links items but has no items asset at ./items.parquet")
    if needs_items_parquet(coll):
        errors.append(f"{cid}: links items; this catalog's collections are single-file")
    dirs = sorted(p.name for p in (CATALOG / cid).iterdir() if p.is_dir() and p.name != "styles")
    if dirs:
        errors.append(f"{cid}: unexpected item directories {dirs}")
    for key, (rel, info) in EXPECT[cid].items():
        a = coll["assets"].get(key)
        want = "./" + Path(rel).name
        if not a or a["href"] != want or Path(rel).parent.name != cid:
            errors.append(f"{cid}: asset {key} should be {want}")
            continue
        if (a["file:size"], a["file:checksum"]) != (info["file:size"], info["file:checksum"]):
            errors.append(f"{cid}: asset {key} size or checksum differs from the build report")
        if data_dir:
            path = Path(data_dir) / rel
            if not path.exists():
                errors.append(f"{cid}: {path} is missing")
                continue
            h = hashlib.sha256()
            with path.open("rb") as f:
                for chunk in iter(lambda: f.read(1 << 22), b""):
                    h.update(chunk)
            if (path.stat().st_size, "1220" + h.hexdigest()) != (a["file:size"],
                                                                 a["file:checksum"]):
                errors.append(f"{cid}: {path} size or sha256 differs from the asset")
    if cid == "grid":
        pm = [lk for lk in coll["links"] if lk["rel"] == "pmtiles"]
        if len(pm) != 1 or pm[0]["href"] != coll["assets"]["pmtiles"]["href"] \
                or not pm[0].get("pmtiles:layers"):
            errors.append("grid: the rel:pmtiles link must name the PMTiles asset, with layers")
        if "visual" not in coll["assets"]["pmtiles"]["roles"]:
            errors.append("grid: the PMTiles asset needs the visual role")

for e in errors:
    print(f"error  {e}")
print(f"layout: {len(errors)} error(s)" + ("" if data_dir else " (structure only)"))
raise SystemExit(1 if errors else 0)
