# Runner Security Architecture

## Current state — Ouroboros 1.1.2 (2026-12-03)

Runner modes are deliberately separated:

- **Graphical physical runner:** the normal desktop user, started only inside Hyprland by scripts/runner/setup-arch-runner.sh. It carries the arch-desktop and wayland labels and is the only runner eligible for Physical Arch Desktop CI.
- **Isolated headless runner:** the dedicated non-login arch-hyprland-ci account, with private devices, protected home/system paths, no capabilities and /mnt/storage hidden by its systemd sandbox. The re-enrollment helper creates this profile with the arch-headless label. The resume helper also recognizes an already-registered legacy arch-desktop service runner without relabelling or replacing it; neither service profile carries the wayland label required for graphical acceptance jobs.

Physical CI runs only on trusted main pushes or manual dispatch and requires both arch-desktop and wayland. Pull requests use disposable GitHub-hosted Portable Arch CI. The headless service runner is not a substitute for the graphical runner. Runner online status is intentionally not asserted here; verify it in Repository Settings → Actions → Runners and inspect the relevant workflow run before relying on a result.

## Re-enrollment procedure — only if the runner is retired

Only use the following procedure if the dedicated runner has been deliberately retired or its registration has been removed. **Do not rerun it while the current runner is online.** Run it from the normal desktop account after a future OS reinstall:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/scripts/ci/reconfigure-physical-runner.sh -o /tmp/reconfigure-physical-runner.sh && sudo bash /tmp/reconfigure-physical-runner.sh
```

The script:

1. Uses GitHub CLI authentication belonging to the invoking desktop user. If the CLI is missing, it installs the official Arch `github-cli` package; if not authenticated, it starts the browser device-login flow.
2. Refreshes the repository scope and requests a fresh repository runner registration token. The token is held only in memory and discarded immediately after registration.
3. Downloads the latest official x86_64 GitHub Actions runner release and verifies the SHA-256 digest published by GitHub before extraction.
4. Creates a dedicated system account (`arch-hyprland-ci`) with a non-login shell and no supplementary groups.
5. Registers a host-specific runner with the required `arch-headless` label.
6. Installs a systemd service and hardening drop-in: `NoNewPrivileges`, `PrivateDevices`, `PrivateTmp`, `ProtectSystem=strict`, `ProtectHome`, empty capability sets and an inaccessible `/mnt/storage`.
7. Enables the service and verifies the important systemd properties before reporting its GitHub status.

The script refuses to overwrite an existing runner directory or reuse an existing service account. Configuration and service commands run from inside the runner root because the upstream scripts use relative paths. The registration token is held only in memory and must never be copied into chat, saved in Git, or placed in shell history.

### Resume after registration but before service installation

If the setup output says **Runner successfully added** and then reports `Must run from runner root or install is corrupt`, do not rerun the full re-enrollment script. The account, runner directory and GitHub registration already exist. Complete the service setup with the resume-only helper:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/scripts/ci/complete-physical-runner-service.sh -o /tmp/complete-physical-runner-service.sh && sudo bash /tmp/complete-physical-runner-service.sh
```

This helper validates the existing local account, runner metadata, repository URL, host name and GitHub registration. It reads the runner's `.runner` JSON as UTF-8 with optional BOM support because the upstream registration file may include a byte-order mark. It verifies repository ownership using `gitHubUrl`; `serverUrl` identifies the Actions service endpoint, not the repository URL. It does not request a registration token, register a replacement, delete files or overwrite the runner. It installs the service from the runner root only when the `.service` marker is absent, then applies and verifies the same restricted systemd sandbox. If an unexpected partial service installation is detected, it stops and preserves the existing state for inspection.

The runner's writable paths are limited to its own installation/work directory and service home. It is not granted `sudo`, the interactive user's home, block devices, `/dev/kvm`, or `/mnt/storage`. The runner remains a restricted physical-host service, not a disposable VM; workflow checks must continue to be owner-only, read-only and plan-only.

The headless runner is not targeted by the graphical Physical CI workflow; that workflow requires the separate Wayland-labelled desktop runner. A local `systemctl is-active` result alone is not proof that GitHub sees this headless runner online.

## Host isolation

The runner uses a separate account and restricted systemd service. It has no sudo access or supplementary interactive-user groups. Service hardening includes `NoNewPrivileges`, `PrivateDevices`, `PrivateTmp`, `ProtectSystem=strict`, `ProtectHome=yes`, an empty capability bounding set, and narrowly scoped writable paths for the runner's own files.

The runner does not have access through its service sandbox to the interactive user's home, browser profiles, SSH agent, physical block devices, `/mnt/storage` or `/dev/kvm`. These controls reduce the impact of workflow mistakes; they are not equivalent to a disposable security boundary.

## Workflow requirements

- Keep workflow permissions minimal and read-only unless a separately reviewed workflow requires more.
- Keep `persist-credentials: false` on checkout.
- Do not execute user-supplied command strings or arbitrary scripts.
- Never run installer `--apply`, Pacman transactions, service mutations, mount operations, boot changes or configuration deployments from CI.
- Keep all installer tests plan-only and all recovery tests confined to synthetic temporary homes.
- Keep the self-hosted runner disabled if the service sandbox, actor/repository conditions, trigger list or permissions drift.
- Never run untrusted pull requests, fork code, arbitrary issue-comment commands or user-supplied scripts on this runner.
- Keep runner registration tokens out of Git; registration tokens are short-lived.
- Review workflow changes before merging them to `main`.

The separate real-host recovery acceptance workflow is explicitly scoped to its dedicated trigger branch and runs the read-only host recovery acceptance script. It must not be generalized into a generic pull-request or issue-comment runner.

## Local diagnostics collection

The shareable diagnostics interface is `make diagnostics`. It uses a fixed allowlist of read-only commands, no shell, a minimal fixed environment, bounded timeouts/output and best-effort redaction. It does not inspect user files, environment variables, disks, mounts, `/mnt/storage`, browser data or private keys; it does not write files or transmit data. Review output before sharing. The separate host baseline and hardware status scripts are local inventory tools, not a safe-to-share diagnostics bundle.
