# Runner Security Architecture

## Current state (2026-11-28)

The public repository uses a dedicated, unprivileged self-hosted runner on the owner's Arch workstation. It is a restricted native systemd service. The runner is not a VM and does not perform desktop integration tests.

The workflow is deliberately restricted:

- Trigger: push to main only.
- No pull_request, pull_request_target, fork, issue-comment, or manual untrusted-code trigger.
- Job condition independently checks that the event is a push to refs/heads/main.
- Runner labels: self-hosted, linux, x64, arch-desktop.
- Workflow token permission: contents: read.
- Checkout uses a pinned action revision and persist-credentials: false.
- Job timeout: 10 minutes. Concurrency cancels superseded runs on the same ref.

The runner account is actions-runner, separate from the interactive user, with no supplementary groups or sudo access. Its service hardening includes NoNewPrivileges, PrivateDevices, PrivateTmp, ProtectSystem=strict, ProtectHome=yes, an empty capability bounding set, and narrowly scoped writable paths (/opt/actions-runner and /var/lib/actions-runner). Kernel, control-group, process, SUID/SGID and realtime protections are also enabled.

## Explicit limitations

- This is still a self-hosted runner on the physical workstation. systemd hardening reduces access; it does not provide the same isolation as an ephemeral runner.
- Outbound network egress is not currently filtered.
- The runner is intended only for trusted code committed by the repository owner to main. Do not enable pull-request or fork execution on this runner.
- The runner has no KVM device, physical disk, /mnt/storage, host home directory, browser profile or SSH agent access through its service sandbox.
- The current static workflow does not install packages, run the Arch installer, access libvirt, or modify the host system.

## Validation topology

1. Static CI: retain main-only trusted-source validation on the restricted self-hosted runner.
2. Nested compositor: run the explicitly initiated nested Hyprland acceptance test from the logged-in user's desktop. This is separate from CI and does not run as the runner account.
3. Physical hardware checks: use read-only commands under the logged-in user. Privileged changes require separate explicit approval.

VM-based validation is not part of the active project plan.

## Operational rules

- Keep the self-hosted runner disabled if the service sandbox, main-only trigger or repository permissions drift.
- Never run untrusted pull requests, fork code, arbitrary issue-comment commands, or user-supplied scripts on this runner.
- Keep the runner registration token out of Git; registration tokens are short-lived.
- Do not place repository, cloud, signing, deployment or personal credentials in runner environment variables or workspaces.
- Review workflow changes before merging them to main.
- Recheck the systemd unit and runner labels whenever the runner is re-registered.
