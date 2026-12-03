#!/usr/bin/env python3
"""Read-only readiness probe for live Wallpaper acceptance in a Hyprland session."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from wallpaper.session import collect_session as collect  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = parser.parse_args()
    report = collect()
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("Wallpaper live-session readiness")
        print(f"Status: {report['status']}")
        for key, value in report["checks"].items():
            print(f"- {key}: {value}")
        for blocker in report["blockers"]:
            print(f"BLOCKED: {blocker}")
        for note in report["notes"]:
            print(f"NOTE: {note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
