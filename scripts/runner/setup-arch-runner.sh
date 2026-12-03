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
SERVICE_TMP=""
REGISTRATION_TOKEN=""

fail() {
    printf 'Runner setup stopped: %s\n' "$*" >&2
    exit 1
}
cleanup() {
    REGISTRATION_TOKEN=""
    if [[ -n "$SERVICE_TMP" && -e "$SERVICE_TMP" ]]; then
        rm -f -- "$SERVICE_TMP"
    fi
    if [[ -n "$STAGING" && -d "$STAGING" ]]; then
        rm -rf -- "$STAGING"
    fi
}
trap cleanup EXIT

[[ $EUID -ne 0 ]] || fail "Run as your normal desktop user, never with sudo."
[[ -n "${HOME:-}" && -d "$HOME" ]] || fail "HOME is missing or unavailable."
[[ "$HOME" =~ ^/[A-Za-z0-9._/-]+$ ]] || fail "The home path contains characters unsupported by the hardened systemd runner unit."
[[ "$(uname -m)" == "x86_64" ]] || fail "This runner setup currently supports x86_64 only."
[[ -r /etc/os-release ]] || fail "Cannot identify the operating system."
# shellcheck disable=SC1091
. /etc/os-release
[[ "${ID:-}" == "arch" ]] || fail "This runner requires Arch Linux."
[[ -n "${WAYLAND_DISPLAY:-}" && -n "${XDG_RUNTIME_DIR:-}" && -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] || fail "Start an Ouroboros Hyprland session first."
systemctl --user is-active --quiet graphical-session.target || fail "The graphical-session.target is not active; log into Hyprland and retry."
[[ -r /dev/tty ]] || fail "Run this setup from an interactive terminal."
exec </dev/tty

for protected in "$HOME/.local" "$HOME/.local/share" "$RUNNER_PARENT" "$HOME/.config" "$HOME/.config/systemd" "$SERVICE_DIR"; do
    [[ ! -L "$protected" ]] || fail "Refusing a symlinked runner path: $protected"
done

for executable in curl tar sha256sum python systemctl stat ldd; do
    command -v "$executable" >/dev/null 2>&1 || fail "Required command is missing: $executable"
done

if ! command -v gh >/dev/null 2>&1; then
    command -v sudo >/dev/null 2>&1 || fail "Install github-cli from the official Arch repositories first."
    sudo pacman -S --needed github-cli
fi
command -v gh >/dev/null 2>&1 || fail "GitHub CLI installation did not provide gh."

mkdir -p -- "$RUNNER_PARENT" "$SERVICE_DIR"
for protected in "$RUNNER_PARENT" "$SERVICE_DIR"; do
    [[ ! -L "$protected" && -d "$protected" && -O "$protected" ]] || fail "Unsafe or unowned directory: $protected"
done
[[ ! -L "$SERVICE_FILE" ]] || fail "Refusing a symlinked runner service file."
if [[ -e "$SERVICE_FILE" ]] && ! grep -q '^# Managed by Ouroboros runner setup$' "$SERVICE_FILE"; then
    fail "A different user service already exists at $SERVICE_FILE; it was left untouched."
fi
chmod 0700 "$RUNNER_PARENT"

write_and_enable_service() {
    SERVICE_TMP="$(mktemp "$SERVICE_DIR/.ouroboros-github-runner.XXXXXXXX")"
    cat > "$SERVICE_TMP" <<EOF
# Managed by Ouroboros runner setup
[Unit]
Description=Ouroboros trusted physical GitHub Actions runner
After=graphical-session.target
PartOf=graphical-session.target

[Service]
Type=simple
WorkingDirectory=$RUNNER_DIR
ExecStart=$RUNNER_DIR/run.sh
Restart=always
RestartSec=5
KillSignal=SIGINT
TimeoutStopSec=30
UMask=0077
NoNewPrivileges=yes
CapabilityBoundingSet=
RestrictSUIDSGID=yes
LockPersonality=yes
RestrictRealtime=yes
RestrictNamespaces=yes
SystemCallArchitectures=native

[Install]
WantedBy=graphical-session.target
EOF
    chmod 0600 "$SERVICE_TMP"
    mv -f -- "$SERVICE_TMP" "$SERVICE_FILE"
    SERVICE_TMP=""
    systemd-analyze --user verify "$SERVICE_FILE"
    systemctl --user daemon-reload
    systemctl --user enable --now ouroboros-github-runner.service
    sleep 2
    systemctl --user is-enabled --quiet ouroboros-github-runner.service
    systemctl --user is-active --quiet ouroboros-github-runner.service
}

if [[ -e "$RUNNER_DIR" || -L "$RUNNER_DIR" ]]; then
    [[ ! -L "$RUNNER_DIR" && -d "$RUNNER_DIR" && -O "$RUNNER_DIR" ]] || fail "The existing runner directory is unsafe."
    for private_file in .runner .credentials .credentials_rsaparams; do
        if [[ -e "$RUNNER_DIR/$private_file" || -L "$RUNNER_DIR/$private_file" ]]; then
            [[ ! -L "$RUNNER_DIR/$private_file" && -f "$RUNNER_DIR/$private_file" && -O "$RUNNER_DIR/$private_file" ]] || \
                fail "The existing runner credential is unsafe: $private_file"
            if [[ "$private_file" != ".runner" ]]; then
                [[ "$(stat -c '%a' "$RUNNER_DIR/$private_file")" == "600" ]] || \
                    fail "The existing runner credential is not private (expected mode 600): $private_file"
            fi
        fi
    done
    if [[ -f "$RUNNER_DIR/.runner" && -f "$RUNNER_DIR/.credentials" && -f "$RUNNER_DIR/.credentials_rsaparams" && -x "$RUNNER_DIR/run.sh" ]]; then
        echo "An Ouroboros runner is already registered. Reusing it."
        write_and_enable_service
        echo "PASS: existing runner service is enabled for graphical-session.target."
        exit 0
    fi
    fail "An incomplete path already exists at $RUNNER_DIR; it was left untouched."
fi

# Use a private, temporary GitHub CLI profile. Existing user credentials are
# never reused, and this short-lived OAuth profile is deleted before the runner
# starts listening for jobs.
STAGING="$(mktemp -d "$RUNNER_PARENT/.runner-setup.XXXXXXXX")"
GH_CONFIG_DIR="$STAGING/gh-auth"
mkdir -m 0700 -- "$GH_CONFIG_DIR"
gh_cli() {
    GH_CONFIG_DIR="$GH_CONFIG_DIR" gh "$@"
}
if ! gh_cli auth status --hostname github.com >/dev/null 2>&1; then
    echo "GitHub CLI needs temporary browser authentication as the repository owner."
    gh_cli auth login --hostname github.com --git-protocol https --web --scopes repo
fi
gh_cli auth status --hostname github.com >/dev/null 2>&1 || fail "Temporary GitHub CLI authentication did not complete."
LOGIN="$(gh_cli api user --jq .login)"
[[ "$LOGIN" == "sunxsaturn" ]] || fail "GitHub CLI authenticated as '$LOGIN', not 'sunxsaturn'."

# Use the current stable official release and require its published SHA-256.
META="$STAGING/release.json"
if ! gh_cli api repos/actions/runner/releases/latest > "$META"; then
    fail "Could not retrieve official GitHub Actions runner release metadata."
fi
RELEASE_INFO="$(python - "$META" <<'PY'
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
)" || fail "Could not verify the official Actions runner release metadata."
read -r VERSION ASSET SHA256 <<< "$RELEASE_INFO"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "Invalid runner version returned by GitHub."

ARCHIVE="$STAGING/$ASSET"
URL="https://github.com/actions/runner/releases/download/v$VERSION/$ASSET"
echo "Downloading official GitHub Actions runner v$VERSION..."
curl --fail --location --silent --show-error --retry 3 --retry-all-errors "$URL" --output "$ARCHIVE"
printf '%s  %s\n' "$SHA256" "$ARCHIVE" | sha256sum --check --status || fail "Runner archive failed its published SHA-256 check."
tar -xzf "$ARCHIVE" -C "$STAGING"
[[ -x "$STAGING/config.sh" && -x "$STAGING/run.sh" && -x "$STAGING/bin/Runner.Listener" ]] || fail "The official runner archive is incomplete."
MISSING_LIBRARIES="$(ldd "$STAGING/bin/Runner.Listener" 2>/dev/null | awk '/not found/ {print $1}' | sort -u)"
[[ -z "$MISSING_LIBRARIES" ]] || fail "Runner runtime libraries are missing: $MISSING_LIBRARIES. Install the listed official Arch library packages, then retry."

# The registration token expires after one hour; hold it only in this process.
if ! REGISTRATION_TOKEN="$(gh_cli api --method POST "repos/$REPOSITORY/actions/runners/registration-token" --jq .token 2>/dev/null)" || [[ -z "$REGISTRATION_TOKEN" ]]; then
    echo "Refreshing temporary GitHub CLI repository scope for runner registration..."
    gh_cli auth refresh --hostname github.com --scopes repo
    REGISTRATION_TOKEN="$(gh_cli api --method POST "repos/$REPOSITORY/actions/runners/registration-token" --jq .token)" || fail "GitHub refused runner registration. The account needs repository Administration access."
fi
[[ -n "$REGISTRATION_TOKEN" ]] || fail "GitHub returned an empty registration token."

# Remove the temporary OAuth credentials before starting or installing the
# runner service. Do not leave a reusable repo-scope token in the desktop home.
rm -rf -- "$GH_CONFIG_DIR"
GH_CONFIG_DIR=""

HOST="$(hostname | tr -cd 'A-Za-z0-9_.-' | cut -c1-32)"
RUNNER_NAME="$HOST-arch-desktop-$(date -u +%Y%m%d%H%M%S)"
"$STAGING/config.sh" --url "https://github.com/$REPOSITORY" --token "$REGISTRATION_TOKEN" --name "$RUNNER_NAME" --labels "$RUNNER_LABELS" --work "_work" --unattended
REGISTRATION_TOKEN=""
for private_file in .runner .credentials .credentials_rsaparams; do
    [[ -f "$STAGING/$private_file" && ! -L "$STAGING/$private_file" && -O "$STAGING/$private_file" ]] || \
        fail "Runner registration did not create a safe owner-owned file: $private_file"
    chmod 0600 "$STAGING/$private_file"
done

# Keep only the installed runner; do not retain a second archive or metadata file.
rm -f -- "$ARCHIVE" "$META"
mv -- "$STAGING" "$RUNNER_DIR"
STAGING=""
chmod 0700 "$RUNNER_DIR"
: > "$RUNNER_DIR/.ouroboros-managed"
chmod 0600 "$RUNNER_DIR/.ouroboros-managed"

write_and_enable_service
echo
echo "PASS: runner registered as $RUNNER_NAME with labels: self-hosted, linux, x64, $RUNNER_LABELS"
echo "PASS: runner service runs as the normal desktop user, never as root."
echo "The runner is enabled only for the Hyprland graphical session."
echo "Only trusted main-branch pushes and manual runs are sent to this machine."
echo "Runner logs: journalctl --user -u ouroboros-github-runner.service -f"
