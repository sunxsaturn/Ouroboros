# Physical Arch runner

Ouroboros uses two distinct validation environments:

- **Portable Arch CI:** GitHub-hosted disposable Arch container; runs for every pull request and push to `main`.
- **Physical Arch CI:** the owner's Arch desktop, using a repository self-hosted runner labelled `arch-desktop` and `wayland`.

## Security boundary

The physical runner is persistent and executes workflow code as the normal desktop user. It can read and modify files that this account can access. Therefore:

- Physical CI runs only for commits pushed to `main`, or a manual dispatch against `main`.
- Pull requests never run on this machine. Pull requests are covered by Portable Arch CI.
- The runner is never configured as root and no workflow step uses `sudo`.
- The runner starts only inside the graphical Hyprland session and stops with that session.
- The runner setup downloads the official GitHub Actions runner release, reads the SHA-256 digest from the release asset metadata (with a strict release-note fallback for older records), and verifies it before extraction. Runner naming uses the shell's hostname value or `/etc/hostname`; the optional `hostname` executable is not required.
- The registration token is short-lived and held only in the setup process; it is not written to disk or printed.
- Network requests and authentication have explicit time limits. Setup prints each stage, shows archive download progress, and reports the stage that timed out.
- The service runs under the desktop user's systemd user manager with a private umask, no-new-privileges, no capabilities, no SUID/SGID execution, restricted namespaces, and native-only syscall architecture. Setup verifies the user session target and confirms the runner service is enabled and active before reporting success.

This is a deliberate tradeoff: the physical job can inspect the real display, Waybar, PipeWire/WirePlumber and wallpaper daemon, but it is not an isolated sandbox. Keep the main branch under owner control and do not merge unreviewed workflow changes.

## Register the desktop

Run this from a terminal **inside the Ouroboros Hyprland session** as the normal desktop user. Do not prefix it with `sudo`:

```bash
curl --fail --location --show-error --connect-timeout 10 --max-time 60 https://raw.githubusercontent.com/sunxsaturn/ouroboros/main/scripts/runner/setup-arch-runner.sh | bash
```

The setup keeps Bash's standard input attached to the streamed installer source. It redirects `/dev/tty` only for the individual interactive `sudo pacman` and GitHub browser-authentication commands; it must never use a global `exec </dev/tty`, which would stop a `curl | bash` script from reading its remaining instructions.

The setup:

1. Checks Arch Linux, x86_64 and the live Hyprland session.
2. Installs the official Arch `github-cli` package only if `gh` is missing.
3. Authenticates GitHub CLI through the browser if needed and requires the `sunxsaturn` account. The one-time code and URL are printed; complete that browser step when prompted.
4. Downloads the current official Linux x64 runner and verifies its release-published SHA-256 checksum.
5. Authenticates in a temporary private GitHub CLI profile, requests an ephemeral repository registration token without printing or saving it, then deletes that temporary profile before the runner starts.
6. Registers labels `arch-desktop,archlinux,wayland` and installs a user-level systemd service.
7. Enables the runner only for `graphical-session.target`.

GitHub API and service-manager operations have bounded waits. Browser authentication is allowed up to four minutes. The runner archive download has a visible progress bar and a fixed retry/time budget. When a stage times out, setup names the failed stage and exits instead of waiting forever.

The GitHub login needs repository Administration access to register a runner. The CLI login is interactive and may ask you to authorize it in your browser.

## Verify and operate

Check service state:

```bash
systemctl --user status ouroboros-github-runner.service
```

Follow runner logs:

```bash
journalctl --user -u ouroboros-github-runner.service -f
```

The runner is expected to appear under **Repository Settings → Actions → Runners** with both `arch-desktop` and `wayland` labels. Physical CI will consume queued main-branch jobs when the runner is online. A manual run is available from **Actions → Physical Arch Desktop CI → Run workflow**, with `main` selected.

The runtime acceptance is read-only. It checks that the job is an unprivileged Arch x86_64 process inside Hyprland, that graphical-session.target and supervised Waybar are active, that Hyprland sees a monitor, that PipeWire and WirePlumber respond, that Waybar files are valid, and that the managed Zsh setup exists. It checks an active wallpaper rotation without changing its selection. Monitor mode verification uses `monitor_auto.py --check`, which does not change display settings.

## Important limitations

A successful physical CI run is evidence about the workstation at that moment. It is not a guarantee that future package updates, display drivers, monitor firmware, storage availability or external application services cannot fail. The runner does not format, mount, repair or write to disks as part of physical acceptance.
