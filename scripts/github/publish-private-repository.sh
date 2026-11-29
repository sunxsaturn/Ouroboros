#!/usr/bin/env bash
# Publish this scaffold as a NEW private repository; never overwrite an existing repo.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
REPO_NAME="${PROJECT_REPOSITORY_NAME:-arch-hyprland-desktop}"
DESCRIPTION="A reliability-first Arch Linux + Hyprland desktop project"

for tool in git gh; do
    if ! command -v "$tool" >/dev/null 2>&1; then echo "Required command not found: $tool" >&2; exit 2; fi
done
if ! gh auth status >/dev/null 2>&1; then
    echo 'GitHub CLI is not authenticated. Run: gh auth login' >&2
    exit 2
fi
OWNER="$(gh api user --jq .login)"
FULL_NAME="$OWNER/$REPO_NAME"
if gh repo view "$FULL_NAME" >/dev/null 2>&1; then
    echo "Refusing: $FULL_NAME already exists. Nothing was changed." >&2
    exit 3
fi
if [[ -d "$ROOT/.git" ]]; then
    if git -C "$ROOT" remote -v | grep -q .; then
        echo 'Refusing: this folder already has a Git remote. No push attempted.' >&2
        exit 3
    fi
else
    git -C "$ROOT" init --initial-branch=main
fi

if ! git -C "$ROOT" config user.name >/dev/null; then git -C "$ROOT" config user.name "$OWNER"; fi
if ! git -C "$ROOT" config user.email >/dev/null; then
    USER_EMAIL="$(gh api user --jq '"\(.id)+\(.login)@users.noreply.github.com"')"
    git -C "$ROOT" config user.email "$USER_EMAIL"
fi
git -C "$ROOT" add -A
if git -C "$ROOT" diff --cached --quiet; then echo 'No staged project files to publish.' >&2; exit 3; fi

printf 'About to create a NEW private repository: %s\n' "$FULL_NAME"
printf 'The script will make one initial commit and push main. Existing repositories are never changed.\n'
read -r -p "Type CREATE $FULL_NAME to proceed: " CONFIRM
if [[ "$CONFIRM" != "CREATE $FULL_NAME" ]]; then echo 'Cancelled. No repository was created.'; exit 0; fi

git -C "$ROOT" commit -m 'chore: establish reliability-first desktop foundation'
gh repo create "$FULL_NAME" --private --source "$ROOT" --remote origin --push --description "$DESCRIPTION"
printf '\nCreated and pushed: https://github.com/%s\n' "$FULL_NAME"
