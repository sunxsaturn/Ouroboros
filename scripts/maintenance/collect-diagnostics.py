#!/usr/bin/env python3
"""Emit a small, allowlisted, best-effort-redacted diagnostics report.

The collector runs only fixed commands with fixed arguments. It never invokes a
shell, reads environment variables, traverses user files, inspects disks or
mounts, writes a report, or sends data over the network. Review stdout before
sharing it; redaction is not a guarantee against every private identifier.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REDACTOR_PATH = HERE / "redact-diagnostics.py"
SPEC = importlib.util.spec_from_file_location("diagnostics_redactor", REDACTOR_PATH)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Cannot load diagnostics redactor.")
REDACTOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(REDACTOR)

COMMANDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Kernel", ("uname", "-sr")),
    ("Installed packages", ("pacman", "-Q")),
    ("Hyprland version", ("hyprctl", "version")),
    ("Failed user services", ("systemctl", "--user", "--failed", "--no-legend", "--plain")),
)
MAX_OUTPUT_BYTES = 256 * 1024
TIMEOUT_SECONDS = 8


def os_release() -> str:
    path = Path("/etc/os-release")
    if not path.is_file():
        return "[unavailable]\n"
    allowed = {"NAME", "VERSION", "ID"}
    lines: list[str] = []
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            key, separator, value = line.partition("=")
            if separator and key in allowed:
                lines.append(f"{key}={value}")
    except OSError:
        return "[unavailable]\n"
    return "\n".join(lines) + ("\n" if lines else "[unavailable]\n")


def run_fixed_command(command: tuple[str, ...]) -> str:
    try:
        result = subprocess.run(
            list(command),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=TIMEOUT_SECONDS,
            check=False,
            shell=False,
            env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
        )
    except FileNotFoundError:
        return f"[not installed: {command[0]}]\n"
    except subprocess.TimeoutExpired:
        return "[timed out; omitted]\n"
    except OSError:
        return "[unavailable; omitted]\n"
    output = result.stdout or ""
    encoded = output.encode("utf-8", errors="replace")
    if len(encoded) > MAX_OUTPUT_BYTES:
        output = encoded[:MAX_OUTPUT_BYTES].decode("utf-8", errors="ignore")
        output += "\n[output truncated]\n"
    if result.returncode != 0:
        output += f"\n[command exited {result.returncode}]\n"
    return output or "[no output]\n"


def collect() -> str:
    sections = [("Operating system", os_release())]
    sections.extend((label, run_fixed_command(command)) for label, command in COMMANDS)
    report = ["ARCH HYPRLAND DESKTOP — LOCAL DIAGNOSTICS\n"]
    for label, content in sections:
        report.append(f"\n===== {label} =====\n")
        report.append(REDACTOR.redact(content))
        if not content.endswith("\n"):
            report.append("\n")
    report.append(
        "\nReview this report before sharing. It is not uploaded or saved automatically.\n"
        "The collector uses a fixed allowlist; redaction remains best-effort.\n"
    )
    return "".join(report)


def main() -> int:
    if os.geteuid() == 0:
        print("Refusing: run as the normal desktop user, never with sudo.", file=sys.stderr)
        return 3
    sys.stdout.write(collect())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
