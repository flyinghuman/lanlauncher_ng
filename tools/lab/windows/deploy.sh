#!/usr/bin/env bash
# Installs an LLNG Windows setup into the lab VM like a player would (LLNG-362): silent
# Inno Setup run with the desktop icon and Dokan driver tasks, then LLNG starts in the
# interactive session of the auto-logged-on account "player".
set -euo pipefail

LAB_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$LAB_DIR/../../.." && pwd)"
SETUP="${1:-$REPO_ROOT/dist/windows/installer/lanlauncherng-setup-$(tr -d '[:space:]' < "$REPO_ROOT/VERSION").exe}"
# shellcheck source=profile.sh
source "$LAB_DIR/profile.sh"
SSH_OPTS=(-i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=5)

[[ -f "$SETUP" ]] || { echo "Windows setup missing: $SETUP" >&2; exit 1; }
echo "Deploying $(basename "$SETUP") to $ADDRESS"
scp "${SSH_OPTS[@]}" "$SETUP" "player@$ADDRESS:llng-setup.exe"
scp "${SSH_OPTS[@]}" "$LAB_DIR/install-llng.ps1" "player@$ADDRESS:install-llng.ps1"
# Windows OpenSSH does not pass a script on stdin reliably; run it as a file.
ssh "${SSH_OPTS[@]}" "player@$ADDRESS" 'powershell -NoProfile -ExecutionPolicy Bypass -File "$HOME\install-llng.ps1"'
