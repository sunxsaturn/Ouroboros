# H510 audio and single-instance desktop acceptance

This record defines regression checks for the maintenance update. It is a test plan, not a claim that a fresh install has already passed physical acceptance.

## H510-PRO audio handling

The target device is the XiiSound/Weltrend H510-PRO Wireless USB audio device (`040b:0897`, ALSA component `USB040b:0897`).

The user deployment installs one WirePlumber drop-in under:

`~/.config/wireplumber/wireplumber.conf.d/51-h510-soft-mixer.conf`

It matches only the H510-PRO ALSA card name and enables `api.alsa.soft-mixer`. Other USB, motherboard and HDMI devices do not match this rule.

The Hyprland volume helper verifies all of the following before it changes the H510 output:

- The PipeWire playback node has the expected H510 node-name prefix.
- The parent device reports `alsa.components = "USB040b:0897"`.
- The parent device reports `api.alsa.soft-mixer = "true"`.

When verified, volume-up/down and mute operate on the H510's named final PipeWire sink through `pactl`. Volume changes are clamped to 0–100%. When the H510 is absent, the helper preserves normal default-sink controls. If the H510 is present but the software mixer is not active, the helper fails closed rather than writing to its faulty hardware mixer.

The Settings keybinding catalogue and shipped Hyprland Lua profile use the same controller. The audio settings/device selector remains unchanged.

### Physical acceptance on the supported workstation

1. Connect the H510-PRO and start a normal Hyprland session.
2. Inspect its PipeWire device and confirm `api.alsa.soft-mixer = "true"`.
3. Play stereo audio through EasyEffects to the H510.
4. Record `amixer -c 0 get PCM`, then press volume-down and volume-up. Confirm the software sink level changes by five percentage points and the ALSA PCM hardware value does not change.
5. Test mute/unmute and confirm both channels remain present.
6. Disconnect the H510 and confirm the same media keys still control the normal default sink.
7. Connect a non-H510 audio device and confirm no H510-specific WirePlumber rule matches it.

## Single-instance GTK applications

The Power Menu, Settings, Wallpapers and Control Center use unique GTK application IDs. A repeated launcher or keybinding activation must present the existing visible window rather than construct another one.

### Physical acceptance

1. Launch each application.
2. Activate its launcher or keybinding five times while its window is open.
3. Confirm exactly one window/task entry remains and that the existing window is brought to the foreground.
4. Close the window, launch it again, and confirm a new single window opens normally.
5. In the Power Menu, open and cancel a logout confirmation; repeated menu activations must not create stacked menus.

## Automated coverage

Portable CI covers the H510 identity/soft-mixer safety gate, bounded software volume, generic-device fallback, idempotent WirePlumber drop-in deployment and single-window activation behavior for all four GTK applications.
