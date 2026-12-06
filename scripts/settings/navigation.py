"""Navigation model for the central Settings application.

This module is intentionally UI-toolkit independent so page availability and
navigation order can be validated without opening a graphical session.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SettingsPage:
    key: str
    title: str
    description: str
    state_title: str = "In development"
    state_description: str = "This section is planned but does not apply changes in this release."


PAGES = (
    SettingsPage(
        "appearance",
        "Appearance",
        "Global light/dark preference and supported application appearance integration.",
        "Available",
        "System, Light and Dark appearance controls are implemented in the current foundation.",
    ),
    SettingsPage(
        "network",
        "Network",
        "Wi-Fi, wired devices, saved connections and VPN profiles managed by NetworkManager.",
        "Core connection controls available",
        "Live Wi-Fi radio control, device status, Wi-Fi discovery and saved connection activation/deactivation are available. Passwords and advanced VPN authoring stay inside NetworkManager secure connection editor.",
    ),
    SettingsPage(
        "waybar",
        "Waybar",
        "Panel themes, layouts, modules, icon styles, fonts and typography.",
        "Core editor available",
        "Panel position and thickness, spacing, left/center/right placement, seven neutral surface themes (Capsule, Minimal, Flat, Translucent, Islands, Outline and Compact), live previews, preserved module placement, optional module visibility, curated layout and module-order presets, clock formats, installed-font selection and immediate transactional CSS-only theme apply are available, alongside Restore defaults. Changing a visual theme does not rewrite config.jsonc or reorder modules. Wallpaper-derived tokens remain the only chromatic accent source. Drag-to-reorder remains in development.",
    ),
    SettingsPage(
        "hyprland",
        "Hyprland",
        "Window layout, borders, opacity, animations and desktop behavior.",
        "Core Studio available",
        "Dwindle/Master layout, inner/outer gaps, border width, corner radius, active/inactive opacity, Balanced/Expressive/Reduced motion presets and bounded animation duration apply immediately through a verified Lua transaction with live-value verification and last-known-good rollback. Monitor and input editors remain in development; Keybindings has its own dedicated searchable, read-only reference.",
    ),
    SettingsPage(
        "keybindings",
        "Keybindings",
        "Searchable keyboard shortcuts and mouse gestures supplied by the desktop profile.",
        "Available",
        "Search and edit keyboard and mouse shortcuts by key, action or category. Each change is validated, backed up, applied immediately and rolled back automatically if Hyprland cannot reload it.",
    ),
    SettingsPage(
        "audio",
        "Audio",
        "Playback output and microphone/input device selection.",
        "Available",
        "Live WirePlumber enumeration, immediate default-device switching and hardware profile management are implemented. Waybar provides per-device playback/microphone volume and mute controls.",
    ),
    SettingsPage(
        "notifications",
        "Notifications",
        "SwayNC notification center and popup appearance.",
        "Core styling available",
        "Bounded SwayNC corner radius, border width, padding, font size, spacing and background opacity controls with live preview, immediate stylesheet apply/rollback and restore defaults. Wallpaper and global appearance tokens are consumed automatically; notification delivery and actions remain native to SwayNC.",
    ),
    SettingsPage(
        "sddm",
        "Login Screen",
        "Installed SDDM greeter themes, test-mode preview, fonts, cursors and optional theme-supported wallpaper backgrounds.",
        "Available",
        "Discovers installed themes only. Preview launches sddm-greeter in isolated --test-mode. Each selection is saved immediately through a root-owned, allowlisted Polkit helper with dated backups; changes affect the next greeter start. Restore uses the same helper; authentication, autologin and the running SDDM service are never changed.",
    ),
    SettingsPage(
        "updates",
        "Updates",
        "Project releases, Arch package updates and Flathub application updates.",
        "Download-only updates available",
        "Check project releases, Arch packages and Flathub applications separately. Download Arch packages with checkupdates --download using its separate temporary database and download Flatpak updates with --no-deploy; neither action installs or deploys software. An opt-in preference can automatically download pending Arch/Flatpak updates after a manual Settings check. Installing remains a separate full-upgrade operation; no AUR source is supported.",
    ),
)


def page_by_key(key: str) -> SettingsPage:
    for page in PAGES:
        if page.key == key:
            return page
    raise KeyError(key)
