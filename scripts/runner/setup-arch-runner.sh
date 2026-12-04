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
CURRENT_STAGE="startup"

fail() {
    trap - ERR
    printf 'Runner setup stopped during: %s\nReason: %s\n' "$CURRENT_STAGE" "$*" >&2
    exit 1
}
on_error() {
    local status=$?
    trap - ERR
    # An ERR trap can fire in a command-substitution subshell and again in
    # the parent assignment. Let only the top-level script print the failure.
    if (( BASH_SUBSHELL > 0 )); then
        exit "$status"
    fi
    printf '\nRunner setup failed during: %s (exit %s).\n' "$CURRENT_STAGE" "$status" >&2
    printf 'No existing runner directory or user configuration was intentionally removed.\n' >&2
    exit "$status"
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
trap on_error ERR
trap cleanup EXIT

stage() {
    CURRENT_STAGE="$1"
    printf '\n==> %s\n' "$CURRENT_STAGE"
}
run_limited() {
    local seconds="$1"
    local description="$2"
    shift 2
    printf '%s (timeout: %ss)\n' "$description" "$seconds" >&2
    timeout --foreground --signal=TERM --kill-after=10 "${seconds}s" "$@"
}
user_systemctl() {
    run_limited 20 "systemctl --user $*" systemctl --user "$@"
}

stage "Check the live, unprivileged Arch desktop session"
[[ $EUID -ne 0 ]] || fail "Run as your normal desktop user, never with sudo."
[[ -n "${HOME:-}" && -d "$HOME" ]] || fail "HOME is missing or unavailable."
[[ "$HOME" =~ ^/[A-Za-z0-9._/-]+$ ]] || fail "The home path contains characters unsupported by the hardened systemd runner unit."
[[ "$(uname -m)" == "x86_64" ]] || fail "This runner setup currently supports x86_64 only."
[[ -r /etc/os-release ]] || fail "Cannot identify the operating system."
# shellcheck disable=SC1091
. /etc/os-release
[[ "${ID:-}" == "arch" ]] || fail "This runner requires Arch Linux."
[[ -n "${WAYLAND_DISPLAY:-}" && -n "${XDG_RUNTIME_DIR:-}" && -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] || fail "Start an Ouroboros Hyprland session first."
run_limited 15 "Checking graphical-session.target" systemctl --user is-active --quiet graphical-session.target || fail "The graphical-session.target is not active; log into Hyprland and retry."
[[ -r /dev/tty ]] || fail "Run this setup from an interactive terminal."
for protected in "$HOME/.local" "$HOME/.local/share" "$RUNNER_PARENT" "$HOME/.config" "$HOME/.config/systemd" "$SERVICE_DIR"; do
    [[ ! -L "$protected" ]] || fail "Refusing a symlinked runner path: $protected"
done

stage "Check required local tools"
for executable in curl tar sha256sum python systemctl systemd-analyze stat ldd timeout; do
    command -v "$executable" >/dev/null 2>&1 || fail "Required command is missing: $executable"
done

if ! command -v gh >/dev/null 2>&1; then
    command -v sudo >/dev/null 2>&1 || fail "Install github-cli from the official Arch repositories first."
    run_limited 900 "Installing the official Arch github-cli package (sudo may ask for your password)" sudo pacman -S --needed github-cli </dev/tty
fi
command -v gh >/dev/null 2>&1 || fail "GitHub CLI installation did not provide gh."

stage "Prepare private runner directories"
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
    stage "Install and validate the restricted user service"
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
# User services cannot safely change the capability bounding set; the runner
# inherits only the normal desktop user's already-unprivileged capabilities.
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
    run_limited 20 "Verifying the systemd service unit" systemd-analyze --user verify "$SERVICE_FILE"
    user_systemctl daemon-reload
    user_systemctl enable ouroboros-github-runner.service
    # Restart explicitly so a repaired unit replaces a previously failed instance.
    user_systemctl restart ouroboros-github-runner.service
    sleep 2
    run_limited 15 "Verifying the runner service is enabled" systemctl --user is-enabled --quiet ouroboros-github-runner.service
    run_limited 15 "Verifying the runner service is active" systemctl --user is-active --quiet ouroboros-github-runner.service
}

if [[ -e "$RUNNER_DIR" || -L "$RUNNER_DIR" ]]; then
    stage "Check for an existing runner registration"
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

stage "Create isolated temporary GitHub CLI authentication"
# Existing desktop GitHub CLI credentials are never read or modified.
STAGING="$(mktemp -d "$RUNNER_PARENT/.runner-setup.XXXXXXXX")"
GH_CONFIG_DIR="$STAGING/gh-auth"
mkdir -m 0700 -- "$GH_CONFIG_DIR"
gh_cli() {
    run_limited 45 "GitHub API/CLI request: gh $*" env GH_CONFIG_DIR="$GH_CONFIG_DIR" gh "$@"
}
if ! run_limited 15 "Checking temporary GitHub CLI authentication" env GH_CONFIG_DIR="$GH_CONFIG_DIR" gh auth status --hostname github.com >/dev/null 2>&1; then
    echo
    echo "GitHub browser authentication is required."
    echo "The next step should display a one-time code and a GitHub verification URL."
    echo "Open the URL, enter the code, and approve access as sunxsaturn."
    run_limited 240 "Waiting up to four minutes for browser authentication" env GH_CONFIG_DIR="$GH_CONFIG_DIR" gh auth login --hostname github.com --git-protocol https --web --scopes repo </dev/tty
fi
gh_cli auth status --hostname github.com >/dev/null || fail "Temporary GitHub CLI authentication did not complete."
LOGIN="$(gh_cli api user --jq .login)"
[[ "$LOGIN" == "sunxsaturn" ]] || fail "GitHub CLI authenticated as '$LOGIN', not 'sunxsaturn'."

stage "Retrieve and verify official GitHub Actions runner release metadata"
META="$STAGING/release.json"
gh_cli api repos/actions/runner/releases/latest > "$META"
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
matching_assets = [
    item for item in release.get("assets", [])
    if item.get("name") == asset
]
if len(matching_assets) != 1:
    raise SystemExit("The official release does not contain exactly one Linux x64 runner archive.")
asset_record = matching_assets[0]
expected_url = f"https://github.com/actions/runner/releases/download/{tag}/{asset}"
if asset_record.get("browser_download_url") != expected_url:
    raise SystemExit("The Linux x64 runner asset URL does not match the official release.")
checksum = None
# GitHub publishes the SHA-256 digest on the release asset API object.
digest = asset_record.get("digest") or ""
match = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", digest)
if match:
    checksum = match.group(1).lower()
# Keep compatibility with older release records that include a checksum line
# in the release notes but do not expose the asset digest field.
if checksum is None:
    for line in (release.get("body") or "").splitlines():
        match = re.fullmatch(r"\s*\*\s+" + re.escape(asset) + r"\s+([0-9a-fA-F]{64})\s*", line)
        if match:
            checksum = match.group(1).lower()
            break
if checksum is None:
    raise SystemExit("GitHub did not provide a valid SHA-256 digest for the official Linux x64 runner asset.")
print(version, asset, checksum)
PY
)" || fail "Could not verify the official Actions runner release metadata."
read -r VERSION ASSET SHA256 <<< "$RELEASE_INFO"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || fail "Invalid runner version returned by GitHub."

stage "Download the official runner archive with visible progress"
ARCHIVE="$STAGING/$ASSET"
URL="https://github.com/actions/runner/releases/download/v$VERSION/$ASSET"
run_limited 300 "Downloading official runner v$VERSION (progress bar enabled)" \
    curl --fail --location --show-error --progress-bar --connect-timeout 15 --max-time 180 \
    --retry 2 --retry-all-errors --retry-max-time 240 "$URL" --output "$ARCHIVE"
printf '%s  %s\n' "$SHA256" "$ARCHIVE" | sha256sum --check --status || fail "Runner archive failed its published SHA-256 check."

stage "Extract and verify the downloaded runner"
run_limited 120 "Extracting the verified runner archive" tar -xzf "$ARCHIVE" -C "$STAGING"
[[ -x "$STAGING/config.sh" && -x "$STAGING/run.sh" && -x "$STAGING/bin/Runner.Listener" ]] || fail "The official runner archive is incomplete."
MISSING_LIBRARIES="$(ldd "$STAGING/bin/Runner.Listener" 2>/dev/null | awk '/not found/ {print $1}' | sort -u)"
[[ -z "$MISSING_LIBRARIES" ]] || fail "Runner runtime libraries are missing: $MISSING_LIBRARIES. Install the listed official Arch library packages, then retry."

stage "Request a short-lived repository runner registration token"
# The token is captured in memory only; never print it or write it to disk.
REGISTRATION_TOKEN="$(gh_cli api --method POST "repos/$REPOSITORY/actions/runners/registration-token" --jq .token)"
[[ -n "$REGISTRATION_TOKEN" ]] || fail "GitHub returned an empty registration token."

stage "Remove temporary GitHub CLI credentials"
rm -rf -- "$GH_CONFIG_DIR"
GH_CONFIG_DIR=""

runner_host_name() {
    local candidate="${1:-${HOSTNAME:-}}"
    if [[ -z "$candidate" && -r /etc/hostname ]]; then
        IFS= read -r candidate < /etc/hostname || true
    fi
    candidate="${candidate:-arch-desktop}"
    candidate="${candidate//[^A-Za-z0-9_.-]/-}"
    candidate="${candidate:0:32}"
    printf '%s' "${candidate:-arch-desktop}"
}

stage "Register this desktop with GitHub"
# Use Bash/environment and the standard hostname file; do not depend on the
# optional inetutils hostname executable being installed on minimal Arch.
HOST="$(runner_host_name)"
RUNNER_NAME="$HOST-arch-desktop-$(date -u +%Y%m%d%H%M%S)"
run_limited 180 "Registering runner '$RUNNER_NAME' (no token will be displayed)" \
    "$STAGING/config.sh" --url "https://github.com/$REPOSITORY" --token "$REGISTRATION_TOKEN" \
    --name "$RUNNER_NAME" --labels "$RUNNER_LABELS" --work "_work" --unattended
REGISTRATION_TOKEN=""
for private_file in .runner .credentials .credentials_rsaparams; do
    [[ -f "$STAGING/$private_file" && ! -L "$STAGING/$private_file" && -O "$STAGING/$private_file" ]] || \
        fail "Runner registration did not create a safe owner-owned file: $private_file"
    chmod 0600 "$STAGING/$private_file"
done

stage "Install the registered runner in its permanent private directory"
rm -f -- "$ARCHIVE" "$META"
mv -- "$STAGING" "$RUNNER_DIR"
STAGING=""
chmod 0700 "$RUNNER_DIR"
: > "$RUNNER_DIR/.ouroboros-managed"
chmod 0600 "$RUNNER_DIR/.ouroboros-managed"

write_and_enable_service
stage "Complete"
echo
echo "PASS: runner registered as $RUNNER_NAME with labels: self-hosted, linux, x64, $RUNNER_LABELS"
echo "PASS: runner service runs as the normal desktop user, never as root."
echo "PASS: runner service is enabled only for the Hyprland graphical session."
echo "Only trusted main-branch pushes and manual runs are sent to this machine."
echo "Runner logs: journalctl --user -u ouroboros-github-runner.service -f"
