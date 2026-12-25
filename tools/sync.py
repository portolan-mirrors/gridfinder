#!/usr/bin/env python3
"""Keep the mirror in step with the newest gridfinder version on Zenodo.

    python3 tools/sync.py --work ../gridfinder-work [--dry-run] [--force]
                          [--memory 30GB] [--threads 16]

gridfinder versions are records under one Zenodo concept record
(10.5281/zenodo.3369106): 1.0.0 and 1.1.0 (2019-08-15) and 1.1.1
(2020-01-16), whose three data files are byte for byte those of 1.1.0. Each
run:

1. Probe, cheaply: one request to Zenodo's API for the newest version of the
   concept record (tools/fetch.py latest_record), compared with
   tools/upstream.json. A record whose licence is not cc-by-4.0, or that
   lacks grid.gpkg, lv.tif or targets.tif, stops the run with an error and
   publishes nothing.
2. Decide (decide()):
   - same record, same md5 for the three files: nothing is due. The run
     records the time of the check in tools/upstream.json, prints
     `changed=false` and stops; the workflow publishes and commits nothing.
   - a new record with the same three md5s (as 1.1.0 -> 1.1.1 was): the
     metadata is due. The record and its predecessor move in
     tools/upstream.json, the record texts are fetched for the quotation
     test, and tools/make_catalog.py rewrites the catalog. No data is
     downloaded or uploaded.
   - any md5 changed: new files may be a new model run, so the run stops
     with an error (the workflow opens an issue) and publishes nothing. A
     maintainer reads the new record and paper, updates MODEL_YEAR,
     INPUT_YEARS and REVIEWED_MD5 in tools/gridfinder.py, and runs with
     --force.
   - --force, with the reviewed files: the data is due. The three files and
     the texts are downloaded (serially, md5-checked), and
     tools/build_data.py, tools/thumbnail.py and tools/make_catalog.py
     rebuild everything into <work>/publish.
   When the record moves, one more request lists every version of the
   concept record, so tools/upstream.json's history (newest first) holds
   each earlier version, including any published between two runs.
3. Print `changed=true` and `data=true|false`. The workflow uploads the data
   first (when data=true) and the metadata last.

A failure anywhere after the probe restores tools/upstream.json,
tools/build_report.json and every generated catalog file, so the next run
sees the same change. In GitHub Actions it also writes the outputs to
$GITHUB_OUTPUT.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import fetch  # noqa: E402
import gridfinder as gf  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
UPSTREAM = ROOT / "tools" / "upstream.json"
STATE = [UPSTREAM, ROOT / "tools" / "build_report.json"]
HAND_WRITTEN = {"AGENTS.md"}
PY = sys.executable


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def output(**kv) -> None:
    gh = os.environ.get("GITHUB_OUTPUT")
    for k, v in kv.items():
        print(f"{k}={v}")
        if gh:
            with open(gh, "a") as f:
                f.write(f"{k}={v}\n")


def md5s(rec: dict) -> dict[str, str]:
    return {k: rec["files"].get(k, {}).get("checksum") for k in gf.SOURCE_FILES}


def vet(latest: dict) -> None:
    """Stop on a record this mirror cannot republish as it is."""
    if latest.get("license") != "cc-by-4.0":
        raise SystemExit(f"record {latest['record_id']}: licence {latest.get('license')!r}, "
                         "not cc-by-4.0; review it before mirroring")
    missing = [k for k in gf.SOURCE_FILES if k not in latest["files"]]
    if missing:
        raise SystemExit(f"record {latest['record_id']} has no {missing}: the file layout "
                         "changed; adapt tools/ before mirroring it")


def reviewed(latest: dict) -> None:
    """Stop on files whose model year nobody has reviewed."""
    bad = gf.unreviewed(latest)
    if bad:
        raise SystemExit(f"record {latest['record_id']} ({latest['version']}) changes "
                         f"{', '.join(bad)}: new files may be a new model run. Read the "
                         "record and paper, update MODEL_YEAR, INPUT_YEARS and "
                         "REVIEWED_MD5 in tools/gridfinder.py, then run tools/sync.py --force")


def history_of(versions: list[dict], latest: dict) -> list[dict]:
    """Every version but `latest`, newest first."""
    def key(h: dict):
        nums = tuple(int(x) if x.isdigit() else 0 for x in str(h.get("version", "")).split("."))
        return (h.get("publication_date") or "", nums)
    return [{k: h[k] for k in ("record_id", "doi", "version", "publication_date")}
            for h in sorted(versions, key=key, reverse=True)
            if h["record_id"] != latest["record_id"]]


def decide(current: dict, latest: dict) -> tuple[str, str] | None:
    """('data' | 'metadata', reason), or None when the mirror is current."""
    changed = [k for k in gf.SOURCE_FILES if md5s(current)[k] != md5s(latest)[k]]
    if changed:
        return "data", (f"record {latest['record_id']} ({latest['version']}): "
                        f"{', '.join(changed)} changed")
    if latest["record_id"] != current["record_id"]:
        return "metadata", (f"new record {latest['record_id']} (version {latest['version']}, "
                            f"published {latest['publication_date']}) replaces "
                            f"{current['record_id']} with the same three files")
    return None


def advance(up: dict, latest: dict, stamp: str, versions: list[dict] | None = None) -> dict:
    """upstream.json after moving to `latest`; keeps the sha256 of unchanged files.
    `versions` (fetch.versions()) rebuilds the history when the record moves."""
    rec = json.loads(json.dumps(latest))
    for k in gf.SOURCE_FILES:
        old = up["record"]["files"].get(k, {})
        if old.get("checksum") == rec["files"][k]["checksum"] and "sha256" in old:
            rec["files"][k]["sha256"] = old["sha256"]
    out = dict(up)
    if latest["record_id"] != up["record"]["record_id"] and versions:
        out["history"] = history_of(versions, latest)
    elif latest["record_id"] != up["record"]["record_id"]:
        out["history"] = [{k: up["record"][k] for k in
                           ("record_id", "doi", "version", "publication_date")},
                          *[h for h in up.get("history", [])
                            if h["record_id"] != latest["record_id"]]]
    out.update(record=rec, checked=stamp, synced=stamp)
    return out


def generated() -> list[Path]:
    cat = ROOT / "catalog"
    return [p for p in cat.rglob("*") if p.is_file() and p.suffix in (".json", ".md", ".png")
            and p.name not in HAND_WRITTEN]


def snapshot() -> Path:
    d = Path(tempfile.mkdtemp(prefix="gridfinder-sync-"))
    for p in STATE + generated():
        if p.exists():
            dst = d / p.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
    return d


def restore(snap: Path) -> None:
    for p in STATE + generated():
        if not (snap / p.relative_to(ROOT)).exists():
            p.unlink(missing_ok=True)
    for src in snap.rglob("*"):
        if src.is_file():
            dst = ROOT / src.relative_to(snap)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)


def run(*args: str) -> None:
    print("+ " + " ".join(args), flush=True)
    subprocess.run([PY, *args], check=True, cwd=ROOT)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", type=Path, required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="rebuild the data even if nothing moved")
    ap.add_argument("--memory", default="30GB")
    ap.add_argument("--threads", type=int, default=16)
    a = ap.parse_args()
    up = json.loads(UPSTREAM.read_text())
    latest = fetch.latest_record()
    vet(latest)
    due = decide(up["record"], latest)
    if a.force:
        due = ("data", f"--force: rebuild record {latest['record_id']}")
    if due is None:
        print(f"record {latest['record_id']} ({latest['version']}) is the published version")
        if not a.dry_run:
            up["checked"] = now()
            UPSTREAM.write_text(json.dumps(up, indent=1) + "\n")
        output(changed="false", data="false")
        return 0
    kind, reason = due
    if kind == "data":
        reviewed(latest)
    if a.dry_run:
        print(f"dry run: would rebuild the {kind}: {reason}")
        output(changed="false", data="false")
        return 0
    print(f"rebuild the {kind}: {reason}")
    snap = snapshot()
    work = a.work.resolve()
    try:
        work.mkdir(parents=True, exist_ok=True)
        stamp = now()
        moved = latest["record_id"] != up["record"]["record_id"]
        new = advance(up, latest, stamp, fetch.versions() if moved else None)
        if kind == "data":
            fetch.download(new["record"], work)
        else:
            fetch.download_texts(new["record"], work)
        UPSTREAM.write_text(json.dumps(new, indent=1) + "\n")
        if kind == "data":
            run("tools/build_data.py", "--work", str(work), "--memory", a.memory,
                "--threads", str(a.threads))
            try:
                run("tools/thumbnail.py", "--data-dir", str(work / "publish"))
            except subprocess.CalledProcessError:
                print("thumbnail render failed; the previous thumbnails stay")
        run("tools/make_catalog.py")
        print("+ tests/test_quotes.py", flush=True)
        subprocess.run([PY, "tests/test_quotes.py"], check=True, cwd=ROOT,
                       env={**os.environ, "QUOTE_SOURCES_DIR": str(work / "raw")})
    except BaseException:
        restore(snap)
        print("sync failed; restored the state files and the catalog", file=sys.stderr)
        raise
    finally:
        shutil.rmtree(snap, ignore_errors=True)
    output(changed="true", data="true" if kind == "data" else "false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
