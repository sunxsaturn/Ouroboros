# Contributing

Ouroboros is maintained as a single-owner project and is currently in **maintenance mode**. Read [the maintenance policy](docs/maintenance-mode.md) before proposing changes.

## Accepted contributions

- Reproducible bug fixes and regressions in shipped functionality.
- Security fixes and safe handling of privileged operations, tokens, filesystems and user data.
- Compatibility corrections for the declared Arch Linux + Hyprland target.
- CI, test and release reliability improvements.
- Documentation and troubleshooting corrections.

New features, redesigns, additional applications, new platforms and broad refactors are frozen until the owner explicitly exits maintenance mode.

## Required engineering rules

1. Create a reviewable branch and do not force-push or rewrite `main`.
2. Keep changes small and limited to the reported maintenance problem.
3. Run the complete portable validation and relevant focused tests before proposing a change.
4. Keep package lists in `manifests/`; do not scatter package names through shell scripts.
5. Keep host discovery read-only. Test potentially destructive paths only with synthetic data and disposable temporary directories; never target workstation disks or protected paths.
6. Update documentation and tests with every behavior change.
7. Never run fork pull-request code or otherwise untrusted code on the self-hosted workstation runner. Physical CI is restricted to trusted `main` pushes and manual runs.
8. Pin GitHub Actions to full commit SHAs and use least-privilege workflow permissions.

The physical Arch workstation is the live integration target. Portable CI is necessary but cannot prove visible rendering, audio routing or hardware compatibility.

The root `VERSION` file is authoritative. Every public tag must match it, use the `v` prefix, and point to the exact commit that passed both Portable Arch CI and Physical Arch Desktop CI.

See [Security Policy](SECURITY.md), [Quality Assurance](docs/quality-assurance.md) and [Repository Governance](docs/repository-governance.md).
