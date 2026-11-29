# CI and Runner Security

## Static CI

Static validation runs on GitHub-hosted `ubuntu-latest` ephemeral runners for pushes to `main` and pull requests targeting `main`. The workflow has read-only repository permissions, checks out source without persisting credentials, pins third-party actions to immutable commit SHAs, and has a ten-minute timeout.

Pull-request code is untrusted input. It runs only on GitHub-hosted ephemeral infrastructure, never on the owner's physical workstation. No secrets are required or exposed to this workflow.

The workflow validates Python manifest logic and unit tests and parses shell syntax. It does not run the installer, invoke sudo, access hardware, mount disks, or modify the host.

## Bare-metal validation

The owner's physical Arch workstation remains the authoritative target for:
- The unified installer and repeatability checks.
- Nested Hyprland rendering, keyboard, pointer and window-management acceptance.
- AMD GPU/Vulkan, monitor modes, audio, network, Bluetooth and keyboard layout.
- Read-only storage visibility checks.

These tests are explicitly initiated in the logged-in user session. They are not CI jobs and do not require a self-hosted Actions runner.

## Storage and recovery boundaries

- Never modify `/mnt/storage`.
- Never partition, format, or automatically mount disks.
- Do not run untrusted pull-request or fork code on a self-hosted workstation runner.
- Do not add credentials or secrets to static validation.
- VM-based validation is not part of the active project plan.
