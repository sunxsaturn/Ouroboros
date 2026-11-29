# Runner Security Architecture

## Current state (2026-11-29)

The repository uses a dedicated, unprivileged self-hosted runner on the owner's physical Arch workstation. It is a restricted native systemd service, not a disposable virtual machine.

The Physical CI workflow is deliberately restricted:

- Trigger: push to `main` only.
- No `pull_request`, `pull_request_target`, fork, issue-comment or manual trigger.
- Job condition independently checks that the event is a push to `refs/heads/main`.
- Runner labels: `self-hosted`, `linux`, `x64`, `arch-desktop`.
- Workflow token permission: `contents: read`.
- Checkout uses a pinned action revision and `persist-credentials: false`.
- Job timeout: 10 minutes; superseded runs on the same ref are cancelled.

The runner account is `actions-runner`, separate from the interactive user, with no supplementary groups or sudo access. Its service hardening includes `NoNewPrivileges`, `PrivateDevices`, `PrivateTmp`, `ProtectSystem=strict`, `ProtectHome=yes`, an empty capability bounding set, and narrowly scoped writable paths (`/opt/actions-runner` and `/var/lib/actions-runner`).

## Workflow limits

- CI performs static validation, standard-library tests, shell syntax checks and non-privileged dry-runs only.
- CI does not install packages, run the unified installer, alter services, access libvirt, or modify physical storage.
- The workflow must not access `/mnt/storage`, user home data, browser profiles, SSH agents or personal credentials.
- No physical disk is passed to a test environment; the workflow does not perform destructive disk tests.

## Explicit limitations

- This is still a self-hosted runner on the physical workstation. systemd hardening reduces access; it is not equivalent to a disposable security boundary.
- Outbound network egress is not currently filtered.
- The runner is intended only for trusted code committed by the repository owner to `main`. Do not enable pull-request or fork execution on this runner.
- The runner has no KVM device, physical disk, `/mnt/storage`, host home directory, browser profile or SSH agent access through its service sandbox.
- Do not place repository, cloud, signing, deployment or personal credentials in runner environment variables or workspaces.

## Operational rules

- Keep the runner disabled if the service sandbox, main-only trigger or repository permissions drift.
- Never run untrusted pull requests, fork code, arbitrary issue-comment commands or user-supplied scripts on this runner.
- Keep the runner registration token out of Git; registration tokens are short-lived.
- Review workflow changes before merging them to `main`.
- Recheck the systemd unit and runner labels whenever the runner is re-registered.


## Local diagnostics collection

The shareable diagnostics interface is `make diagnostics`. It uses a fixed allowlist of read-only commands, no shell, a minimal fixed environment, bounded timeouts/output and best-effort redaction. It does not inspect user files, environment variables, disks, mounts, `/mnt/storage`, browser data or private keys; it does not write files or transmit data. Review output before sharing. The separate host baseline and hardware status scripts are local inventory tools, not a safe-to-share diagnostics bundle.
