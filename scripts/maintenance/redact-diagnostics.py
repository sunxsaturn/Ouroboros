#!/usr/bin/env python3
"""Redact common private workstation identifiers from diagnostic text.

Reads text from stdin and writes sanitized text to stdout. This is a best-effort
filter, not a guarantee that arbitrary user-provided secrets are removed.
"""
from __future__ import annotations

import ipaddress
import re
import sys

PATTERNS = (
    (re.compile(r"(?i)\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b"), "<MAC_REDACTED>"),
    (re.compile(r"(?i)\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b"), "<UUID_REDACTED>"),
    (re.compile(r"(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?![\w.])"), "<IP_REDACTED>"),
    (re.compile(r"(?i)(\b(?:serial(?:[ _-]?number)?|service[ _-]?tag|asset[ _-]?tag|machine[ _-]?id)\s*[:=]\s*)[^\s,;]+"), r"\1<IDENTIFIER_REDACTED>"),
    (re.compile(r"(?<![\w])/(?:home|root)/[^\s,;]+"), "<PRIVATE_PATH>"),
    (re.compile(r"(?<![\w])/(?:mnt|media|run/media)/[^\s,;]+"), "<MOUNT_PATH>"),
    (re.compile(r"(?<![\w])/dev/disk/by-(?:id|uuid)/[^\s,;]+"), "<DEVICE_PATH>"),
    (re.compile(r"(?<![\w])/run/user/\d+(?:/[^\s,;]*)?"), "<RUNTIME_PATH>"),
)


def redact_ipv6(text: str) -> str:
    # Match IPv6-looking tokens, then validate them to avoid redacting arbitrary
    # colon-delimited diagnostic fields. A zone suffix (for example %enp3s0)
    # is removed together with the address because it identifies an interface.
    candidate = re.compile(r"(?<![\w])(?=[0-9A-Fa-f:.]*:)[0-9A-Fa-f:.]+(?:%[A-Za-z0-9_.-]+)?(?![\w])")

    def replace(match: re.Match[str]) -> str:
        token = match.group(0)
        address = token.rstrip(".,;)]}:")
        suffix = token[len(address):]
        address_only = address.split("%", 1)[0]
        try:
            ipaddress.IPv6Address(address_only)
        except ipaddress.AddressValueError:
            return token
        return "<IPV6_REDACTED>" + suffix

    return candidate.sub(replace, text)


def redact(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return redact_ipv6(text)


def main() -> int:
    sys.stdout.write(redact(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
