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
        "waybar",
        "Waybar",
        "Panel themes, layouts, modules, icon styles, fonts and typography.",
        "Core editor available",
        "Panel position and thickness, spacing, left/center/right placement, four neutral surface styles (Capsule, Minimal, Flat and Translucent), four curated layout presets, four managed-module order profiles, optional CPU/memory/tray hiding, curated clock formats, installed-font selection, font size, icon style, preview, apply and restore defaults are available. Wallpaper-derived tokens remain the only chromatic accent source. Drag-to-reorder remains in development.",
    ),
    SettingsPage(
        "hyprland",
        "Hyprland",
        "Desktop layout, windows, animations, workspaces, input, monitors and keybindings.",
        "Core Studio available",
        "Dwindle/Master layout, inner/outer gaps, border width, corner radius, active/inactive opacity, Balanced/Expressive/Reduced motion presets, bounded animation duration, schematic preview, transactional apply, live-value verification and restore defaults are available. Monitor, input and keybinding editors remain in development.",
    ),
    SettingsPage(
        "audio",
        "Audio",
        "Playback output and microphone/input device selection.",
        "Available",
        "Live WirePlumber enumeration and verified default-device switching are implemented; optional meters and mute controls remain planned.",
    ),
    SettingsPage(
        "notifications",
        "Notifications",
        "SwayNC notification center and popup appearance.",
        "Core styling available",
        "Bounded SwayNC corner radius, border width, padding, font size, spacing and background opacity controls with preview, apply and restore defaults. Wallpaper and global appearance tokens are consumed automatically; notification delivery and actions remain native to SwayNC.",
    ),
    SettingsPage(
        "sddm",
        "Login Screen",
        "Installed SDDM greeter themes, test-mode preview, fonts, cursors and optional theme-supported wallpaper backgrounds.",
        "Available",
        "Discovers installed themes only. Preview launches sddm-greeter in isolated --test-mode. Apply and Restore use a root-owned, allowlisted Polkit helper with dated backups; authentication, autologin and the running SDDM service are never changed.",
    ),
    SettingsPage(
        "updates",
        "Updates",
        "Project releases, Arch package updates and Flathub application updates.",
        "Read-only checks available",
        "Check the latest published project release, Arch package updates through checkupdates and Flathub application updates separately. This page does not install, remove, refresh the live Pacman database or reboot; a complete-upgrade apply flow remains future work.",
    ),
)


def page_by_key(key: str) -> SettingsPage:
    for page in PAGES:
        if page.key == key:
            return page
    raise KeyError(key)
