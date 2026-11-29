#!/usr/bin/env python3
"""Redact common private workstation identifiers from diagnostic text.

Reads text from stdin and writes sanitized text to stdout. This is a best-effort
filter, not a guarantee that arbitrary user-provided secrets are removed.
"""
from __future__ import annotations

import re
import sys

PATTERNS = (
    (re.compile(r"(?i)\\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\\b"), "<MAC_REDACTED>"),
    (re.compile(r"(?i)\\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\\b"), "<UUID_REDACTED>"),
    (re.compile(r"(?<![\\w.])(?:\\d{1,3}\\.){3}\\d{1,3}(?![\\w.])"), "<IP_REDACTED>"),
    (re.compile(r"(?i)(\\b(?:serial(?: number)?|service tag)\\s*[:=]\\s*)[^\\s,;]+"), r"\\1<SERIAL_REDACTED>"),
    (re.compile(r"(?<![\\w])/(?:home|root)/[^\\s,;]+"), "<PRIVATE_PATH>"),
    (re.compile(r"(?<![\\w])/(?:mnt|media)/[^\\s,;]+"), "<MOUNT_PATH>"),
    (re.compile(r"(?<![\\w])/dev/disk/by-(?:id|uuid)/[^\\s,;]+"), "<DEVICE_PATH>"),
    (re.compile(r"(?<![\\w])/run/user/\\d+(?:/[^\\s,;]*)?"), "<RUNTIME_PATH>"),
)


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def main() -> int:
    sys.stdout.write(redact(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
