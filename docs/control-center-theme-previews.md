# Control Center theme previews

The Control Center follows the desktop color-scheme and contrast preferences on
GTK 4.20 and newer. Theme preview options provide temporary, application-local
visual QA without writing GTK settings, desktop portal settings, configuration
files, or environment variables.

Run these commands from the repository root as the normal desktop user:

| Command | Preview |
| --- | --- |
| `python scripts/control_center/app.py --preview-light` | Light palette, normal contrast |
| `python scripts/control_center/app.py --preview-high-contrast` | Dark palette, increased contrast |
| `python scripts/control_center/app.py --preview-light-high-contrast` | Light palette, increased contrast |

Close the preview window to end the override. A normal launch resumes following
the desktop preferences. Each preview requires GTK 4.20 or newer and fails
closed on older GTK versions; the standard dark-mode application remains
available on older supported GTK 4 releases.

These are optional, process-local visual previews. Normal application launch
follows the system color-scheme and contrast preferences; the preview flags do
not change desktop settings or add a manual theme selector.
