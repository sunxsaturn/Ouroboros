#!/usr/bin/env bash
# Complete the systemd service for an already-registered, restricted Arch runner.
# Run from the normal desktop account: sudo bash complete-physical-runner-service.sh
set -Eeuo pipefail
umask 077

readonly REPO_OWNER="sunxsaturn"
readonly REPO_NAME="Ouroboros"
readonly REPO_URL="https://github.com/$REPO_OWNER/$REPO_NAME"
readonly LEGACY_REPO_URL="https://github.com/$REPO_OWNER/arch-hyprland-desktop"
readonly RUNNER_USER="arch-hyprland-ci"
readonly RUNNER_HOME="/var/lib/$RUNNER_USER"
readonly RUNNER_DIR="/opt/arch-hyprland-desktop-runner"
readonly SYSTEMD_DIR="/etc/systemd/system"

fail() { printf 'Runner service recovery refused: %s\n' "$*" >&2; exit 1; }
info() { printf '\n[runner service recovery] %s\n' "$*"; }

[[ $EUID -eq 0 ]] || fail "run with sudo from your normal desktop account."
OWNER_USER="$(printenv SUDO_USER 2>/dev/null || true)"
[[ -n "$OWNER_USER" && "$OWNER_USER" != root ]] || fail "SUDO_USER is missing; do not launch from a root shell."
for tool in runuser systemctl getent id stat python3; do
  command -v "$tool" >/dev/null 2>&1 || fail "required command is missing: $tool"
done

OWNER_RECORD="$(getent passwd "$OWNER_USER" || true)"
[[ -n "$OWNER_RECORD" ]] || fail "could not resolve the invoking desktop account."
IFS=: read -r _ _ _ _ _ OWNER_HOME _ <<< "$OWNER_RECORD"
[[ -d "$OWNER_HOME" && ! -L "$OWNER_HOME" ]] || fail "the invoking user's home is unavailable or unsafe."
command -v gh >/dev/null 2>&1 || fail "GitHub CLI is missing; do not re-register the runner. Install github-cli and sign in as $REPO_OWNER first."

RUNNER_RECORD="$(getent passwd "$RUNNER_USER" || true)"
[[ -n "$RUNNER_RECORD" ]] || fail "the dedicated runner account does not exist; this helper only resumes a previously registered setup."
IFS=: read -r _ _ _ _ _ ACTUAL_RUNNER_HOME RUNNER_SHELL <<< "$RUNNER_RECORD"
[[ "$ACTUAL_RUNNER_HOME" == "$RUNNER_HOME" ]] || fail "runner account has an unexpected home directory."
[[ "$RUNNER_SHELL" == /usr/bin/nologin || "$RUNNER_SHELL" == /sbin/nologin ]] || fail "runner account is not configured with a non-login shell."
[[ "$(id -nG "$RUNNER_USER")" == "$RUNNER_USER" ]] || fail "runner account has unexpected supplementary groups."
[[ -d "$RUNNER_HOME" && ! -L "$RUNNER_HOME" ]] || fail "runner service home is missing or unsafe."
[[ -d "$RUNNER_DIR" && ! -L "$RUNNER_DIR" ]] || fail "runner installation directory is missing or unsafe."
[[ "$(stat -c '%U:%G' "$RUNNER_HOME")" == "$RUNNER_USER:$RUNNER_USER" ]] || fail "runner home ownership is unexpected."
[[ "$(stat -c '%U:%G' "$RUNNER_DIR")" == "$RUNNER_USER:$RUNNER_USER" ]] || fail "runner installation ownership is unexpected."

for path in config.sh svc.sh run.sh bin/actions.runner.service.template; do
  [[ -f "$RUNNER_DIR/$path" ]] || fail "registered runner is incomplete; missing $RUNNER_DIR/$path."
done
[[ -x "$RUNNER_DIR/svc.sh" && -x "$RUNNER_DIR/run.sh" ]] || fail "runner service scripts are not executable."
[[ -f "$RUNNER_DIR/.runner" && -f "$RUNNER_DIR/.credentials" ]] || fail "runner registration files are missing; this helper will not register a replacement."

HOSTNAME_VALUE=""
if [[ -r /proc/sys/kernel/hostname ]]; then
  IFS= read -r HOSTNAME_VALUE < /proc/sys/kernel/hostname || true
fi
[[ -n "$HOSTNAME_VALUE" ]] || fail "could not determine the local host name."
HOST_LABEL="$(printf '%s' "$HOSTNAME_VALUE" | tr '[:upper:]' '[:lower:]' | tr -cd 'a-z0-9-' | cut -c1-30)"
[[ -n "$HOST_LABEL" ]] || fail "local host name does not produce a valid runner label."
HEADLESS_RUNNER_NAME="arch-headless-$HOST_LABEL"
LEGACY_RUNNER_NAME="arch-desktop-$HOST_LABEL"

CONFIG_INFO="$(python3 - "$RUNNER_DIR/.runner" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8-sig") as stream:
    data = json.load(stream)
print(str(data.get("gitHubUrl", "")) + "\t" + str(data.get("agentName", "")))
PY
)" || fail "could not read the registered runner metadata."
IFS=$'\t' read -r CONFIG_GITHUB_URL CONFIG_AGENT_NAME <<< "$CONFIG_INFO"
[[ "$CONFIG_GITHUB_URL" == "$REPO_URL" || "$CONFIG_GITHUB_URL" == "$LEGACY_REPO_URL" ]] || fail "registered runner belongs to a different repository."
if [[ "$CONFIG_AGENT_NAME" == "$HEADLESS_RUNNER_NAME" ]]; then
  RUNNER_NAME="$HEADLESS_RUNNER_NAME"
  EXPECTED_LABEL="arch-headless"
elif [[ "$CONFIG_AGENT_NAME" == "$LEGACY_RUNNER_NAME" ]]; then
  RUNNER_NAME="$LEGACY_RUNNER_NAME"
  EXPECTED_LABEL="arch-desktop"
else
  fail "registered runner name does not match this host."
fi

info "Verifying the existing GitHub registration without creating a new token."
AUTH_LOGIN="$(runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh api /user --jq .login)"
[[ "$AUTH_LOGIN" == "$REPO_OWNER" ]] || fail "GitHub CLI is authenticated as '$AUTH_LOGIN', not '$REPO_OWNER'."
REMOTE_RUNNER="$(runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh api \
  "/repos/$REPO_OWNER/$REPO_NAME/actions/runners?per_page=100" \
  --jq "[.runners[] | select(.name == \"$RUNNER_NAME\")] | if length == 1 then .[0] | [.status, ([.labels[].name] | join(\",\"))] | @tsv else \"invalid-count\" end")"
[[ "$REMOTE_RUNNER" != invalid-count && -n "$REMOTE_RUNNER" ]] || fail "GitHub does not show exactly one runner with the expected host name."
IFS=$'\t' read -r REMOTE_STATUS REMOTE_LABELS <<< "$REMOTE_RUNNER"
[[ ",$REMOTE_LABELS," == *",$EXPECTED_LABEL,"* ]] || fail "GitHub runner is missing its expected $EXPECTED_LABEL label."

UNIT_MARKER="$RUNNER_DIR/.service"
if [[ ! -f "$UNIT_MARKER" ]]; then
  info "Installing the service for the already-registered runner from its actual root directory."
  (
    cd "$RUNNER_DIR"
    ./svc.sh install "$RUNNER_USER"
  ) || fail "service installation failed. The existing runner registration and files were preserved; inspect them before retrying."
fi

[[ -f "$UNIT_MARKER" ]] || fail "the runner installer did not create its .service marker."
UNIT_NAME="$(tr -d '\r\n' < "$UNIT_MARKER")"
[[ "$UNIT_NAME" =~ ^actions\.runner\.[A-Za-z0-9_.-]+\.service$ ]] || fail "runner .service marker contains an unexpected unit name."
[[ -f "$SYSTEMD_DIR/$UNIT_NAME" ]] || fail "the service marker exists but the corresponding systemd unit file is missing."

UNIT_DROPIN="$SYSTEMD_DIR/$UNIT_NAME.d"
install -d -m 0755 "$UNIT_DROPIN"
cat > "$UNIT_DROPIN/10-arch-hyprland-security.conf" <<DROPIN
[Service]
User=$RUNNER_USER
Group=$RUNNER_USER
Environment=HOME=$RUNNER_HOME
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
ReadWritePaths=$RUNNER_DIR $RUNNER_HOME
InaccessiblePaths=-/mnt/storage
DROPIN
chmod 0644 "$UNIT_DROPIN/10-arch-hyprland-security.conf"

info "Applying systemd hardening and starting the runner service."
systemctl daemon-reload
systemctl enable --now "$UNIT_NAME"
systemctl is-active --quiet "$UNIT_NAME" || {
  journalctl -u "$UNIT_NAME" -n 50 --no-pager >&2 || true
  fail "runner service did not become active."
}

actual_user="$(systemctl show "$UNIT_NAME" --property=User --value)"
actual_group="$(systemctl show "$UNIT_NAME" --property=Group --value)"
actual_private_devices="$(systemctl show "$UNIT_NAME" --property=PrivateDevices --value)"
actual_private_tmp="$(systemctl show "$UNIT_NAME" --property=PrivateTmp --value)"
actual_protect_home="$(systemctl show "$UNIT_NAME" --property=ProtectHome --value)"
actual_protect_system="$(systemctl show "$UNIT_NAME" --property=ProtectSystem --value)"
actual_no_new_privs="$(systemctl show "$UNIT_NAME" --property=NoNewPrivileges --value)"
actual_inaccessible_paths="$(systemctl show "$UNIT_NAME" --property=InaccessiblePaths --value)"
actual_capabilities="$(systemctl show "$UNIT_NAME" --property=CapabilityBoundingSet --value)"

[[ "$actual_user" == "$RUNNER_USER" && "$actual_group" == "$RUNNER_USER" ]] || fail "service identity does not match the restricted account."
[[ "$actual_private_devices" == yes && "$actual_private_tmp" == yes ]] || fail "private device/tmp protections are not active."
[[ "$actual_protect_home" == yes && "$actual_protect_system" == strict ]] || fail "filesystem protections are not active."
[[ "$actual_no_new_privs" == yes ]] || fail "NoNewPrivileges is not active."
[[ "$actual_inaccessible_paths" == *"/mnt/storage"* ]] || fail "systemd did not hide /mnt/storage from the runner."
[[ -z "$actual_capabilities" ]] || fail "runner service retained a capability bounding set."

info "Checking whether GitHub now sees the service online."
RUNNER_STATUS=""
for _ in $(seq 1 15); do
  RUNNER_STATUS="$(runuser -u "$OWNER_USER" -- env HOME="$OWNER_HOME" gh api \
    "/repos/$REPO_OWNER/$REPO_NAME/actions/runners?per_page=100" \
    --jq ".runners[] | select(.name == \"$RUNNER_NAME\") | .status" 2>/dev/null || true)"
  [[ "$RUNNER_STATUS" == online ]] && break
  sleep 2
done

printf '\nRunner service: %s\n' "$UNIT_NAME"
printf 'Runner name:    %s\n' "$RUNNER_NAME"
printf 'Service account: %s (non-login, no supplementary groups)\n' "$RUNNER_USER"
printf 'Previous GitHub status: %s\n' "$REMOTE_STATUS"
printf 'Current GitHub status:  %s\n' "$RUNNER_STATUS"
printf 'Systemd hardening verified; /mnt/storage is inaccessible to the service.\n'
if [[ "$RUNNER_STATUS" != online ]]; then
  printf '\nLocal service is active, but GitHub has not reported it online. Inspect:\n  sudo journalctl -u %s -n 80 --no-pager\n' "$UNIT_NAME" >&2
  exit 2
fi
