#!/usr/bin/env bash
# Re-enrol the restricted Arch desktop runner for sunxsaturn/arch-hyprland-desktop.
# Run from the normal interactive user as: sudo bash reconfigure-physical-runner.sh
set -Eeuo pipefail
umask 077

readonly REPO_OWNER="sunxsaturn"
readonly REPO_NAME="arch-hyprland-desktop"
readonly REPO_URL="https://github.com/${REPO_OWNER}/${REPO_NAME}"
readonly RUNNER_USER="arch-hyprland-ci"
readonly RUNNER_HOME="/var/lib/${RUNNER_USER}"
readonly RUNNER_DIR="/opt/arch-hyprland-desktop-runner"
readonly SYSTEMD_DIR="/etc/systemd/system"

fail() { printf 'Runner setup refused: %s\n' "$*" >&2; exit 1; }
info() { printf '\n[runner setup] %s\n' "$*"; }

[[ ${EUID} -eq 0 ]] || fail "run this script with sudo from your normal desktop account."
[[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != root ]] || fail "SUDO_USER is missing; do not launch from a root shell."
command -v runuser >/dev/null 2>&1 || fail "runuser is required (util-linux)."
command -v systemctl >/dev/null 2>&1 || fail "systemd is required."
command -v curl >/dev/null 2>&1 || fail "curl is required."
command -v tar >/dev/null 2>&1 || fail "tar is required."
command -v sha256sum >/dev/null 2>&1 || fail "sha256sum is required."
command -v useradd >/dev/null 2>&1 || fail "useradd is required."

OWNER_USER="$SUDO_USER"
OWNER_RECORD="$(getent passwd "$OWNER_USER" || true)"
[[ -n "$OWNER_RECORD" ]] || fail "could not resolve the invoking desktop account."
IFS=: read -r _ _ _ _ _ OWNER_HOME _ <<< "$OWNER_RECORD"
[[ -d "$OWNER_HOME" && ! -L "$OWNER_HOME" ]] || fail "the invoking user's home is unavailable or unsafe."

if ! command -v gh >/dev/null 2>&1; then
  info "Installing GitHub CLI from the official Arch repositories."
  pacman -S --needed github-cli || fail "could not install github-cli."
fi

if ! runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh auth status --hostname github.com >/dev/null 2>&1; then
  info "GitHub CLI needs an authenticated session for ${REPO_OWNER}."
  runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh auth login --hostname github.com --git-protocol https --web \
    || fail "GitHub CLI sign-in did not complete. Re-run this script after signing in."
fi

AUTH_LOGIN="$(runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh api /user --jq .login)"
[[ "$AUTH_LOGIN" == "$REPO_OWNER" ]] || fail "GitHub CLI is authenticated as '$AUTH_LOGIN', not '$REPO_OWNER'."

info "Requesting a short-lived repository runner registration token. It will not be written to disk."
REG_TOKEN="$(runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh api \
  --method POST "/repos/${REPO_OWNER}/${REPO_NAME}/actions/runners/registration-token" --jq .token)" \
  || fail "GitHub refused the registration token. Confirm this account has repository Administration: write permission."
[[ -n "$REG_TOKEN" ]] || fail "GitHub returned an empty registration token."

TMP_DIR="$(mktemp -d /var/tmp/arch-runner-setup.XXXXXX)"
cleanup() {
  unset REG_TOKEN
  [[ -n "${TMP_DIR:-}" && -d "$TMP_DIR" ]] && rm -rf -- "$TMP_DIR"
}
trap cleanup EXIT

info "Resolving the latest official GitHub Actions runner release and its published SHA-256 digest."
mapfile -t RELEASE_INFO < <(python3 - <<'PY'
import json
import urllib.request

url = "https://api.github.com/repos/actions/runner/releases/latest"
request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "arch-hyprland-desktop-runner-setup"})
with urllib.request.urlopen(request, timeout=20) as response:
    release = json.load(response)
version = str(release.get("tag_name", "")).removeprefix("v")
name = f"actions-runner-linux-x64-{version}.tar.gz"
asset = next((item for item in release.get("assets", []) if item.get("name") == name), None)
if not version or asset is None:
    raise SystemExit("Latest release does not contain the expected x86_64 Linux runner archive.")
digest = asset.get("digest", "")
if not isinstance(digest, str) or not digest.startswith("sha256:") or len(digest) != 71:
    raise SystemExit("Latest runner release does not publish a usable SHA-256 digest; refusing an unverified download.")
print(version)
print(asset["browser_download_url"])
print(digest.removeprefix("sha256:"))
PY
) || fail "could not verify GitHub's official runner release metadata."
[[ ${#RELEASE_INFO[@]} -eq 3 ]] || fail "runner release metadata was incomplete."
RUNNER_VERSION="${RELEASE_INFO[0]}"
RUNNER_URL="${RELEASE_INFO[1]}"
RUNNER_SHA256="${RELEASE_INFO[2]}"
ARCHIVE="$TMP_DIR/actions-runner.tar.gz"
curl --fail --location --retry 3 --silent --show-error --output "$ARCHIVE" "$RUNNER_URL" \
  || fail "could not download the official runner archive."
printf '%s  %s\n' "$RUNNER_SHA256" "$ARCHIVE" | sha256sum --check --status \
  || fail "runner archive SHA-256 did not match GitHub's published digest."

HOST_LABEL="$(hostname -s | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9-' | cut -c1-30)"
[[ -n "$HOST_LABEL" ]] || HOST_LABEL="workstation"
RUNNER_NAME="arch-desktop-${HOST_LABEL}"

if [[ -e "$RUNNER_DIR" || -L "$RUNNER_DIR" ]]; then
  fail "$RUNNER_DIR already exists. Refusing to overwrite an existing runner installation; inspect it before retrying."
fi
if [[ -e "$RUNNER_HOME" || -L "$RUNNER_HOME" ]]; then
  fail "$RUNNER_HOME already exists but the runner installation directory is absent. Inspect the service account before retrying."
fi

info "Creating the isolated, non-login CI service account."
if getent passwd "$RUNNER_USER" >/dev/null; then
  fail "service account $RUNNER_USER already exists. Refusing to reuse an account without a separate security review."
fi
useradd --system --user-group --create-home --home-dir "$RUNNER_HOME" --shell /usr/bin/nologin "$RUNNER_USER"
chmod 0700 "$RUNNER_HOME"
install -d -o "$RUNNER_USER" -g "$RUNNER_USER" -m 0750 "$RUNNER_DIR"
tar -xzf "$ARCHIVE" -C "$RUNNER_DIR"
chown -R "$RUNNER_USER:$RUNNER_USER" "$RUNNER_DIR"

info "Registering '${RUNNER_NAME}' with the required arch-desktop label."
runuser -u "$RUNNER_USER" -- env HOME="$RUNNER_HOME" \
  "$RUNNER_DIR/config.sh" --unattended --url "$REPO_URL" --token "$REG_TOKEN" \
  --name "$RUNNER_NAME" --labels arch-desktop --work _work \
  || fail "runner registration failed. The short-lived registration token has been discarded."
unset REG_TOKEN

BEFORE_UNITS="$(find "$SYSTEMD_DIR" -maxdepth 1 \( -type f -o -type l \) -name 'actions.runner.*.service' -printf '%f\n' | sort)"
"$RUNNER_DIR/svc.sh" install "$RUNNER_USER" \
  || fail "the GitHub runner systemd service could not be installed."
AFTER_UNITS="$(find "$SYSTEMD_DIR" -maxdepth 1 \( -type f -o -type l \) -name 'actions.runner.*.service' -printf '%f\n' | sort)"
mapfile -t NEW_UNITS < <(comm -13 <(printf '%s\n' "$BEFORE_UNITS") <(printf '%s\n' "$AFTER_UNITS"))
[[ ${#NEW_UNITS[@]} -eq 1 ]] || fail "could not identify exactly one newly installed runner service."
UNIT_NAME="${NEW_UNITS[0]}"
UNIT_DROPIN="$SYSTEMD_DIR/${UNIT_NAME}.d"
install -d -m 0755 "$UNIT_DROPIN"
cat > "$UNIT_DROPIN/10-arch-hyprland-security.conf" <<DROPIN
[Service]
User=${RUNNER_USER}
Group=${RUNNER_USER}
Environment=HOME=${RUNNER_HOME}
NoNewPrivileges=true
PrivateDevices=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectKernelLogs=true
ProtectControlGroups=true
ProtectClock=true
ProtectHostname=true
LockPersonality=true
RestrictRealtime=true
RestrictSUIDSGID=true
CapabilityBoundingSet=
AmbientCapabilities=
UMask=0077
ReadWritePaths=${RUNNER_DIR} ${RUNNER_HOME}
InaccessiblePaths=-/mnt/storage
DROPIN
chmod 0644 "$UNIT_DROPIN/10-arch-hyprland-security.conf"

info "Starting the runner with the restricted systemd sandbox."
systemctl daemon-reload
systemctl enable --now "$UNIT_NAME"
systemctl is-active --quiet "$UNIT_NAME" || {
  journalctl -u "$UNIT_NAME" -n 40 --no-pager >&2 || true
  fail "the runner service did not become active."
}

actual_user="$(systemctl show "$UNIT_NAME" --property=User --value)"
actual_group="$(systemctl show "$UNIT_NAME" --property=Group --value)"
actual_private_devices="$(systemctl show "$UNIT_NAME" --property=PrivateDevices --value)"
actual_private_tmp="$(systemctl show "$UNIT_NAME" --property=PrivateTmp --value)"
actual_protect_home="$(systemctl show "$UNIT_NAME" --property=ProtectHome --value)"
actual_protect_system="$(systemctl show "$UNIT_NAME" --property=ProtectSystem --value)"
actual_no_new_privs="$(systemctl show "$UNIT_NAME" --property=NoNewPrivileges --value)"
[[ "$actual_user" == "$RUNNER_USER" && "$actual_group" == "$RUNNER_USER" ]] || fail "runner service identity did not match the restricted account."
[[ "$actual_private_devices" == yes && "$actual_private_tmp" == yes ]] || fail "private device/tmp protections are not active."
[[ "$actual_protect_home" == yes && "$actual_protect_system" == strict ]] || fail "filesystem protections are not active."
[[ "$actual_no_new_privs" == yes ]] || fail "NoNewPrivileges is not active."

info "Checking that the registered runner becomes visible to GitHub."
RUNNER_STATUS=""
for _ in $(seq 1 15); do
  RUNNER_STATUS="$(runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh api \
    "/repos/${REPO_OWNER}/${REPO_NAME}/actions/runners?per_page=100" \
    --jq ".runners[] | select(.name == \"${RUNNER_NAME}\") | .status" 2>/dev/null || true)"
  [[ "$RUNNER_STATUS" == online ]] && break
  sleep 2
done

printf '\nRunner service: %s\n' "$UNIT_NAME"
printf 'Runner name:    %s\n' "$RUNNER_NAME"
printf 'Runner version: %s\n' "$RUNNER_VERSION"
printf 'Runner labels:  self-hosted, linux, x64, arch-desktop\n'
printf 'Service account: %s (non-login, no supplementary groups)\n' "$RUNNER_USER"
printf 'GitHub status:  %s\n' "${RUNNER_STATUS:-not yet reported online}"
printf '\nSystemd security properties verified: private devices/tmp, protected home/system, no-new-privileges.\n'
printf 'Protected path is hidden from the runner: /mnt/storage\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
printf 'Runner is enabled and active. No personal home, sudo privileges or block devices are granted.\n'
if [[ "$RUNNER_STATUS" != online ]]; then
  printf '\nThe local service is active, but GitHub has not yet reported it online. Inspect:\n  sudo journalctl -u %s -n 80 --no-pager\n' "$UNIT_NAME" >&2
fi
