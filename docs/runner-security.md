# Runner Security Architecture

## Current state — 2026-11-30

The repository uses a dedicated, unprivileged self-hosted runner on the owner's physical Arch workstation. It is a restricted native systemd service, not a disposable virtual machine.

The Physical CI workflow is deliberately restricted:

- Push events are limited to `main` and the M4 integration branch.
- Pull-request events are limited to the explicitly listed integration bases.
- A pull-request job runs only when the head repository is this repository and the author is the project owner (`sunxsaturn`).
- Forks, untrusted authors, `pull_request_target`, issue-comment commands and manual dispatch are not accepted.
- The workflow checks out source with credential persistence disabled.
- CI runs validation, tests, preflight and plan-only commands. It does not execute the unified installer's apply path or privileged system changes.

Runner labels are `self-hosted`, `linux`, `x64`, `arch-desktop`.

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
