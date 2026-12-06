# Ouroboros maintenance mode

**Effective date:** 2026-12-06  
**Current product version:** `1.5.0`  
**Status:** Owner-authorized, narrowly scoped 1.5.0 original icon and cursor identity; unrelated feature development remains frozen and maintenance mode resumes after publication.

Ouroboros reached its declared complete workstation scope and entered maintenance mode on 2026-12-04. The owner subsequently authorized two narrowly scoped feature exceptions: 1.4.0 desktop scaling with XWayland 1:1 output and retained SDL physical-mode hints, followed by 1.5.0's original Ouroboros Arcana heraldic identity. The 1.5.0 exception is limited to one icon theme and one coordinated Hyprcursor/XCursor theme, with installer integration and documented tests. Saved Hyprland Studio monitor profiles remain authoritative. No other feature development is reopened.

After 1.5.0 is validated and published, the project returns to maintenance mode. Defects, security issues and compatibility regressions remain eligible for work.

## What is frozen

The following work remains out of scope; the current exception is the owner-authorized 1.5.0 visual-identity update stated above:

- Additional desktop features, Settings pages, applications or optional install profiles beyond the explicitly authorized 1.5.0 original theme and cursor update.
- Additional themes or cursors beyond the single owner-approved Ouroboros Arcana identity; unrelated visual redesigns remain frozen.
- New wallpaper discovery/acquisition systems or expanded wallpaper catalogs.
- New distributions, desktop environments or hardware targets.
- Broad dependency migrations, naming migrations or architectural rewrites without a demonstrated maintenance need.
- Changes that expand privileged operations or weaken storage, package-source, runner or recovery boundaries.

Feature requests may be recorded as issues for future consideration, but they are not commitments or a roadmap.

## What is accepted

The following are in scope:

- Reproducible installer failures or missing components on the declared supported target.
- Regressions in already shipped desktop behavior.
- Security fixes and safe handling of credentials, tokens, filesystems and privileged operations.
- Compatibility fixes required by supported Arch packages, Hyprland, Wayland, PipeWire/WirePlumber or other declared dependencies.
- CI, release automation, test reliability and recovery improvements that preserve existing behavior.
- Documentation corrections and clearer troubleshooting guidance.

A change must remain as small as practical. Avoid unrelated cleanup and opportunistic feature additions.

## Supported target and limitations

The supported release target is Arch Linux x86_64 with Hyprland/Wayland on the documented physical workstation profile. Ouroboros is not a general-purpose installer for other distributions or desktop environments.

The product deliberately retains these boundaries:

- The installer does not partition, format, repair, resize or erase disks.
- Data volumes are discovered and mounted only when eligible and supported; disk selection remains a human responsibility.
- The fixed 15-record application set uses official Arch sources or explicitly declared Flathub fallbacks; AUR is forbidden.
- Settings Updates and Control Center are read-only.
- Wallpaper rotation scans a user-selected local folder; it does not acquire images online.
- Wallpaper-derived accents depend on each application honoring supported system-theme interfaces.
- Recovery is scoped to the managed Hyprland Lua configuration, not the complete OS.
- Advanced Hyprland monitor/input editing is not included in the accepted feature set.

See [Product Overview](product-overview.md) and the [full documentation index](README.md) for component-level behavior.

## Required validation for every change

1. **Portable Arch CI must pass.** It validates repository integrity, manifests, source policy, Python compilation, shell syntax, installer dry-runs and the automated test suite.
2. **Physical Arch Desktop CI must pass** for changes that affect the desktop, installation, runtime, hardware integration or release. It executes only on trusted `main` pushes or manual runs, as the normal desktop user inside Hyprland. It must never run untrusted pull-request code.
3. **Fresh-install behavior must be rechecked** after changes to the unified installer, deployment order, package manifests, system services, SDDM, session startup, storage discovery or first-login experience. CI does not substitute for a fresh OS installation when those paths materially change.
4. **Safety boundaries must remain intact.** No CI or installer change may format disks, weaken package provenance, broaden runner privileges or claim broader rollback than tests prove.
5. **Documentation and tests change with behavior.** Release notes must state what changed and what was actually validated.

A failed required check blocks publication. Do not bypass a failed or pending physical check to produce a release.

## Release policy

- `VERSION` is the authoritative source version.
- The public tag uses the `v` prefix, for example `v1.2.3`.
- The matching `docs/releases/<version>.md` file is the release record.
- The release publisher listens for successful Physical Arch Desktop CI completion, then independently verifies a successful Portable Arch CI run for the **same commit SHA** before creating a release.
- Existing release tags are never moved or overwritten by the automation.
- A release is not considered validated merely because one workflow is green.

## Runner and security

The physical runner is a trusted workstation integration runner, not a sandbox. It runs as the desktop user, never as root, and has access to files that user can access. It is restricted to trusted `main` pushes and manual runs; pull requests are validated on disposable CI. Keep `main` owner-controlled and review every workflow change.

Never publish registration tokens, browser device codes, authentication credentials, private logs or unredacted hardware inventories in issues or documentation. Follow the [Security Policy](../SECURITY.md).

## Reporting a problem

Before opening an issue, check:

- [First-session guide](first-session-guide.md)
- [Installation guide](installation.md)
- [Quality-assurance and troubleshooting notes](quality-assurance.md)
- [Storage safety](storage-safety.md)
- [Physical runner guide](qa/physical-runner.md), when the issue concerns CI

Include the Ouroboros version, the exact failing step, a minimal reproduction and sanitized relevant logs. Never attach tokens, passwords, Wi-Fi secrets, serial numbers or unrelated personal data. See [Support](../SUPPORT.md).

## Exit from maintenance mode

Only the project owner can authorize further feature development. The 1.5.0 exception is limited to the owner-approved Ouroboros Arcana icon and cursor themes. The earlier 1.4.0 display-scaling behavior remains part of the released product. After publication, further feature work remains frozen unless the owner explicitly reopens the scope again.
