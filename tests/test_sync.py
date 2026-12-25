#!/usr/bin/env python3
"""Unit tests of the sync decision (no network).

    python3 tests/test_sync.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import gridfinder as gf  # noqa: E402
import sync  # noqa: E402


def rec(record_id: str, lv: str = "bb", licence: str = "cc-by-4.0", drop: str = "") -> dict:
    files = {"grid.gpkg": {"size": 1, "checksum": "md5:aa"},
             "lv.tif": {"size": 1, "checksum": f"md5:{lv}"},
             "targets.tif": {"size": 1, "checksum": "md5:cc"}}
    files.pop(drop, None)
    return {"record_id": record_id, "version": "1.1." + record_id, "license": licence,
            "publication_date": "2020-01-16", "doi": f"10.5281/zenodo.{record_id}",
            "files": files}


fails = 0


def check(name: str, ok: bool) -> None:
    global fails
    print(("ok    " if ok else "FAIL  ") + name)
    fails += not ok


def stops(fn) -> bool:
    try:
        fn()
    except SystemExit:
        return True
    return False


check("same record, same files: nothing due", sync.decide(rec("1"), rec("1")) is None)
d = sync.decide(rec("1"), rec("2"))
check("new record with the same files: metadata only", d is not None and d[0] == "metadata")
d = sync.decide(rec("1"), rec("2", lv="dd"))
check("new record with a changed file: data", d is not None and d[0] == "data"
      and "lv.tif" in d[1])
d = sync.decide(rec("1"), rec("1", lv="dd"))
check("same record, changed file: data", d is not None and d[0] == "data")
check("a non-CC-BY record stops", stops(lambda: sync.vet(rec("2", licence="cc-by-nc-4.0"))))
check("a record without targets.tif stops", stops(lambda: sync.vet(rec("2", drop="targets.tif"))))
check("a good record passes", not stops(lambda: sync.vet(rec("2"))))

cur = rec("1")
for f in cur["files"].values():
    f["sha256"] = "00"
up = {"record": cur, "history": [{"record_id": "0", "doi": "x", "version": "1.0.0",
                                  "publication_date": "2019-08-15"}]}
new = sync.advance(up, rec("2", lv="dd"), "2027-01-01T00:00:00Z")
check("advance moves the old record to the front of history",
      [h["record_id"] for h in new["history"]] == ["1", "0"])
check("advance keeps the sha256 of unchanged files",
      new["record"]["files"]["grid.gpkg"].get("sha256") == "00")
check("advance drops the sha256 of changed files",
      "sha256" not in new["record"]["files"]["lv.tif"])
check("advance sets synced and checked",
      new["synced"] == new["checked"] == "2027-01-01T00:00:00Z")
same = sync.advance(up, rec("1"), "2027-01-01T00:00:00Z")
check("advance on the same record keeps history", [h["record_id"] for h in same["history"]] == ["0"])

def ver(record_id: str, version: str, date: str) -> dict:
    return {"record_id": record_id, "doi": f"10.5281/zenodo.{record_id}", "version": version,
            "publication_date": date, "files": {}}


versions = [ver("1", "1.1.0", "2019-08-15"), ver("3", "1.3.0", "2021-01-01"),
            ver("0", "1.0.0", "2019-08-15"), ver("2", "1.2.0", "2020-06-01")]
skipped = sync.advance(up, rec("3"), "2027-01-01T00:00:00Z", versions)
check("advance with the version list records a version published between two runs",
      [h["record_id"] for h in skipped["history"]] == ["2", "1", "0"])


def reviewed_rec(**md5) -> dict:
    files = {k: {"size": 1, "checksum": md5.get(k.split(".")[0], v)}
             for k, v in gf.REVIEWED_MODELS[-1]["md5"].items()}
    return {"record_id": "9", "version": "9", "files": files}


check("changed files whose model year was not reviewed stop the sync",
      stops(lambda: sync.reviewed(reviewed_rec(lv="md5:ffff"))))
check("the reviewed files pass", not stops(lambda: sync.reviewed(reviewed_rec())))

import fetch  # noqa: E402


def page(ids, nxt=None):
    hits = [{"id": i, "files": [], "metadata": {"version": f"v{i}"}} for i in ids]
    return {"hits": {"hits": hits}, "links": {"next": nxt} if nxt else {}}


asked: list[str] = []
pages = {"p2": page([1, 0])}


def fake_get_json(url):
    asked.append(url)
    return pages.get(url) or page([3, 2], nxt="p2")


real_get_json, fetch.get_json = fetch.get_json, fake_get_json
try:
    got = [v["record_id"] for v in fetch.versions("3")]
finally:
    fetch.get_json = real_get_json
check("versions() asks a version record for pages of 25 and follows links.next",
      got == ["3", "2", "1", "0"] and "/3/versions?size=25" in asked[0] and asked[1] == "p2")

real = json.loads((ROOT / "tools" / "upstream.json").read_text())
check("upstream.json records the three files with md5 and sha256",
      all(real["record"]["files"][k]["checksum"].startswith("md5:")
          and len(real["record"]["files"][k].get("sha256", "")) == 64
          for k in ("grid.gpkg", "lv.tif", "targets.tif")))
raise SystemExit(1 if fails else 0)
