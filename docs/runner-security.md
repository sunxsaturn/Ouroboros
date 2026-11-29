# Runner Security Architecture

## Current state

No self-hosted workflow is enabled in this scaffold. Pull requests, pushes and manual static checks run on GitHub-hosted runners with `contents: read`. This is intentional until the workstation and runner are inspected and isolated.

## Intended topology

1. **GitHub-hosted CI:** all pull-request validation, linting and unit tests. Treat pull-request code as untrusted.
2. **Disposable workstation runner environment:** a dedicated VM or ephemeral runner environment on the owner's workstation, separate from the interactive desktop. It receives no host home directory, personal documents, SSH agent, browser profile, `/mnt/storage`, or raw block devices.
3. **Arch test guest:** disposable Arch VM disks for installation, upgrades, rollback, and destructive-operation tests. Never pass through physical disks.
4. **Physical hardware checks:** narrow, read-only checks under the logged-in user. Privileged hardware changes are manual and separately approved.

## Trigger policy

The workstation runner must never execute `pull_request`, `pull_request_target`, `issue_comment`, `workflow_run`, or workflows from forks/untrusted branches. It is reserved for trusted code from the default branch after review, and only through a manually dispatched workflow with an approval gate. No repository or environment secrets are exposed to static CI.

## Runner identity and permissions

- Dedicated unprivileged operating-system account; no unrestricted `sudo`.
- No shared host home directories, credentials, personal mounts or personal data.
- Ephemeral work directory and VM snapshot reset after every job.
- Repository token permissions minimized to read-only unless a specific release job requires otherwise.
- Runner registration tokens are short-lived; never store them in Git.
- Restrict outbound network access to the endpoints required by the job where practical.
- Keep the runner disabled until the VM boundary, approval gate, and recovery path are demonstrated.

## Platform note

GitHub's current self-hosted runner documentation lists supported Linux distributions and includes Debian 10 or later; Arch Linux is not listed in that support table. The workstation's last reported OS was Debian 13, but its actual state must be rechecked. If the workstation moves to Arch, prefer a supported Debian runner VM or another explicitly validated runtime rather than assuming native Arch runner support.

## Activation gate

Before any self-hosted job is added, verify: VM isolation, no sudo, no host mounts, no PR triggers, default-branch restriction, environment approval, runner labels, log retention, and a tested teardown/reset. The relevant GitHub settings cannot be configured by the currently connected GitHub integration and must be checked in GitHub's repository settings.
