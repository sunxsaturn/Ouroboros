# Security Policy

## Supported scope

This project targets a single-owner Arch Linux desktop. Security issues affecting installation, privileged operations, update handling, runner boundaries, data protection, or secret handling should be treated as high priority.

## Reporting

Do not publish credentials, runner registration tokens, private hardware inventory, or personal logs in issues. Use GitHub's private vulnerability reporting when available, or contact the repository owner through a private channel.

## Project security rules

- Never run fork pull-request code on the workstation runner.
- Never give workflow jobs unrestricted `sudo` on the host.
- Never put GitHub tokens, passwords, Wi-Fi credentials, or runner tokens in the repository.
- Do not auto-format, auto-partition, auto-repair filesystems, or alter protected mounts.
- Privileged operations must be explicit, narrowly scoped, interactive where possible, and preceded by a backup or disposable-environment test.
- Pin third-party GitHub Actions to full commit SHAs and use least-privilege workflow permissions.
