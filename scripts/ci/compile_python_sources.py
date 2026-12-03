#!/usr/bin/env python3
"""Compile project Python sources without writing bytecode."""
from pathlib import Path

for root in (Path("scripts"), Path("tests")):
    for source in root.rglob("*.py"):
        compile(source.read_text(encoding="utf-8"), str(source), "exec")
print("PASS: all project Python sources compile.")
