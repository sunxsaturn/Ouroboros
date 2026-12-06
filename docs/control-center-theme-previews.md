# Control Center dark-theme accessibility preview

Ouroboros uses one permanent visual mode: Obsidian Dark. The Control Center never follows a Light or System color-scheme preference. On GTK 4.20 and newer it can still honor the desktop's high-contrast accessibility preference without changing its dark surfaces.

Run this command from the repository root as the normal desktop user:

```bash
python scripts/control_center/app.py --preview-high-contrast
```

The preview changes only the Control Center process. Close the window to end the preview. It does not write GTK settings, portal settings, configuration files or environment variables. The option requires GTK 4.20 or newer; the normal dark Control Center remains available on older supported GTK 4 releases.
