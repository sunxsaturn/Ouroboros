#!/usr/bin/env bash
# Register this unprivileged Arch desktop account as Ouroboros' trusted physical CI runner.
set -Eeuo pipefail
umask 077

REPOSITORY="sunxsaturn/Ouroboros"
RUNNER_LABELS="arch-desktop,archlinux,wayland"
RUNNER_PARENT="$HOME/.local/share/ouroboros"
RUNNER_DIR="$RUNNER_PARENT/github-runner"
SERVICE_DIR="$HOME/.config/systemd/user"
SERVICE_FILE="$SERVICE_DIR/ouroboros-github-runner.service"
STAGING=""
REGISTRATION_TOKEN=""

fail() {
    printf 'Runner setup stopped: %s\n' "$*" >&2
    exit 1
}
cleanup() {
    REGISTRATION_TOKEN=""
    if [[ -n "$STAGING" && -d "$STAGING" ]]; then
        rm -rf -- "$STAGING"
    fi
}
trap cleanup EXIT

[[ $EUID -ne 0 ]] || fail "Run as your normal desktop user, never with sudo."
[[ -n "${HOME:-}" && -d "$HOME" ]] || fail "HOME is missing or unavailable."
[[ "$(uname -m)" == "x86_64" ]] || fail "This runner setup currently supports x86_64 only."
[[ -r /etc/os-release ]] || fail "Cannot identify the operating system."
# shellcheck disable=SC1091
. /etc/os-release
[[ "${ID:-}" == "arch" ]] || fail "This runner requires Arch Linux."
[[ -n "${WAYLAND_DISPLAY:-}" && -n "${XDG_RUNTIME_DIR:-}" && -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] ||     fail "Start an Ouroboros Hyprland session first; runner registration must happen inside the desktop session."
[[ ! -L "$HOME/.local" && ! -L "$HOME/.local/share" && ! -L "$HOME/.config" ]] ||     fail "Refusing symlinked ~/.local or ~/.config paths."

for executable in curl tar sha256sum python systemctl; do
    command -v "$executable" >/dev/null 2>&1 || fail "Required command is missing: $executable"
done

if ! command -v gh >/dev/null 2>&1; then
    command -v sudo >/dev/null 2>&1 || fail "Install github-cli from the official Arch repositories first."
    sudo pacman -S --needed github-cli
fi
command -v gh >/dev/null 2>&1 || fail "GitHub CLI installation did not provide gh."

mkdir -p -- "$RUNNER_PARENT" "$SERVICE_DIR"
for protected in "$RUNNER_PARENT" "$SERVICE_DIR"; do
    [[ ! -L "$protected" && -d "$protected" ]] || fail "Refusing an unsafe runner or systemd directory: $protected"
done
[[ ! -L "$SERVICE_FILE" ]] || fail "Refusing a symlinked runner service file: $SERVICE_FILE"
if [[ -e "$SERVICE_FILE" ]] && ! grep -q '^# Managed by Ouroboros runner setup

install_service() {
    local quoted_dir quoted_run
    quoted_dir="${RUNNER_DIR//\\/\\\\}"
    quoted_dir="${quoted_dir//\"/\\\"}"
    quoted_run="${RUNNER_DIR//\\/\\\\}/run.sh"
    quoted_run="${quoted_run//\"/\\\"}"
    cat > "$SERVICE_FILE" <<EOF
# Managed by Ouroboros runner setup
[Unit]
Description=Ouroboros trusted physical GitHub Actions runner
After=graphical-session.target
PartOf=graphical-session.target

[Service]
Type=simple
WorkingDirectory="$quoted_dir"
ExecStart="$quoted_run"
Restart=always
RestartSec=5
KillSignal=SIGINT
TimeoutStopSec=30
UMask=0077

[Install]
WantedBy=graphical-session.target
EOF
    chmod 0600 "$SERVICE_FILE"
    systemctl --user daemon-reload
    systemctl --user enable --now ouroboros-github-runner.service
}

if [[ -f "$RUNNER_DIR/.runner" && -f "$RUNNER_DIR/run.sh" ]]; then
    echo "An Ouroboros runner is already registered in $RUNNER_DIR."
    install_service
    echo "PASS: the existing runner service is enabled for graphical-session.target."
    exit 0
fi
[[ ! -e "$RUNNER_DIR" && ! -L "$RUNNER_DIR" ]] ||     fail "An unconfigured path already exists at $RUNNER_DIR; it was left untouched."

if ! gh auth status --hostname github.com >/dev/null 2>&1; then
    echo "GitHub CLI needs to authenticate as the repository owner."
    gh auth login --hostname github.com --git-protocol https --web --scopes "repo"
fi
gh auth status --hostname github.com >/dev/null 2>&1 || fail "GitHub CLI authentication did not complete."
LOGIN="$(gh api user --jq .login)"
[[ "$LOGIN" == "sunxsaturn" ]] || fail "GitHub CLI is authenticated as '$LOGIN', not 'sunxsaturn'."

# Fetch the current official Actions runner release metadata and its published
# SHA-256 value. No runner version or checksum is hardcoded.
STAGING="$(mktemp -d "$RUNNER_PARENT/.runner-setup.XXXXXXXX")"
META="$STAGING/release.json"
gh api repos/actions/runner/releases/latest > "$META"
read -r VERSION ASSET SHA256 < <(
    python - "$META" <<'PY'
import json
import re
import sys

with open(sys.argv[1], "r", encoding="utf-8") as handle:
    release = json.load(handle)
tag = release.get("tag_name", "")
if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
    raise SystemExit("GitHub did not return a stable Actions runner release.")
version = tag[1:]
asset = f"actions-runner-linux-x64-{version}.tar.gz"
checksum = None
for line in (release.get("body") or "").splitlines():
    match = re.fullmatch(r"\s*\*\s+" + re.escape(asset) + r"\s+([0-9a-fA-F]{64})\s*", line)
    if match:
        checksum = match.group(1).lower()
        break
if checksum is None:
    raise SystemExit("The official release does not publish a SHA-256 checksum for the Linux x64 archive.")
print(version, asset, checksum)
PY
) || fail "Could not verify the official Actions runner release metadata."
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "Invalid runner version returned by GitHub."
ARCHIVE="$STAGING/$ASSET"
URL="https://github.com/actions/runner/releases/download/v$VERSION/$ASSET"
echo "Downloading official GitHub Actions runner v$VERSION..."
curl --fail --location --silent --show-error --retry 3 --retry-all-errors "$URL" --output "$ARCHIVE"
printf '%s  %s\n' "$SHA256" "$ARCHIVE" | sha256sum --check --status ||     fail "GitHub Actions runner archive failed its published SHA-256 check."
tar -xzf "$ARCHIVE" -C "$STAGING"
[[ -x "$STAGING/config.sh" && -x "$STAGING/run.sh" ]] || fail "The official runner archive is incomplete."

# The registration token is short-lived, captured only in this process and
# never written to a file or printed. The runner's own credential files remain
# private in the 0700 user-owned directory.
REGISTRATION_TOKEN="$(gh api --method POST "repos/$REPOSITORY/actions/runners/registration-token" --jq .token)" ||     fail "GitHub refused to issue a runner registration token. Ensure this account has repository Administration access."
[[ -n "$REGISTRATION_TOKEN" ]] || fail "GitHub returned an empty runner registration token."
RUNNER_NAME="$(hostname | tr -cd 'A-Za-z0-9_.-' | cut -c1-32)-arch-desktop-$(date -u +%Y%m%d%H%M%S)"
"$STAGING/config.sh"     --url "https://github.com/$REPOSITORY"     --token "$REGISTRATION_TOKEN"     --name "$RUNNER_NAME"     --labels "$RUNNER_LABELS"     --work "_work"     --unattended
REGISTRATION_TOKEN=""

# Remove the release metadata and downloaded archive after their checksum has
# been verified; neither is needed by the installed runner.
rm -f -- "$ARCHIVE" "$META"
# Configure before publishing the install directory. This avoids leaving an
# active systemd unit pointing at a partially extracted runner.
mv -- "$STAGING" "$RUNNER_DIR"
STAGING=""
chmod 0700 "$RUNNER_DIR"
: > "$RUNNER_DIR/.ouroboros-managed"
chmod 0600 "$RUNNER_DIR/.ouroboros-managed"

install_service
echo
echo "PASS: runner registered as $RUNNER_NAME with labels: self-hosted, linux, x64, $RUNNER_LABELS"
echo "PASS: runner service is running as the normal desktop user, not root."
echo "The runner is enabled only for the graphical Hyprland session."
echo "It accepts trusted main-branch pushes and manual runs; pull requests are never sent to this machine."
echo "Runner logs: journalctl --user -u ouroboros-github-runner.service -f"
 "$SERVICE_FILE"; then
    fail "A different user service already exists at $SERVICE_FILE; it was left untouched."
fi
chmod 0700 "$RUNNER_PARENT"

install_service() {
    local quoted_dir quoted_run
    quoted_dir="${RUNNER_DIR//\\/\\\\}"
    quoted_dir="${quoted_dir//\"/\\\"}"
    quoted_run="${RUNNER_DIR//\\/\\\\}/run.sh"
    quoted_run="${quoted_run//\"/\\\"}"
    cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=Ouroboros trusted physical GitHub Actions runner
After=graphical-session.target
PartOf=graphical-session.target

[Service]
Type=simple
WorkingDirectory="$quoted_dir"
ExecStart="$quoted_run"
Restart=always
RestartSec=5
KillSignal=SIGINT
TimeoutStopSec=30
UMask=0077

[Install]
WantedBy=graphical-session.target
EOF
    chmod 0600 "$SERVICE_FILE"
    systemctl --user daemon-reload
    systemctl --user enable --now ouroboros-github-runner.service
}

if [[ -f "$RUNNER_DIR/.runner" && -f "$RUNNER_DIR/run.sh" ]]; then
    echo "An Ouroboros runner is already registered in $RUNNER_DIR."
    install_service
    echo "PASS: the existing runner service is enabled for graphical-session.target."
    exit 0
fi
[[ ! -e "$RUNNER_DIR" && ! -L "$RUNNER_DIR" ]] ||     fail "An unconfigured path already exists at $RUNNER_DIR; it was left untouched."

if ! gh auth status --hostname github.com >/dev/null 2>&1; then
    echo "GitHub CLI needs to authenticate as the repository owner."
    gh auth login --hostname github.com --git-protocol https --web --scopes "repo"
fi
gh auth status --hostname github.com >/dev/null 2>&1 || fail "GitHub CLI authentication did not complete."
LOGIN="$(gh api user --jq .login)"
[[ "$LOGIN" == "sunxsaturn" ]] || fail "GitHub CLI is authenticated as '$LOGIN', not 'sunxsaturn'."

# Fetch the current official Actions runner release metadata and its published
# SHA-256 value. No runner version or checksum is hardcoded.
STAGING="$(mktemp -d "$RUNNER_PARENT/.runner-setup.XXXXXXXX")"
META="$STAGING/release.json"
gh api repos/actions/runner/releases/latest > "$META"
read -r VERSION ASSET SHA256 < <(
    python - "$META" <<'PY'
import json
import re
import sys

with open(sys.argv[1], "r", encoding="utf-8") as handle:
    release = json.load(handle)
tag = release.get("tag_name", "")
if release.get("draft") or release.get("prerelease") or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
    raise SystemExit("GitHub did not return a stable Actions runner release.")
version = tag[1:]
asset = f"actions-runner-linux-x64-{version}.tar.gz"
checksum = None
for line in (release.get("body") or "").splitlines():
    match = re.fullmatch(r"\s*\*\s+" + re.escape(asset) + r"\s+([0-9a-fA-F]{64})\s*", line)
    if match:
        checksum = match.group(1).lower()
        break
if checksum is None:
    raise SystemExit("The official release does not publish a SHA-256 checksum for the Linux x64 archive.")
print(version, asset, checksum)
PY
) || fail "Could not verify the official Actions runner release metadata."
[[ "$VERSION" =~ ^[0-9]+.[0-9]+.[0-9]+$ ]] || fail "Invalid runner version returned by GitHub."
ARCHIVE="$STAGING/$ASSET"
URL="https://github.com/actions/runner/releases/download/v$VERSION/$ASSET"
echo "Downloading official GitHub Actions runner v$VERSION..."
curl --fail --location --silent --show-error --retry 3 --retry-all-errors "$URL" --output "$ARCHIVE"
printf '%s  %s\n' "$SHA256" "$ARCHIVE" | sha256sum --check --status ||     fail "GitHub Actions runner archive failed its published SHA-256 check."
tar -xzf "$ARCHIVE" -C "$STAGING"
[[ -x "$STAGING/config.sh" && -x "$STAGING/run.sh" ]] || fail "The official runner archive is incomplete."

# The registration token is short-lived, captured only in this process and
# never written to a file or printed. The runner's own credential files remain
# private in the 0700 user-owned directory.
REGISTRATION_TOKEN="$(gh api --method POST "repos/$REPOSITORY/actions/runners/registration-token" --jq .token)" ||     fail "GitHub refused to issue a runner registration token. Ensure this account has repository Administration access."
[[ -n "$REGISTRATION_TOKEN" ]] || fail "GitHub returned an empty runner registration token."
RUNNER_NAME="$(hostname | tr -cd 'A-Za-z0-9_.-' | cut -c1-32)-arch-desktop-$(date -u +%Y%m%d%H%M%S)"
"$STAGING/config.sh"     --url "https://github.com/$REPOSITORY"     --token "$REGISTRATION_TOKEN"     --name "$RUNNER_NAME"     --labels "$RUNNER_LABELS"     --work "_work"     --unattended
REGISTRATION_TOKEN=""

# Configure before publishing the install directory. This avoids leaving an
# active systemd unit pointing at a partially extracted runner.
mv -- "$STAGING" "$RUNNER_DIR"
STAGING=""
chmod 0700 "$RUNNER_DIR"
: > "$RUNNER_DIR/.ouroboros-managed"
chmod 0600 "$RUNNER_DIR/.ouroboros-managed"

install_service
echo
echo "PASS: runner registered as $RUNNER_NAME with labels: self-hosted, linux, x64, $RUNNER_LABELS"
echo "PASS: runner service is running as the normal desktop user, not root."
echo "The runner is enabled only for the graphical Hyprland session."
echo "It accepts trusted main-branch pushes and manual runs; pull requests are never sent to this machine."
echo "Runner logs: journalctl --user -u ouroboros-github-runner.service -f"
