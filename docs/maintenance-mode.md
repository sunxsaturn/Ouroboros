# Ouroboros maintenance mode

**Effective date:** 2026-12-04  
**Current product version:** `1.2.2`  
**Status:** Maintenance mode — feature development is frozen.

Ouroboros has reached its declared complete workstation scope. The owner has confirmed that a fresh Arch installation deploys the complete feature set out of the box, and the corresponding Portable Arch CI and Physical Arch Desktop CI runs passed for the validated source revision.

Maintenance mode preserves that result. The owner has explicitly approved one narrowly scoped exception on 2026-12-05: adding the Image Viewer integration described in this change. This does not reopen feature development or authorize further application additions. It is not an abandonment notice: defects, security issues and compatibility regressions remain eligible for work. There is no promised date for resuming feature development.

## What is frozen

The following work is out of scope while maintenance mode remains active, apart from the single Image Viewer exception stated above:

- New desktop features, Settings pages, applications or optional install profiles.
- New themes, visual redesigns or broad appearance changes.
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
- The fixed 16-record application set uses official Arch sources or explicitly declared Flathub fallbacks; AUR is forbidden.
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
- The public tag uses the `v` prefix, for example `v1.2.2`.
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

Only the project owner can reopen feature development. The Image Viewer change is the sole explicit one-time exception and does not alter this rule. Any broader reopening must be stated in the project status, documentation and release planning. Until then, the default response to a new feature request is to preserve it for later rather than expanding the maintained product.
