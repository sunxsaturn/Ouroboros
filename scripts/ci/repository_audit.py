#!/usr/bin/env python3
"""Audit every tracked Ouroboros file and cross-check installation payloads."""
from __future__ import annotations

import ast
import configparser
import json
import re
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPECIAL_NAMES = {"VERSION", "Makefile", ".ouroboros-managed", ".gitignore", ".editorconfig", ".zshrc"}
SUPPORTED_SUFFIXES = {
    ".editorconfig", ".gitignore", ".md", ".py", ".sh", ".toml", ".txt",
    ".json", ".jsonc", ".svg", ".policy", ".desktop", ".service", ".timer",
    ".ini", ".theme", ".conf", ".css", ".qml", ".lua", ".hl", ".trigger", ".yml", ".yaml",
}
SECRET_PATTERNS = {
    "private-key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    "github-token": re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"),
    "aws-access-key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "slack-token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
}
TEST_SECRET_FIXTURES = {
    "tests/test_diagnostics_redaction.py": (
        "ghp_" + "abcdefghijklmnopqrstuvwxyz123456",
        "AKIA" + "1234567890ABCDEF",
        "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
        "-----END OPENSSH " + "PRIVATE KEY-----",
    ),
}


def strip_jsonc_comments(source: str) -> str:
    """Remove JSONC comments and trailing commas without touching quoted strings."""
    output: list[str] = []
    index = 0
    quoted = escaped = line_comment = block_comment = False
    while index < len(source):
        char = source[index]
        following = source[index + 1] if index + 1 < len(source) else ""
        if quoted:
            output.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            index += 1
        elif line_comment:
            if char == "\n":
                output.append(char)
                line_comment = False
            else:
                output.append(" ")
            index += 1
        elif block_comment:
            if char == "*" and following == "/":
                output.extend((" ", " "))
                block_comment = False
                index += 2
            else:
                output.append("\n" if char == "\n" else " ")
                index += 1
        elif char == '"':
            quoted = True
            output.append(char)
            index += 1
        elif char == "/" and following == "/":
            output.extend((" ", " "))
            line_comment = True
            index += 2
        elif char == "/" and following == "*":
            output.extend((" ", " "))
            block_comment = True
            index += 2
        else:
            output.append(char)
            index += 1
    if block_comment:
        raise ValueError("unterminated JSONC block comment")

    uncommented = "".join(output)
    cleaned: list[str] = []
    index = 0
    quoted = escaped = False
    while index < len(uncommented):
        char = uncommented[index]
        if quoted:
            cleaned.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            index += 1
        elif char == '"':
            quoted = True
            cleaned.append(char)
            index += 1
        elif char == ",":
            lookahead = index + 1
            while lookahead < len(uncommented) and uncommented[lookahead].isspace():
                lookahead += 1
            if lookahead < len(uncommented) and uncommented[lookahead] in "}]":
                index += 1
            else:
                cleaned.append(char)
                index += 1
        else:
            cleaned.append(char)
            index += 1
    return "".join(cleaned)


def parse_jsonc(source: str):
    return json.loads(strip_jsonc_comments(source))


def find_secret_patterns(source: str) -> list[str]:
    return [name for name, pattern in SECRET_PATTERNS.items() if pattern.search(source)]


def mask_known_test_fixtures(path: str, source: str) -> str:
    """Mask only fixed synthetic credentials used by the redaction regression test."""
    for fixture in TEST_SECRET_FIXTURES.get(path, ()):
        if fixture not in source:
            raise ValueError(f"expected synthetic redaction fixture changed in {path}")
        source = source.replace(fixture, "<SYNTHETIC_TEST_FIXTURE>")
    return source


def check_balanced_delimiters(source: str, language: str) -> None:
    """Catch broken braces/brackets in CSS, QML and Lua while ignoring comments/strings."""
    pairs = {")": "(", "]": "[", "}": "{"}
    stack: list[tuple[str, int]] = []
    quote = ""
    escaped = False
    line_comment = False
    block_comment = False
    index = 0
    while index < len(source):
        char = source[index]
        following = source[index + 1] if index + 1 < len(source) else ""
        if line_comment:
            if char == "\n":
                line_comment = False
            index += 1
            continue
        if block_comment:
            if char == "*" and following == "/":
                block_comment = False
                index += 2
            else:
                index += 1
            continue
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            index += 1
            continue
        if char in {"'", '"'}:
            quote = char
            index += 1
            continue
        if char == "/" and following == "*":
            block_comment = True
            index += 2
            continue
        if language in {"qml", "lua"} and char == "/" and following == "/":
            line_comment = True
            index += 2
            continue
        if language == "lua" and char == "-" and following == "-":
            line_comment = True
            index += 2
            continue
        if char in "([{":
            stack.append((char, index))
        elif char in ")]}":
            if not stack or stack[-1][0] != pairs[char]:
                raise ValueError(f"unmatched {char!r} at character {index}")
            stack.pop()
        index += 1
    if quote:
        raise ValueError("unterminated quoted string")
    if block_comment:
        raise ValueError("unterminated block comment")
    if stack:
        char, position = stack[-1]
        raise ValueError(f"unclosed {char!r} at character {position}")


def source_files_from_deployer(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "SOURCE_FILES"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if not isinstance(value, tuple) or not all(isinstance(item, str) for item in value):
                raise ValueError(f"{path}: SOURCE_FILES must be a tuple of paths")
            return set(value)
    raise ValueError(f"{path}: SOURCE_FILES declaration is missing")


def installer_required_paths(source: str) -> set[str]:
    start = source.find("for required in")
    if start < 0:
        raise ValueError("install.sh has no required-component preflight")
    end = source.find("; do", start)
    if end < 0:
        raise ValueError("install.sh required-component preflight is malformed")
    block = source[start:end].splitlines()[1:]
    result: set[str] = set()
    for line in block:
        for item in line.strip().rstrip("\\").split():
            if not re.fullmatch(r"[A-Za-z0-9_./-]+", item):
                raise ValueError(f"install.sh contains an invalid required path: {item!r}")
            result.add(item)
    if not result:
        raise ValueError("install.sh required-component preflight is empty")
    return result


def tracked_files(root: Path) -> set[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True, timeout=15
    )
    paths = {Path(item.decode("utf-8")) for item in result.stdout.split(b"\0") if item}
    if not paths:
        raise ValueError("git ls-files returned no tracked project files")
    return paths


def audit() -> int:
    paths = tracked_files(ROOT)
    errors: list[str] = []
    folded: dict[str, str] = {}
    for relative in sorted(paths, key=lambda item: item.as_posix()):
        name = relative.as_posix()
        key = name.casefold()
        if key in folded and folded[key] != name:
            errors.append(f"case-insensitive path collision: {folded[key]} / {name}")
        folded[key] = name
        if relative.is_absolute() or ".." in relative.parts:
            errors.append(f"unsafe tracked path: {name}")
            continue
        path = ROOT / relative
        try:
            if path.is_symlink() or not path.is_file():
                errors.append(f"tracked path is not a regular file: {name}")
                continue
            raw = path.read_bytes()
            if not raw:
                errors.append(f"empty tracked file: {name}")
                continue
            if b"\0" in raw:
                errors.append(f"binary/NUL content is not covered by the text audit: {name}")
                continue
            source = raw.decode("utf-8")
        except (OSError, UnicodeError) as exc:
            errors.append(f"cannot read UTF-8 file {name}: {exc}")
            continue

        try:
            scan_source = mask_known_test_fixtures(name, source)
        except ValueError as exc:
            errors.append(str(exc))
            scan_source = source
        detected = find_secret_patterns(scan_source)
        if detected:
            errors.append(f"possible embedded credential in {name}: {', '.join(detected)}")

        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES and path.name not in SPECIAL_NAMES:
            errors.append(f"unclassified tracked file type: {name}")
            continue
        try:
            if suffix == ".py":
                compile(source, name, "exec")
            elif suffix == ".sh":
                subprocess.run(["bash", "-n", str(path)], cwd=ROOT, capture_output=True, check=True, timeout=15)
            elif suffix == ".toml":
                tomllib.loads(source)
            elif suffix == ".json":
                json.loads(source)
            elif suffix == ".jsonc":
                parse_jsonc(source)
            elif suffix in {".svg", ".policy"}:
                ET.fromstring(source)
            elif suffix in {".ini", ".theme", ".desktop", ".service", ".timer"}:
                parser = configparser.ConfigParser(interpolation=None, strict=False)
                parser.optionxform = str
                parser.read_string(source)
            elif suffix in {".css", ".qml", ".lua"}:
                check_balanced_delimiters(source, suffix[1:])
        except (SyntaxError, ValueError, json.JSONDecodeError, tomllib.TOMLDecodeError,
                configparser.Error, ET.ParseError, subprocess.SubprocessError, OSError) as exc:
            errors.append(f"file validation failed for {name}: {exc}")

    installer = (ROOT / "install.sh").read_text(encoding="utf-8")
    required = installer_required_paths(installer)
    if 'cmp -s -- "$ROOT/config/hyprland/hyprland.lua" "$CONFIG_HOME/hypr/hyprland.lua"' not in installer:
        errors.append("installer does not verify the complete deployed Hyprland configuration byte-for-byte")
    missing_required = sorted(required - {item.as_posix() for item in paths})
    if missing_required:
        errors.append("installer preflight references untracked/missing files: " + ", ".join(missing_required))

    deployment_sources: set[str] = set()
    for deployer in (
        ROOT / "scripts/install/deploy-settings.py",
        ROOT / "scripts/install/deploy-control-center.py",
        ROOT / "scripts/install/deploy-brand-assets.py",
    ):
        deployment_sources.update(source_files_from_deployer(deployer))
    missing_payloads = sorted(deployment_sources - required)
    if missing_payloads:
        errors.append("deployment payload is not covered by installer preflight: " + ", ".join(missing_payloads))

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        errors.append(f"VERSION is not a three-part semantic version: {version!r}")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    installation = (ROOT / "docs/installation.md").read_text(encoding="utf-8")
    if f"**Current version: `{version}`.**" not in readme:
        errors.append("README current version does not match VERSION")
    if f"# Supported Installation — Ouroboros {version}" not in installation:
        errors.append("installation guide version does not match VERSION")
    if not (ROOT / "docs/releases" / f"{version}.md").is_file():
        errors.append("the current VERSION has no matching release note")

    portable = (ROOT / ".github/workflows/portable-arch-ci.yml").read_text(encoding="utf-8")
    physical = (ROOT / ".github/workflows/physical-ci.yml").read_text(encoding="utf-8")
    runner = (ROOT / "scripts/runner/setup-arch-runner.sh").read_text(encoding="utf-8")
    headless_setup = (ROOT / "scripts/ci/reconfigure-physical-runner.sh").read_text(encoding="utf-8")
    headless_resume = (ROOT / "scripts/ci/complete-physical-runner-service.sh").read_text(encoding="utf-8")
    if "python scripts/ci/repository_audit.py" not in portable or "python scripts/ci/repository_audit.py" not in physical:
        errors.append("repository-wide audit is not required by both CI workflows")
    runs_on = physical.split("runs-on:", 1)[1].split("timeout-minutes:", 1)[0]
    if "wayland" not in runs_on or "wayland" not in runner:
        errors.append("graphical Physical CI must require the Wayland runner label")
    if "--labels arch-headless" not in headless_setup or "arch-headless" not in headless_resume:
        errors.append("isolated service runner must use the distinct arch-headless label")

    # Graphical user services are unprivileged, but still receive defense-in-depth
    # sandboxing. These controls deliberately do not make HOME or /var read-only:
    # wallpaper rotation reads the user's library and writes only ACL-authorized
    # snapshots under /var/lib/sddm/ouroboros.
    service_hardening = (
        "NoNewPrivileges=yes",
        "PrivateTmp=yes",
        "ProtectSystem=full",
        "ProtectKernelTunables=yes",
        "ProtectKernelModules=yes",
        "ProtectControlGroups=yes",
        "LockPersonality=yes",
        "RestrictSUIDSGID=yes",
        "RestrictRealtime=yes",
        "UMask=0077",
    )
    for relative in (
        "systemd/user/arch-hyprland-awww.service",
        "systemd/user/arch-hyprland-waybar.service",
        "systemd/user/arch-hyprland-wallpaper.service",
        "systemd/user/arch-hyprland-wallpaper-restore.service",
    ):
        unit = (ROOT / relative).read_text(encoding="utf-8")
        service_section = unit.split("[Service]", 1)[-1].split("[Install]", 1)[0]
        missing = [item for item in service_hardening if item not in service_section]
        if missing:
            errors.append(f"{relative} is missing systemd hardening: " + ", ".join(missing))
        if "ProtectHome=" in service_section:
            errors.append(f"{relative} must not block access to the user's wallpaper library or settings.")

    # Third-party Actions are immutable commit-pinned and checkout credentials
    # must never persist into subsequent workflow steps.
    for relative in (".github/workflows/portable-arch-ci.yml", ".github/workflows/physical-ci.yml"):
        workflow = (ROOT / relative).read_text(encoding="utf-8")
        workflow_lines = workflow.splitlines()
        try:
            permission_index = workflow_lines.index("permissions:")
        except ValueError:
            permission_index = -1
        if (
            permission_index < 0
            or permission_index + 1 >= len(workflow_lines)
            or workflow_lines[permission_index + 1].strip() != "contents: read"
        ):
            errors.append(f"{relative} must declare contents: read as its workflow permission ceiling.")
        if "persist-credentials: false" not in workflow:
            errors.append(f"{relative} must disable persisted checkout credentials.")
        for line in workflow.splitlines():
            stripped = line.strip()
            if not stripped.startswith("uses:"):
                continue
            reference = stripped.split("uses:", 1)[1].strip()
            if reference.startswith("./"):
                continue
            action, separator, revision = reference.rpartition("@")
            if not separator or not re.fullmatch(r"[0-9a-f]{40}", revision):
                errors.append(f"{relative} uses an unpinned GitHub Action: {reference}")
    if "pull_request:" in physical or "pull_request_target:" in physical:
        errors.append("Physical CI must never execute untrusted pull-request code on the persistent desktop runner.")

    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        raise SystemExit(1)
    print(
        f"PASS: audited all {len(paths)} tracked files; UTF-8, syntax/format checks, "
        "deployment payload coverage, version metadata, secret patterns and runner labels are consistent."
    )
    return len(paths)


if __name__ == "__main__":
    try:
        audit()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f"REPOSITORY AUDIT FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)
