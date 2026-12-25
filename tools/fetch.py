#!/usr/bin/env python3
"""Read the newest gridfinder record on Zenodo and download its files, gently.

    python3 tools/fetch.py probe                    # print the newest record
    python3 tools/fetch.py download --work DIR      # the three data files + texts

Zenodo rate-limits automated clients, and other mirrors read it at the same
time. Every request here is serial, at most one a second, sends a generic
User-Agent (tools/gridfinder.py), and backs off on 429, 403 and 5xx: it waits
the Retry-After header when there is one, otherwise 60 s, 120 s, 240 s. After
the last retry it raises, so a run that Zenodo refuses stops instead of
hammering it. It never routes around a refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import gridfinder as gf  # noqa: E402

RETRY_CODES = {403, 429, 500, 502, 503, 504}
WAITS = (60, 120, 240)
SPACING = 2.0  # seconds between requests
_last = [0.0]


def _open(url: str, timeout: int = 120):
    req = urllib.request.Request(url, headers={"User-Agent": gf.USER_AGENT,
                                               "Accept": "application/json, */*"})
    for attempt in range(len(WAITS) + 1):
        pause = SPACING - (time.monotonic() - _last[0])
        if pause > 0:
            time.sleep(pause)
        _last[0] = time.monotonic()
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRY_CODES or attempt == len(WAITS):
                raise
            retry_after = exc.headers.get("Retry-After", "")
            wait = int(retry_after) if retry_after.isdigit() else WAITS[attempt]
            print(f"{url} answered {exc.code}; waiting {wait} s", file=sys.stderr)
            time.sleep(wait)
        except urllib.error.URLError as exc:
            if attempt == len(WAITS):
                raise
            print(f"network error for {url} ({exc.reason}); waiting {WAITS[attempt]} s",
                  file=sys.stderr)
            time.sleep(WAITS[attempt])
    raise AssertionError("unreachable")


def get_json(url: str) -> dict:
    with _open(url) as r:
        return json.load(r)


def summarize(rec: dict) -> dict:
    """The parts of a Zenodo record JSON this mirror keeps."""
    files = {f["key"]: {"size": f["size"], "checksum": f["checksum"]} for f in rec["files"]}
    meta = rec["metadata"]
    return {
        "record_id": str(rec["id"]),
        "doi": meta.get("doi") or rec.get("doi"),
        "version": meta.get("version"),
        "publication_date": meta.get("publication_date"),
        "license": (meta.get("license") or {}).get("id"),
        "title": meta.get("title"),
        "updated": rec.get("updated"),
        "files": files,
    }


def latest_record() -> dict:
    """The newest version of the gridfinder concept record, in one request.

    /records/<concept>/versions/latest redirects to the newest version.
    """
    return summarize(get_json(f"{gf.ZENODO_API}/{gf.CONCEPT_RECID}/versions/latest"))


def versions(record_id: str) -> list[dict]:
    """Every version of the concept record, from one of its version records
    (the endpoint answers 404 for the concept id). Anonymous pages hold at
    most 25 records (Zenodo answers 400 above that), so follow links.next;
    gridfinder has 3 versions, one request."""
    url = f"{gf.ZENODO_API}/{record_id}/versions?size=25&sort=version"
    out: list[dict] = []
    while url:
        page = get_json(url)
        out += [summarize(h) for h in page["hits"]["hits"]]
        url = page.get("links", {}).get("next")
    return out


def md5_file(path: Path) -> str:
    h = hashlib.md5()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def download_file(record_id: str, key: str, dest: Path, expect_md5: str) -> Path:
    """Download one record file to dest, checked against Zenodo's md5.

    A file already at dest with the right md5 is kept (no request).
    """
    want = expect_md5.removeprefix("md5:")
    if dest.exists() and md5_file(dest) == want:
        print(f"have  {dest.name} (md5 matches)")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    url = f"{gf.ZENODO_API}/{record_id}/files/{key}/content"
    print(f"get   {url}")
    with _open(url, timeout=900) as r, tmp.open("wb") as f:
        shutil.copyfileobj(r, f, 1 << 22)
    got = md5_file(tmp)
    if got != want:
        tmp.unlink()
        raise SystemExit(f"{key}: md5 {got} does not match the record's {want}")
    tmp.replace(dest)
    return dest


def text_of(markup: str) -> str:
    """Markup to one line of plain text, as the quotation test compares it."""
    markup = re.sub(r"<(script|style)\b.*?</\1>", " ", markup, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def download_texts(rec: dict, work: Path) -> None:
    """The texts the catalog quotes, into work/raw: the record's description
    (one Zenodo request) and the paper's open-access full text."""
    raw = work / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    meta = get_json(f"{gf.ZENODO_API}/{rec['record_id']}")["metadata"]
    (raw / gf.RECORD_DESCRIPTION).write_text(text_of(meta.get("description") or "") + "\n")
    with _open(gf.PAPER_XML) as r:
        (raw / gf.PAPER_FILE).write_text(text_of(r.read().decode("utf-8")) + "\n")


def download(rec: dict, work: Path) -> dict[str, Path]:
    """The three data files of `rec` into work/raw, md5-checked; records the
    sha256 of each in rec["files"][key]["sha256"] for the source assets."""
    out = {}
    for key in gf.SOURCE_FILES:
        if key not in rec["files"]:
            raise SystemExit(f"record {rec['record_id']} has no file {key}")
        out[key] = download_file(rec["record_id"], key, work / "raw" / key,
                                 rec["files"][key]["checksum"])
        rec["files"][key]["sha256"] = sha256_file(out[key])
    download_texts(rec, work)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "download", "texts"])
    ap.add_argument("--work", type=Path, default=Path("../gridfinder-work"))
    a = ap.parse_args()
    rec = latest_record()
    if a.cmd == "probe":
        print(json.dumps(rec, indent=1))
    elif a.cmd == "texts":
        download_texts(rec, a.work)
    else:
        download(rec, a.work)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
