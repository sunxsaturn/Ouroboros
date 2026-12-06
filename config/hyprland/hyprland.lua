-- Arch Hyprland Desktop
-- Apply the highest advertised refresh rate at compositor startup and use
-- 125% fractional scaling for the desktop. The owner's AOC Q27G2SG4 remains
-- at native 2560x1440 / 155 Hz; its logical desktop is 2048x1152.
-- Hyprland 0.57 applies monitor rules through its Lua configuration; the
-- scripts/settings/monitor_auto.py verifies the active mode after startup
-- and never uses the removed legacy runtime monitor keyword interface.
-- Explicit saved Studio profiles take precedence over this fallback rule.
hl.monitor({
    output   = "",
    mode     = "highrr",
    position = "auto",
    scale    = 1.25,
})

-- One original regal sword, scepter and tome cursor theme serves Hyprcursor and legacy XCursor clients.
local homePath = os.getenv("HOME") or ""
local dataHome = os.getenv("XDG_DATA_HOME")
if not dataHome or dataHome == "" then dataHome = homePath .. "/.local/share" end
hl.env("XCURSOR_THEME", "Ouroboros-Cursor")
hl.env("HYPRCURSOR_THEME", "Ouroboros-Cursor")
hl.env("XCURSOR_PATH", dataHome .. "/icons:" .. homePath .. "/.icons:/usr/share/icons")
hl.env("XCURSOR_SIZE", "30")
hl.env("HYPRCURSOR_SIZE", "30")

-- GTK 3/4: prefer the native Wayland backend but keep X11 for compatibility.
hl.env("GDK_BACKEND", "wayland,x11")

-- SDL 3.2+: prefer native Wayland with X11 fallback and expose physical modes.
-- SCALE_TO_DISPLAY is only for non-DPI-aware SDL Wayland windows; the compositor
-- preserves one-to-one output for non-DPI-aware SDL Wayland games.
-- Qt selects its Wayland platform automatically in this session. Do not force a
-- global QT_SCALE_FACTOR/GDK_SCALE: that can double-scale DPI-aware applications.
-- XWayland is kept at scale 1 below so legacy fullscreen clients do not inherit
-- the desktop's fractional upscaling; this also means older XWayland desktop apps
-- may appear smaller. Wine/Proton backend selection itself is left unchanged.

-- SDL games: prefer native Wayland, keep X11 as a safe fallback, and expose
-- physical display modes to non-DPI-aware Wayland clients. SDL3 can therefore
-- request the physical display mode while the desktop uses a logical 125% scale.
hl.env("SDL_VIDEO_DRIVER", "wayland,x11")
hl.env("SDL_VIDEO_WAYLAND_MODE_EMULATION", "1")
hl.env("SDL_VIDEO_WAYLAND_SCALE_TO_DISPLAY", "1")
-- Native Qt5/Qt6 platform themes for the shared desktop appearance.
hl.env("QT_QPA_PLATFORMTHEME", "qt5ct:qt6ct")

hl.config({
    xwayland = {
        -- Keep X11 clients at 1:1 pixels on the fractional-scaled desktop.
        -- This avoids compositor upscaling for legacy games; XWayland desktop
        -- applications share the setting and may appear smaller.
        force_zero_scaling = true,
    },
    input = {
        kb_layout  = "us",
        kb_variant = "intl",
        numlock_by_default = true,
        follow_mouse = 1,
        sensitivity = 0,
        touchpad = {
            natural_scroll = false,
        },
    },
    binds = {
        -- Avoid mistaking small pointer movement for an intentional window drag.
        drag_threshold = 10,
    },
    general = {
        gaps_in = 5,
        gaps_out = 20,
        border_size = 2,
        layout = "dwindle",
        resize_on_border = false,
        allow_tearing = false,
    },
    decoration = {
        rounding = 10,
        active_opacity = 0.95,
        inactive_opacity = 0.90,
        shadow = { enabled = true },
        blur = { enabled = true, size = 8, passes = 2 },
    },
})

-- Frosted-glass layer surfaces: Waybar and Fuzzel keep 60% opaque
-- Obsidian surfaces while Hyprland blurs the wallpaper beneath them.
hl.layer_rule({
    name = "ouroboros-waybar-glass",
    match = { namespace = "waybar" },
    blur = true,
    ignore_alpha = 0.1,
})
hl.layer_rule({
    name = "ouroboros-fuzzel-glass",
    match = { namespace = "fuzzel" },
    blur = true,
    ignore_alpha = 0.1,
})

-- Optional validated visual overrides written by Hyprland Studio in Settings.
-- The base desktop remains usable when no Studio preferences have been applied.
pcall(require, "arch-hyprland-desktop.studio")
-- Wallpaper owns only the generated active/inactive border accent module.
pcall(require, "arch-hyprland-desktop.palette")

local mainMod = "SUPER"
local terminal = "kitty"
local fileManager = "thunar"
local menu = "fuzzel"
local browser = "firefox"
local volumeController = (os.getenv("HOME") or "") .. "/.local/lib/arch-hyprland-desktop/settings/current/scripts/audio/volume.py"

-- Core application shortcuts.
hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + E", hl.dsp.exec_cmd(fileManager))
hl.bind(mainMod .. " + D", hl.dsp.exec_cmd(menu))
hl.bind(mainMod .. " + R", hl.dsp.exec_cmd(browser))

-- Hyprshot screenshots: Print = active monitor, Super+Print = active window,
-- Super+Shift+Print = interactively selected region. Images save to Pictures
-- (or XDG_PICTURES_DIR) and are copied to the clipboard.
hl.bind("Print", hl.dsp.exec_cmd("hyprshot -m output -m active"))
hl.bind(mainMod .. " + Print", hl.dsp.exec_cmd("hyprshot -m window -m active"))
hl.bind(mainMod .. " + SHIFT + Print", hl.dsp.exec_cmd("hyprshot -m region"))

-- Window controls and focus navigation.
hl.bind(mainMod .. " + Q", hl.dsp.window.close())
-- Native wallpaper-accented session and power menu.
hl.bind(mainMod .. " + SHIFT + X", hl.dsp.exec_cmd("python ~/.local/lib/arch-hyprland-desktop/settings/current/scripts/power_menu/app.py"))
hl.bind(mainMod .. " + V", hl.dsp.window.float({ action = "toggle" }))

-- Fn-row media keys are delivered as standard XF86 keysyms by keyboard firmware.
hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("/usr/bin/python3 " .. string.format("%q", volumeController) .. " up"), { repeating = true, locked = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("/usr/bin/python3 " .. string.format("%q", volumeController) .. " down"), { repeating = true, locked = true })
hl.bind("XF86AudioMute", hl.dsp.exec_cmd("/usr/bin/python3 " .. string.format("%q", volumeController) .. " mute"), { locked = true })
-- Microphone controls target the current default PipeWire input.
hl.bind(mainMod .. " + SHIFT + XF86AudioRaiseVolume", hl.dsp.exec_cmd("/usr/bin/python3 " .. string.format("%q", volumeController) .. " mic-up"), { repeating = true, locked = true })
hl.bind(mainMod .. " + SHIFT + XF86AudioLowerVolume", hl.dsp.exec_cmd("/usr/bin/python3 " .. string.format("%q", volumeController) .. " mic-down"), { repeating = true, locked = true })
hl.bind(mainMod .. " + SHIFT + XF86AudioMute", hl.dsp.exec_cmd("/usr/bin/python3 " .. string.format("%q", volumeController) .. " mic-mute"), { locked = true })
hl.bind("XF86AudioPlay", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPrev", hl.dsp.exec_cmd("playerctl previous"), { locked = true })
hl.bind("XF86AudioNext", hl.dsp.exec_cmd("playerctl next"), { locked = true })
hl.bind(mainMod .. " + left",  hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up",    hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down",  hl.dsp.focus({ direction = "down" }))

-- Hyprland 0.55 Lua mouse dispatchers.
-- Super + left-drag moves a window; Super + right-drag resizes it.
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

for i = 1, 10 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key, hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

-- Start the panel on every new Hyprland session.
-- Keep the requested applications on their assigned workspaces.
-- Discord and Steam must not switch workspace or take initial focus.
hl.window_rule({
    name = "firefox-workspace",
    match = { initial_class = "(?i)^(firefox|navigator)$" },
    workspace = "1",
})
hl.window_rule({
    name = "spotify-workspace",
    match = { initial_class = "(?i)^spotify$" },
    workspace = "1",
})
hl.window_rule({
    name = "discord-workspace",
    match = { initial_class = "(?i)^(discord|com[.]discordapp[.]Discord)$" },
    workspace = "2 silent",
    no_initial_focus = true,
})
hl.window_rule({
    name = "steam-workspace",
    match = { initial_class = "(?i)^(steam|steamwebhelper)$" },
    workspace = "2 silent",
    no_initial_focus = true,
})

-- Start the Polkit authentication agent explicitly. The package is part of the
-- fixed base manifest, but its desktop autostart entry targets desktop environments
-- that Ouroboros does not use. Without this process, pkexec has no graphical prompt.
-- Keep it inside the session start hook so it inherits the live Wayland/D-Bus session.
-- Start the full user desktop stack on every new Hyprland session.
hl.on("hyprland.start", function()
    -- Use an absolute HOME path: Hyprland's asynchronous exec API does not
    -- guarantee shell tilde expansion. One process owns ordered initialization.
    local home = os.getenv("HOME")
    if home and home ~= "" then
        local startup = home .. "/.local/lib/arch-hyprland-desktop/settings/current/scripts/session/startup.py"
        hl.exec_cmd("/usr/bin/python3 " .. string.format("%q", startup))
    else
        hl.exec_cmd("notify-send 'Ouroboros startup' 'HOME is unavailable; session personalization did not start.'")
    end
    hl.exec_cmd("/usr/lib/polkit-gnome/polkit-gnome-authentication-agent-1")
end)
