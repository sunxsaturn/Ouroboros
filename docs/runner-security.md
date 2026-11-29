# Self-hosted Runner and CI Security

## Primary runner

The physical Arch Linux workstation is the project's primary GitHub Actions runner. The intended runner is repository-scoped, named `arch-desktop-primary`, and carries the labels `self-hosted,Linux,X64,arch-desktop`. Its dedicated service account is `actions-runner`, with no sudo access or supplementary groups. The runner installation and work directories are `/opt/actions-runner` and `/var/lib/actions-runner/_work`.

The runner service must be hardened with a private temporary directory and devices, no new privileges, strict system/home protection, an empty capability bounding set, and writable access limited to its installation and work directories. The runner is not an isolation boundary against malicious code with access to the runner process. Keep it restricted to trusted repository-owner pushes.

## Workflow trust boundary

- Trigger: pushes to `main` only.
- Job condition independently verifies `github.event_name == 'push'` and `github.ref == 'refs/heads/main'`.
- Runner labels: `self-hosted, linux, x64, arch-desktop`.
- Workflow token permission: `contents: read`.
- Checkout uses a pinned action revision and `persist-credentials: false`.
- No pull-request, fork, issue-comment, or manual untrusted-code execution.
- Ten-minute job timeout; superseded main-branch runs are cancelled.

Never change this workflow to execute pull-request or fork code on the physical workstation. Review and merge contributions into main only after their source is trusted.

## Scope of CI

Static CI runs manifest validation, Python unit tests and shell syntax checks. It does not run the installer, invoke sudo, change system packages, manipulate boot configuration, mount disks, access hardware devices, or modify the desktop session.

## Bare-metal acceptance

The logged-in user explicitly initiates nested Hyprland and hardware acceptance tests. Those tests are distinct from the background CI service. The workstation remains the authoritative physical test target for GPU/Vulkan, monitor modes, PipeWire/WirePlumber, networking, Bluetooth, keyboard layout and read-only storage visibility.

## Safety boundaries

- Never modify `/mnt/storage`.
- Never partition, format, or automatically mount disks.
- The runner account must not gain sudo or access to the interactive user's home/session.
- Keep runner registration tokens out of Git and shell history; they are short-lived.
- VM-based validation is not part of the active project plan.
- If runner hardening or the main-only workflow trigger drifts, disable the service until corrected.
