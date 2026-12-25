#!/usr/bin/env python3
"""The tracked catalog is what tools/make_catalog.py writes from the tracked state.

Copies tools/ and catalog/ to a temporary directory, runs make_catalog.py
there from tools/build_report.json and tools/upstream.json, and fails on
any generated file that differs from the tracked one, or that the generator
writes and git does not track. A hand edit to a generated file, or a
generator change committed without its output, fails here.

    python3 tests/test_generated.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

with tempfile.TemporaryDirectory() as td:
    tmp = Path(td)
    shutil.copytree(ROOT / "tools", tmp / "tools",
                    ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "catalog", tmp / "catalog")
    res = subprocess.run([sys.executable, "tools/make_catalog.py"], cwd=tmp,
                         capture_output=True, text=True)
    if res.returncode != 0:
        print(res.stdout + res.stderr)
        print("FAIL  make_catalog.py failed")
        raise SystemExit(1)
    bad = []
    for p in sorted((tmp / "catalog").rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(tmp)
        tracked = ROOT / rel
        if not tracked.exists():
            bad.append(f"{rel}: written by make_catalog.py, missing from the tree")
        elif tracked.read_bytes() != p.read_bytes():
            bad.append(f"{rel}: differs from what make_catalog.py writes")
    for b in bad:
        print(f"FAIL  {b}")
    print(f"generated files: {len(bad)} difference(s)")
    raise SystemExit(1 if bad else 0)
