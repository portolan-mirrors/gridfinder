#!/usr/bin/env python3
"""Run every ```sql and ```python block and every claim check in catalog/**/*.md.

A ```sql block fails on an error or on no rows. A claim check is an HTML
comment beside a claim whose text, from its first SELECT or WITH on, is a
query that returns the rows contradicting the claim (the convention the
catalog grader reads); it runs on a fresh connection with no extension
loaded, as the grader runs it, and fails on an error or on any row.

The queries read the published URLs. Set QUERY_DATA_DIR to a local build
(for example ../gridfinder-work/publish) to run them against local files
before publishing: each published URL whose file exists in that directory is
rewritten to it, and the others still read the bucket.

A ```python block (the raster recipes) runs in its own isolated interpreter
(python -I, from an empty directory, 10 minute limit) with the same URL
rewriting, and fails on a non-zero exit or on no output.

Marker before a fence, on its own line:
    <!-- query: no-rows -->   the query may return no rows
Some docs also make claims of the form "this returns 0"; a block whose
first result cell is 0 is accepted only when the prose just before the
fence says "returns 0".

Skips (exit 0) when duckdb is not installed, so the light CI job still runs
the structural gates; the scheduled docs-check workflow installs it.

    python3 tests/test_queries.py
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = "https://data.source.coop/portolan-mirrors/gridfinder/"
URL = re.compile(re.escape(PUBLIC) + r"[^'\"\s)]+")
FENCE = re.compile(r"```sql\n(.*?)```", re.S)
PY_FENCE = re.compile(r"```python\n(.*?)```", re.S)
COMMENT = re.compile(r"<!--(.*?)-->", re.S)
CLAIM_SQL = re.compile(r"\b(SELECT|WITH)\b", re.I)

try:
    import duckdb
except ImportError:
    print("skip  duckdb is not installed")
    raise SystemExit(0)


def blocks():
    for md in sorted((ROOT / "catalog").rglob("*.md")):
        text = md.read_text()
        for m in FENCE.finditer(text):
            before = text[:m.start()].rstrip().splitlines()[-1:] or [""]
            yield md.relative_to(ROOT), m.group(1), before[0]


def python_blocks():
    for md in sorted((ROOT / "catalog").rglob("*.md")):
        for m in PY_FENCE.finditer(md.read_text()):
            yield md.relative_to(ROOT), m.group(1)


def run_python(code: str) -> tuple[bool, str]:
    with tempfile.TemporaryDirectory() as d:
        script = Path(d) / "recipe.py"
        script.write_text(code)
        run = Path(d) / "cwd"
        run.mkdir()
        try:
            res = subprocess.run([sys.executable, "-I", str(script)], cwd=run,
                                 capture_output=True, text=True, timeout=600)
        except subprocess.TimeoutExpired:
            return False, "timed out after 600 s"
    if res.returncode:
        return False, (res.stderr.strip().splitlines() or ["exit %d" % res.returncode])[-1]
    if not res.stdout.strip():
        return False, "printed nothing"
    return True, res.stdout.strip().splitlines()[-1]


def claims():
    for md in sorted((ROOT / "catalog").rglob("*.md")):
        for m in COMMENT.finditer(md.read_text()):
            hit = CLAIM_SQL.search(m.group(1))
            if hit:
                yield md.relative_to(ROOT), m.group(1)[hit.start():].strip()


def localize(sql: str, local: str | None) -> str:
    if not local:
        return sql
    base = Path(local).resolve()

    def swap(m: re.Match) -> str:
        rel = m.group(0)[len(PUBLIC):]
        path = base / rel
        if not path.exists():
            return m.group(0)
        return str(path) + ("/" if rel.endswith("/") else "")

    return URL.sub(swap, sql)


def main() -> int:
    local = os.environ.get("QUERY_DATA_DIR")
    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
    failures = 0
    n = 0
    for path, sql, before in blocks():
        n += 1
        sql = localize(sql, local)
        try:
            # DuckDB parses the block itself, so a ';' inside a string or a
            # comment is fine; the result is that of the last statement.
            rows = None
            for stmt in con.extract_statements(sql):
                rows = con.execute(stmt).fetchall()
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL  {path}: {exc}".splitlines()[0])
            failures += 1
            continue
        if not rows and "query: no-rows" not in before:
            print(f"FAIL  {path}: no rows\n{sql}")
            failures += 1
            continue
        zero = "returns 0" in before
        if zero and rows[0][0] != 0:
            print(f"FAIL  {path}: the prose says this returns 0, it returned {rows[0][0]}")
            failures += 1
            continue
        # A single count that comes back 0 is an empty result in disguise.
        if not zero and len(rows) == 1 and len(rows[0]) == 1 and rows[0][0] in (0, None):
            print(f"FAIL  {path}: the single value is {rows[0][0]}; mark it 'returns 0' "
                  "if that is the documented answer")
            failures += 1
            continue
        print(f"ok    {path}: {len(rows)} row(s), first {rows[0] if rows else None}")
    for path, code in python_blocks():
        n += 1
        ok, out = run_python(localize(code, local))
        if not ok:
            print(f"FAIL  {path} python block: {out}")
            failures += 1
            continue
        print(f"ok    {path}: python block printed {out!r}")
    for path, sql in claims():
        n += 1
        sql = localize(sql, local)
        try:
            # A claim check runs alone (the grader runs it that way), so it
            # gets a fresh connection with no extension loaded by hand.
            bare = duckdb.connect()
            rows = None
            for stmt in bare.extract_statements(sql):
                rows = bare.execute(stmt).fetchall()
            bare.close()
        except Exception as exc:  # noqa: BLE001
            print(f"FAIL  {path} claim check: {exc}".splitlines()[0])
            failures += 1
            continue
        if rows:
            print(f"FAIL  {path} claim check returned {len(rows)} contradicting row(s), "
                  f"first {rows[0]}\n{sql}")
            failures += 1
            continue
        print(f"ok    {path}: claim holds")
    print(f"{n} queries and claim checks, {failures} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
