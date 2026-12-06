#!/usr/bin/env bash
# Install the fixed, root-owned SDDM helper, policy and Ouroboros Glass theme.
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
THEME_SOURCE="$ROOT/config/sddm/ouroboros-glass"
THEME_TARGET="/usr/share/sddm/themes/ouroboros-glass"
SNAPSHOT_DIR="/var/lib/sddm/ouroboros"
HELPER_TARGET="/usr/libexec/ouroboros-sddm-settings"
POLICY_TARGET="/usr/share/polkit-1/actions/org.ouroboros.sddm.policy"
SDDM_CONFIG_SOURCE="$ROOT/config/sddm/90-ouroboros.conf"
SDDM_CONFIG_DIR="/etc/sddm.conf.d"
SDDM_CONFIG_TARGET="/etc/sddm.conf.d/90-ouroboros.conf"
SDDM_CURSOR_DROPIN_SOURCE="$ROOT/config/sddm/sddm.service.d/20-ouroboros-cursor-path.conf"
SDDM_CURSOR_DROPIN_DIR="/etc/systemd/system/sddm.service.d"
SDDM_CURSOR_DROPIN_TARGET="$SDDM_CURSOR_DROPIN_DIR/20-ouroboros-cursor-path.conf"
for source in "$HELPER_SOURCE" "$POLICY_SOURCE" \
  "$THEME_SOURCE" "$THEME_SOURCE/metadata.desktop" \
  "$THEME_SOURCE/theme.conf" "$THEME_SOURCE/Main.qml" \
  "$THEME_SOURCE/arrow-down.svg" "$THEME_SOURCE/.ouroboros-managed" \
  "$SDDM_CONFIG_SOURCE" "$SDDM_CURSOR_DROPIN_SOURCE"; do
  [[ ! -L "$source" ]] || {
    echo "Refusing a symlinked SDDM installation source: $source" >&2
    exit 3
  }
done
[[ -f "$HELPER_SOURCE" && -f "$POLICY_SOURCE" &&
   -d "$THEME_SOURCE" && -f "$THEME_SOURCE/metadata.desktop" &&
   -f "$THEME_SOURCE/theme.conf" && -f "$THEME_SOURCE/Main.qml" &&
   -f "$THEME_SOURCE/arrow-down.svg" &&
   -f "$THEME_SOURCE/.ouroboros-managed" &&
   -f "$SDDM_CONFIG_SOURCE" && -f "$SDDM_CURSOR_DROPIN_SOURCE" ]] || {
  echo "Refusing: the SDDM helper, policy or Ouroboros Glass theme source is incomplete." >&2
  exit 3
}
if [[ "$MODE" == "--dry-run" ]]; then
  echo "PLAN ONLY — install the fixed root-owned SDDM helper:"
  echo "  /usr/libexec/ouroboros-sddm-settings (root:root, 0755)"
  echo "  /usr/share/polkit-1/actions/org.ouroboros.sddm.policy (root:root, 0644)"
  echo "  $THEME_TARGET (root:root, 0755; QML files 0644)"
  echo "The theme reads the boot-safe wallpaper, palette and crest snapshots from $SNAPSHOT_DIR."
  echo "The greeter uses the wallpaper-tinted Ouroboros cursor at 30 px through XCURSOR_PATH."
  echo "The first install creates the Ouroboros Glass SDDM theme selection only when no Ouroboros drop-in exists."
  echo "Existing SDDM Settings preferences are preserved; the greeter service is not restarted."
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

# Validate the caller and snapshot target before changing any installed files.
desktop_uid="${SUDO_UID:-}"
[[ "$desktop_uid" =~ ^[1-9][0-9]*$ ]] || {
  echo "Refusing: run this installer through sudo from a non-root desktop user." >&2
  exit 6
}
command -v setfacl >/dev/null 2>&1 || {
  echo "Refusing: install the Arch 'acl' package before enabling wallpaper sync." >&2
  exit 6
}
# /var/lib/sddm is commonly 0750 sddm:sddm. Grant the invoking user
# traversal only (no directory listing) so they can reach the dedicated
# snapshot directory without exposing other SDDM state.
[[ -d /var/lib/sddm && ! -L /var/lib/sddm ]] || {
  echo "Refusing: /var/lib/sddm must be an existing, non-symlink directory." >&2
  exit 6
}
if [[ -e "$SNAPSHOT_DIR" || -L "$SNAPSHOT_DIR" ]]; then
  [[ ! -L "$SNAPSHOT_DIR" && -d "$SNAPSHOT_DIR" && -O "$SNAPSHOT_DIR" ]] || {
    echo "Refusing: the SDDM wallpaper snapshot path must be a root-owned, non-symlink directory." >&2
    exit 6
  }
fi
for directory in /usr/share/polkit-1/actions /usr/share/sddm/themes /etc/systemd/system; do
  [[ -d "$directory" && ! -L "$directory" && -O "$directory" ]] || {
    echo "Refusing an unsafe system installation directory: $directory" >&2
    exit 6
  }
done

# /usr/libexec is optional on Arch Linux. Accept an existing directory only
# when it is a real root-owned directory; when absent, validate /usr now and
# create the optional directory only after every other safety check succeeds.
if [[ -e /usr/libexec || -L /usr/libexec ]]; then
  [[ -d /usr/libexec && ! -L /usr/libexec && -O /usr/libexec ]] || {
    echo "Refusing an unsafe system installation directory: /usr/libexec" >&2
    exit 6
  }
else
  [[ -d /usr && ! -L /usr && -O /usr ]] || {
    echo "Refusing an unsafe parent directory for /usr/libexec: /usr" >&2
    exit 6
  }
fi
for target in "$HELPER_TARGET" "$POLICY_TARGET"; do
  if [[ -e "$target" || -L "$target" ]]; then
    [[ ! -L "$target" && -f "$target" && -O "$target" ]] || {
      echo "Refusing an unowned, symlinked or non-regular managed system file: $target" >&2
      exit 6
    }
  fi
done
if [[ -e "$SDDM_CONFIG_DIR" || -L "$SDDM_CONFIG_DIR" ]]; then
  [[ -d "$SDDM_CONFIG_DIR" && ! -L "$SDDM_CONFIG_DIR" && -O "$SDDM_CONFIG_DIR" ]] || {
    echo "Refusing an unsafe SDDM configuration directory: $SDDM_CONFIG_DIR" >&2
    exit 6
  }
else
  [[ -d /etc && ! -L /etc && -O /etc ]] || {
    echo "Refusing an unsafe parent directory for $SDDM_CONFIG_DIR: /etc" >&2
    exit 6
  }
fi
if [[ -e "$SDDM_CONFIG_TARGET" || -L "$SDDM_CONFIG_TARGET" ]]; then
  [[ ! -L "$SDDM_CONFIG_TARGET" && -f "$SDDM_CONFIG_TARGET" && -O "$SDDM_CONFIG_TARGET" ]] || {
    echo "Refusing an unowned, symlinked or non-regular SDDM configuration: $SDDM_CONFIG_TARGET" >&2
    exit 6
  }
fi
if [[ -e "$SDDM_CURSOR_DROPIN_DIR" || -L "$SDDM_CURSOR_DROPIN_DIR" ]]; then
  [[ -d "$SDDM_CURSOR_DROPIN_DIR" && ! -L "$SDDM_CURSOR_DROPIN_DIR" && -O "$SDDM_CURSOR_DROPIN_DIR" ]] || {
    echo "Refusing an unsafe SDDM service drop-in directory: $SDDM_CURSOR_DROPIN_DIR" >&2
    exit 6
  }
fi
if [[ -e "$SDDM_CURSOR_DROPIN_TARGET" || -L "$SDDM_CURSOR_DROPIN_TARGET" ]]; then
  [[ ! -L "$SDDM_CURSOR_DROPIN_TARGET" && -f "$SDDM_CURSOR_DROPIN_TARGET" && -O "$SDDM_CURSOR_DROPIN_TARGET" ]] || {
    echo "Refusing an unsafe SDDM cursor service drop-in: $SDDM_CURSOR_DROPIN_TARGET" >&2
    exit 6
  }
  grep -q '^# Managed by Ouroboros:' "$SDDM_CURSOR_DROPIN_TARGET" || {
    echo "Refusing to overwrite a custom SDDM service drop-in: $SDDM_CURSOR_DROPIN_TARGET" >&2
    exit 6
  }
fi
if [[ -e "$THEME_TARGET" || -L "$THEME_TARGET" ]]; then
  [[ ! -L "$THEME_TARGET" && -d "$THEME_TARGET" &&
     -f "$THEME_TARGET/.ouroboros-managed" && ! -L "$THEME_TARGET/.ouroboros-managed" ]] || {
    echo "Refusing to overwrite an unowned or symlinked SDDM theme: $THEME_TARGET" >&2
    exit 5
  }
  for name in metadata.desktop theme.conf Main.qml arrow-down.svg .ouroboros-managed; do
    target_file="$THEME_TARGET/$name"
    [[ ! -L "$target_file" && ( ! -e "$target_file" || -f "$target_file" ) ]] || {
      echo "Refusing an unexpected or symlinked managed theme file: $target_file" >&2
      exit 5
    }
  done
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  backup="$THEME_TARGET.backup.$stamp"
  suffix=0
  while [[ -e "$backup" || -L "$backup" ]]; do
    suffix=$((suffix + 1))
    backup="$THEME_TARGET.backup.$stamp.$suffix"
  done
  cp -a -- "$THEME_TARGET" "$backup"
  echo "Preserved existing managed theme: $backup"
fi
# Create Arch's optional libexec directory only after all path, owner,
# source and replacement checks have passed. Never follow a symlink here.
if [[ ! -e /usr/libexec && ! -L /usr/libexec ]]; then
  install -d -o root -g root -m 0755 /usr/libexec
fi
[[ -d /usr/libexec && ! -L /usr/libexec && -O /usr/libexec ]] || {
  echo "Refusing an unsafe system installation directory: /usr/libexec" >&2
  exit 6
}
install -d -o root -g root -m 0755 "$THEME_TARGET"
for name in metadata.desktop theme.conf Main.qml arrow-down.svg .ouroboros-managed; do
  install -o root -g root -m 0644 "$THEME_SOURCE/$name" "$THEME_TARGET/$name"
done
chown root:root "$THEME_TARGET"
chmod 0755 "$THEME_TARGET"
install -D -o root -g root -m 0755 "$HELPER_SOURCE" "$HELPER_TARGET"
install -D -o root -g root -m 0644 "$POLICY_SOURCE" "$POLICY_TARGET"
# Configure the branded greeter on first install. A pre-existing Ouroboros
# drop-in belongs to Login Screen Settings and is preserved on every reinstall.
if [[ -e "$SDDM_CONFIG_TARGET" ]]; then
  echo "Preserved existing SDDM Login Screen settings: $SDDM_CONFIG_TARGET"
else
  install -d -o root -g root -m 0755 "$SDDM_CONFIG_DIR"
  install -o root -g root -m 0644 "$SDDM_CONFIG_SOURCE" "$SDDM_CONFIG_TARGET"
  echo "Selected Ouroboros Glass as the initial SDDM greeter theme."
fi
# Give only the invoking desktop user write access to the root-owned snapshot
# directory. SDDM can read snapshots via the directory's 0755 permissions.
setfacl -m "u:${desktop_uid}:--x" /var/lib/sddm
install -d -o root -g root -m 0755 "$SNAPSHOT_DIR"
setfacl -b "$SNAPSHOT_DIR"
chmod 0755 "$SNAPSHOT_DIR"
setfacl -m "u:$desktop_uid:rwx" "$SNAPSHOT_DIR"

# Publish a narrowly scoped XCursor lookup path for the SDDM greeter.
if [[ ! -d "$SDDM_CURSOR_DROPIN_DIR" ]]; then
  install -d -o root -g root -m 0755 "$SDDM_CURSOR_DROPIN_DIR"
fi
if [[ -e "$SDDM_CURSOR_DROPIN_TARGET" || -L "$SDDM_CURSOR_DROPIN_TARGET" ]]; then
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  backup="$SDDM_CURSOR_DROPIN_TARGET.backup.$stamp"
  suffix=0
  while [[ -e "$backup" || -L "$backup" ]]; do
    suffix=$((suffix + 1))
    backup="$SDDM_CURSOR_DROPIN_TARGET.backup.$stamp.$suffix"
  done
  cp -a -- "$SDDM_CURSOR_DROPIN_TARGET" "$backup"
fi
install -o root -g root -m 0644 "$SDDM_CURSOR_DROPIN_SOURCE" "$SDDM_CURSOR_DROPIN_TARGET"

# Migrate only legacy Ouroboros greeter defaults; preserve custom user settings.
python3 - "$SDDM_CONFIG_TARGET" <<'PY'
import os, stat, sys, tempfile
from pathlib import Path
path = Path(sys.argv[1])
if path.is_file() and not path.is_symlink():
    original = path.read_bytes()
    lines = original.decode("utf-8").splitlines()
    section = None
    managed = False
    cursor_seen = False
    size_seen = False
    output = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            section = stripped[1:-1].strip().casefold()
            output.append(line)
            continue
        if section == "theme":
            key, sep, value = line.partition("=")
            if sep and key.strip().casefold() == "current" and value.strip() == "ouroboros-glass":
                managed = True
            elif sep and key.strip().casefold() == "cursortheme":
                cursor_seen = True
                if not value.strip():
                    line = f"{key}=Ouroboros-Cursor"
            elif sep and key.strip().casefold() == "cursorsize":
                size_seen = True
                if value.strip() in {"", "23", "24"}:
                    line = f"{key}=30"
        output.append(line)
    if managed:
        section_index = next((i for i, value in enumerate(output) if value.strip().casefold() == "[theme]"), None)
        if section_index is not None:
            section_end = next((i for i in range(section_index + 1, len(output)) if output[i].lstrip().startswith("[")), len(output))
            additions = []
            if not cursor_seen:
                additions.append("CursorTheme=Ouroboros-Cursor")
            if not size_seen:
                additions.append("CursorSize=30")
            output[section_end:section_end] = additions
            updated = ("\n".join(output).rstrip() + "\n").encode("utf-8")
            if updated != original:
                info = path.stat()
                fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
                try:
                    with os.fdopen(fd, "wb") as stream:
                        stream.write(updated)
                        stream.flush()
                        os.fsync(stream.fileno())
                    os.chmod(temporary, stat.S_IMODE(info.st_mode))
                    os.chown(temporary, 0, 0)
                    os.replace(temporary, path)
                finally:
                    try: os.unlink(temporary)
                    except FileNotFoundError: pass
                print("Migrated Ouroboros Glass cursor defaults to Ouroboros-Cursor (30 px).")
PY
systemctl daemon-reload
echo "Installed the restricted Ouroboros SDDM helper, policy, greeter theme and dynamic cursor path."
echo "The active desktop wallpaper will be copied to the SDDM snapshot automatically; only the invoking user can update it."
echo "The first-install greeter selection is configured or existing Login Screen settings are preserved."
echo "The SDDM service was not restarted; the greeter change takes effect at the next graphical boot."
