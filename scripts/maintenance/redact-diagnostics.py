#!/usr/bin/env python3
"""Redact common private workstation identifiers from diagnostic text.

Reads text from stdin and writes sanitized text to stdout. This is a best-effort
filter, not a guarantee that arbitrary user-provided secrets are removed.
"""
from __future__ import annotations

import ipaddress
import re
import sys

SECRET_PATTERNS = (
    (re.compile(r"(?i)(\\b(?:authorization)\\s*:\\s*(?:bearer|basic)\\s+)[A-Za-z0-9._~+/=-]+"), r"\\1<SECRET_REDACTED>"),
    (re.compile(r"(?i)(\\b(?:password|passwd|passphrase|api[_-]?key|access[_-]?token|refresh[_-]?token|client[_-]?secret|secret[_-]?key)\\b\\s*[:=]\\s*)(\"[^\"]*\"|'[^']*'|[^\\s,;]+)"), r"\\1<SECRET_REDACTED>"),
    (re.compile(r"\\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[A-Z0-9]{16}|sk-[A-Za-z0-9_-]{20,})\\b"), "<TOKEN_REDACTED>"),
    (re.compile(r"(?im)^-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\\s\\S]*?^-----END [A-Z0-9 ]*PRIVATE KEY-----"), "<PRIVATE_KEY_REDACTED>"),
    (re.compile(r"(?i)(https?://)[^/\\s:@]+:[^@\\s/]+@"), r"\\1<URL_CREDENTIALS_REDACTED>@"),
)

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
    for pattern, replacement in SECRET_PATTERNS + PATTERNS:
        text = pattern.sub(replacement, text)
    return redact_ipv6(text)


def main() -> int:
    sys.stdout.write(redact(sys.stdin.read()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
