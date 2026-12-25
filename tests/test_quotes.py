#!/usr/bin/env python3
"""Every quotation in the catalog appears in the source text it is quoted from.

The READMEs, the hand-written agent guides and the collection descriptions
quote the gridfinder record and paper: the Zenodo record description and the
open-access full text of Arderne et al. (2020). A sync
that picks up a new version must not republish a quotation the new texts no
longer contain, so this gate collects every double-quoted span of three or
more words in catalog/**/*.md and the collection and catalog descriptions,
and fails on any span that none of the source texts contains.

The source texts are those tools/fetch.py writes to <work>/raw for the
record named in tools/upstream.json. Point QUOTE_SOURCES_DIR at that
directory (default ../gridfinder-work/raw). With no source texts the gate fails:
tools/sync.py runs it after each rebuild (a failure restores the previous
catalog), the sync workflow runs it again as a gate, and a hand rebuild must
run it before publishing. Light CI has no source texts and does not run it.

Matching ignores case, whitespace, Markdown emphasis and code marks, and
straight versus curly quotes. An ellipsis (... or the Unicode character)
splits a quotation into parts that must each appear.

    QUOTE_SOURCES_DIR=../gridfinder-work/raw python3 tests/test_quotes.py
"""
from __future__ import annotations

import html
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "catalog"
sys.path.insert(0, str(ROOT / "tools"))

import gridfinder as gf  # noqa: E402

MIN_WORDS = 3
# A quotation: a straight or curly double quote, then text with no double
# quote, then the closing quote, inside one block (see blocks()): a quotation
# may wrap across single line breaks but not across a paragraph, a table row
# or a JSON field. Quoted code inside a quote is matched in parts.
QUOTE = re.compile(r'["\u201c]([^"\u201c\u201d\n]+)["\u201d]')


def norm(text: str, is_html: bool = False) -> str:
    if is_html:  # the Zenodo record description
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"(\w)-\n\s*(\w)", r"\1-\2", text)   # a hyphen at a line break
    text = text.translate({0x2018: "'", 0x2019: "'", 0x201c: '"', 0x201d: '"',
                           0x2013: "-", 0x2014: "-", 0x2212: "-", 0xa0: " "})
    text = re.sub(r"[`*_\\]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def sources(raw: Path) -> list[tuple[str, str]]:
    """The record description and the paper text (tools/fetch.py writes both
    as plain text)."""
    out = []
    for name in (gf.RECORD_DESCRIPTION, gf.PAPER_FILE):
        p = raw / name
        if not p.exists():
            sys.exit(f"FAIL  source text {p} is missing: run tools/fetch.py texts "
                     f"--work <work>")
        out.append((name, norm(p.read_text(errors="replace"))))
    return out


def documents() -> list[tuple[str, str]]:
    docs = []
    for p in sorted(CATALOG.rglob("*.md")):
        text = re.sub(r"```.*?```", " ", p.read_text(), flags=re.S)   # SQL blocks
        text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)          # claim checks
        docs.append((str(p.relative_to(ROOT)), text))
    for p in sorted(CATALOG.rglob("*.json")):
        if p.parent.name == "styles":
            continue
        obj = json.loads(p.read_text())
        parts = [obj.get("description") or "", obj.get("processing_notes") or ""]
        parts += [a.get("description") or "" for a in (obj.get("assets") or {}).values()]
        docs.append((str(p.relative_to(ROOT)), "\n\n".join(parts)))
    return docs


def blocks(text: str) -> list[str]:
    """Paragraphs (split on blank lines), with each Markdown table row and
    list item on its own, and their line breaks folded to spaces, so a quote
    may wrap but an unbalanced quote cannot pair across blocks."""
    out = []
    for para in re.split(r"\n\s*\n", text):
        cur: list[str] = []
        for line in para.split("\n"):
            starts = line.lstrip().startswith(("|", "- ", "* ", "#")) or re.match(r"\s*\d+\. ", line)
            if starts and cur:
                out.append(" ".join(cur))
                cur = []
            cur.append(line.strip())
            if line.lstrip().startswith(("|", "#")):
                out.append(" ".join(cur))
                cur = []
        if cur:
            out.append(" ".join(cur))
    return out


def spans(text: str) -> list[str]:
    out = []
    for m in (m for b in blocks(text) for m in QUOTE.finditer(b)):
        for part in re.split(r"\.\.\.|\u2026", m.group(1)):
            part = norm(part).strip(" .,;:")
            if len(part.split()) >= MIN_WORDS:
                out.append(part)
    return out


def main() -> int:
    raw = Path(os.environ.get("QUOTE_SOURCES_DIR", ROOT.parent / "gridfinder-work" / "raw"))
    srcs = sources(raw)
    bad, seen = [], 0
    for name, text in documents():
        for q in spans(text):
            seen += 1
            if not any(q in s for _, s in srcs):
                bad.append((name, q))
    for name, q in bad:
        print(f"FAIL  {name}: not in any source text: \"{q}\"")
    print(f"{seen} quotation(s) checked against {len(srcs)} source text(s), {len(bad)} missing")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
