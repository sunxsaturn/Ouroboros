# Supported Installation

## The one default command

On the target Arch Linux installation, open a terminal as your normal desktop user (not root) and run this exact command:

```bash
curl -fsSL https://raw.githubusercontent.com/sunxsaturn/arch-hyprland-desktop/install/bootstrap.sh | bash
```

This is the canonical installation entry point. Do not substitute an older direct-clone command, reuse a previous checkout, or start a branch-local `install.sh` manually.

## Required starting state

- Arch Linux is already installed and connected to the network.
- `curl` is available.
- The normal desktop account `sunxsaturn` already exists, has a home directory under `/home`, and has working `sudo` access.
- Run the command as your normal desktop user from an interactive terminal. Do not use `sudo` before the command and do not switch to a root shell.
- The account must have working `sudo` access so the bootstrap can request authorization for system-level package operations.

The bootstrap installs the small official-repository prerequisites `git` and `python`. It does not run `pacman -Sy`; the full installer performs the supported system-upgrade transaction.

## What the command does

1. Checks that it is running as a normal user on Arch Linux, that the interactive terminal is available, and that the user's home directory is writable.
2. Requests `sudo` authorization, then installs `git` and `python` from the configured official Arch repositories.
3. Creates a brand-new, uniquely named checkout under the current user's home directory. It never reuses, validates, deletes, or overwrites an older installer directory. Existing folders—including the former `arch-hyprland-desktop-bootstrap` path—are left alone.
4. Clones the pinned installer source branch `m1/native-first-acceptance-alpha.60-stack` (version `0.1.0-alpha.61`) into a checkout owned by the current user and checks that the required installer files exist.
5. Starts `install.sh --apply` directly as the current normal user, with no root shell or `runuser` step. The bootstrap explicitly connects the installer's standard input to `/dev/tty`, so its confirmation prompt still works even though the bootstrap itself was started through a `curl | bash` pipeline. The installer uses `sudo` only where privileged system changes are required.
6. The installer performs application and system preflight before system changes. The application list shown during this phase is a readiness report—not proof that installation has finished.
7. At `Continue? [y/N]`, enter `y` to start the complete fixed workstation transaction. There is one application set; all declared applications are selected automatically. There is no profile or optional-app selection.
8. The transaction records a private pre-change package inventory and phase journal, upgrades Arch, installs the base and complete application set, configures Wake-on-LAN and core services, processes only explicitly allowlisted data disks, and deploys the Hyprland Lua configuration as its final stage.

## Fixed application and package policy

Every normal installation selects the complete 15-application set. Official Arch packages are preferred; Flathub is used only for the explicitly declared fallback apps. AUR packages, AUR helpers, PKGBUILDs, and third-party native package repositories are not used. There are no selectable profiles or optional application groups.

## Safety boundaries

- The installer does not partition or format disks.
- It does not guess mount points for unknown disks; only an explicit machine-local allowlist may be used.
- It never accesses or modifies `/mnt/storage`.
- The Hyprland user configuration is deployed last, with its transactional backup/rollback handling.
- No automatic reboot is performed.

## Troubleshooting decisions captured from real installation attempts

**An old checkout directory already exists.** Do not delete it. The bootstrap now uses `mktemp` to create a unique new checkout every time, rather than refusing because a legacy directory is present.

**The installer prints a list of applications.** That is the preflight report. The apply stage has not started yet. Continue only when the separate `Continue? [y/N]` prompt appears; enter `y` to begin the complete transaction.

**The confirmation prompt does not appear or cannot read input.** Run the exact command from an interactive terminal as your normal user. The bootstrap passes `/dev/tty` into the installer so a piped bootstrap does not consume the installer's answer.

**A preflight check fails.** The transaction stops before its system-change stages. Keep the printed checkout path; do not delete it or replace it with a different branch.

**A later transaction stage fails.** Keep both the checkout and the private transaction journal. Do not repeatedly rerun installation or manually undo package/service changes; use the recorded stage and error to determine the recovery action.

**A download or clone fails.** Existing project directories are not changed. The newly created checkout, if any, is retained for diagnosis.

## After installation

The installer prints its result and preserved checkout path. Review any failure message before taking further action. When installation completes, reboot when convenient to start the configured graphical session; the installer never reboots automatically.
