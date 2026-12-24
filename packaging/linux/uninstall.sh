#!/usr/bin/env bash
set -euo pipefail

PREFIX="${PREFIX:-/opt/lanlauncherng}"
BIN_LINK="${BIN_LINK:-/usr/local/bin/lanlauncherng}"
DESKTOP_FILE="/usr/share/applications/lanlauncherng.desktop"
PIXMAP_ICON="/usr/share/pixmaps/lanlauncherng.png"
DESKTOP_SHORTCUT_NAME="LANLauncherNG.desktop"
ROOT_DESKTOP_FILE="/root/Desktop/$DESKTOP_SHORTCUT_NAME"

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run uninstaller as root (sudo)." >&2
  exit 1
fi

# Only an install folder is removed: PREFIX comes from the environment.
PREFIX="$(realpath -m -- "$PREFIX")"
case "$PREFIX" in
  /|/bin|/boot|/dev|/etc|/home|/lib|/lib64|/opt|/proc|/root|/sbin|/srv|/sys|/tmp|/usr|/usr/local|/var)
    echo "Refusing to remove $PREFIX." >&2
    exit 1
    ;;
esac
if [[ -e "$PREFIX" && ! -e "$PREFIX/run.sh" ]]; then
  echo "$PREFIX is not a LANLauncherNG folder (no run.sh)." >&2
  exit 1
fi

# The headless service and its update units would otherwise keep running against the removed folder.
if [[ -e /etc/systemd/system/llng-headless.service ]] && command -v systemctl >/dev/null 2>&1; then
  if grep -qF "$PREFIX/" /etc/systemd/system/llng-headless.service; then
    for unit in llng-headless-update.path llng-headless-update.service llng-headless.service; do
      systemctl disable --now "$unit" >/dev/null 2>&1 || true
      rm -f "/etc/systemd/system/$unit"
    done
    systemctl daemon-reload || true
  fi
fi

rm -f "$BIN_LINK"
rm -f "$DESKTOP_FILE"
rm -f "$PIXMAP_ICON"
rm -f "$ROOT_DESKTOP_FILE"
if [[ -n "${SUDO_USER:-}" && "$SUDO_USER" != "root" ]]; then
  SUDO_HOME="$(getent passwd "$SUDO_USER" | cut -d: -f6 || true)"
  if [[ -n "$SUDO_HOME" ]]; then
    rm -f "$SUDO_HOME/Desktop/$DESKTOP_SHORTCUT_NAME"
  fi
fi
# Remove the ports the installer opened (LLNG-355).
LLNG_FIREWALL_PORTS=("28384/udp" "28385/tcp" "4433/udp" "28386/udp" "28387/tcp")
if [[ "${LLNG_SKIP_FIREWALL:-0}" != "1" ]]; then
  if command -v firewall-cmd >/dev/null 2>&1 && [[ "$(firewall-cmd --state 2>/dev/null || true)" == "running" ]]; then
    for port in "${LLNG_FIREWALL_PORTS[@]}"; do
      firewall-cmd --permanent --remove-port="$port" >/dev/null 2>&1 || true
    done
    firewall-cmd --reload >/dev/null 2>&1 || true
  elif command -v ufw >/dev/null 2>&1; then
    for port in "${LLNG_FIREWALL_PORTS[@]}"; do
      ufw --force delete allow "$port" >/dev/null 2>&1 || true
    done
  fi
fi

rm -rf "$PREFIX"

echo "Removed LANLauncherNG from $PREFIX"
