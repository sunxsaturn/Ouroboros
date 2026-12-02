#!/usr/bin/env bash
# Install the fixed, root-owned SDDM helper and its Polkit action.
set -Eeuo pipefail
PATH=/usr/bin:/bin
export PATH
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
MODE="${1:---dry-run}"

[[ "$MODE" == "--dry-run" || "$MODE" == "--apply" ]] || {
  echo "Usage: $0 [--dry-run|--apply]" >&2
  exit 2
}
HELPER_SOURCE="$ROOT/scripts/maintenance/sddm-privileged.py"
POLICY_SOURCE="$ROOT/polkit/org.ouroboros.sddm.policy"
[[ -f "$HELPER_SOURCE" && -f "$POLICY_SOURCE" ]] || {
  echo "Refusing: the SDDM helper or Polkit policy source is missing." >&2
  exit 3
}
if [[ "$MODE" == "--dry-run" ]]; then
  echo "PLAN ONLY — install the fixed root-owned SDDM helper:"
  echo "  /usr/libexec/ouroboros-sddm-settings (root:root, 0755)"
  echo "  /usr/share/polkit-1/actions/org.ouroboros.sddm.policy (root:root, 0644)"
  echo "No SDDM configuration or running service will be changed."
  exit 0
fi
[[ $EUID -eq 0 ]] || {
  echo "Refusing: run --apply with sudo." >&2
  exit 4
}
[[ -r /etc/os-release ]] && grep -qE '^ID=arch$' /etc/os-release || {
  echo "Refusing: this helper installer supports Arch Linux only." >&2
  exit 4
}
install -D -o root -g root -m 0755 "$HELPER_SOURCE" /usr/libexec/ouroboros-sddm-settings
install -D -o root -g root -m 0644 "$POLICY_SOURCE" /usr/share/polkit-1/actions/org.ouroboros.sddm.policy
/usr/bin/python3 -m py_compile "$HELPER_SOURCE"
rm -rf /usr/libexec/__pycache__
echo "Installed the restricted Ouroboros SDDM helper and Polkit policy."
echo "No SDDM config was changed and the SDDM service was not restarted."
