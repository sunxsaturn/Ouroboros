-- Arch Hyprland Desktop
-- Physical workstation baseline: AOC Q27G2, 2560x1440 at 155 Hz.
-- This profile targets the primary display used by the reference workstation.

hl.monitor({
    output   = "DP-2",
    mode     = "2560x1440@155",
    position = "auto",
    scale    = 1,
})

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")
-- Native Qt5/Qt6 platform themes for the shared desktop appearance.
hl.env("QT_QPA_PLATFORMTHEME", "qt5ct:qt6ct")

hl.config({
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
        active_opacity = 1.0,
        inactive_opacity = 1.0,
        shadow = { enabled = true },
        blur = { enabled = true, size = 3, passes = 1 },
    },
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

-- Core application shortcuts.
hl.bind(mainMod .. " + Q", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + E", hl.dsp.exec_cmd(fileManager))
hl.bind(mainMod .. " + R", hl.dsp.exec_cmd(menu))

-- Hyprshot screenshots: Print = active monitor, Super+Print = active window,
-- Super+Shift+Print = interactively selected region. Images save to Pictures
-- (or XDG_PICTURES_DIR) and are copied to the clipboard.
hl.bind("Print", hl.dsp.exec_cmd("hyprshot -m output -m active"))
hl.bind(mainMod .. " + Print", hl.dsp.exec_cmd("hyprshot -m window -m active"))
hl.bind(mainMod .. " + SHIFT + Print", hl.dsp.exec_cmd("hyprshot -m region"))

-- Window controls and focus navigation.
hl.bind(mainMod .. " + C", hl.dsp.window.close())
hl.bind(mainMod .. " + V", hl.dsp.window.float({ action = "toggle" }))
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
hl.on("hyprland.start", function()
    hl.exec_cmd("waybar")
end)
