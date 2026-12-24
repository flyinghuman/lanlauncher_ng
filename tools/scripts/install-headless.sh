#!/usr/bin/env bash
# Installs LLNG Headless as a systemd service (LLNG-511): the LAN party server without a window starts at boot.
#   sudo install-headless.sh --library /srv/lan [--nickname "LAN Box"] [--user llng] [--prefix /opt/lanlauncherng] [--open-pairing]
#   install-headless.sh --library /srv/lan --print-unit      (show the unit, install nothing)
#   sudo install-headless.sh --uninstall
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${PREFIX:-/opt/lanlauncherng}"
SERVICE_USER="llng"
LIBRARY=""
NICKNAME=""
PRINT_ONLY=0
OPEN_PAIRING=0
UNINSTALL=0
UNIT_PATH="/etc/systemd/system/llng-headless.service"

usage() { sed -n '2,6p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --library) LIBRARY="${2:-}"; shift 2 ;;
    --nickname) NICKNAME="${2:-}"; shift 2 ;;
    --user) SERVICE_USER="${2:-}"; shift 2 ;;
    --prefix) PREFIX="${2:-}"; shift 2 ;;
    --print-unit) PRINT_ONLY=1; shift ;;
    --open-pairing) OPEN_PAIRING=1; shift ;;
    --uninstall) UNINSTALL=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

render_unit() {
  # Values are checked first: they end up in a unit file that runs as a service user.
  for value in "$LIBRARY" "$NICKNAME" "$SERVICE_USER" "$PREFIX"; do
    if [[ "$value" == *$'\n'* || "$value" == *'"'* || "$value" == *'|'* || "$value" == *'&'* || "$value" == *'\'* ]]; then
      echo "Invalid character in an option value." >&2
      exit 2
    fi
  done
  sed -e "s|@USER@|$SERVICE_USER|g" -e "s|@PREFIX@|$PREFIX|g" \
      -e "s|@LIBRARY@|$LIBRARY|g" -e "s|@NICKNAME@|$NICKNAME|g" \
      "$HERE/llng-headless.service.in"
}

if [[ "$UNINSTALL" == 1 ]]; then
  [[ "$(id -u)" -eq 0 ]] || { echo "Run as root (sudo)." >&2; exit 1; }
  systemctl disable --now llng-headless.service 2>/dev/null || true
  rm -f "$UNIT_PATH"
  systemctl daemon-reload
  echo "LLNG Headless removed. Data and the service user were kept."
  exit 0
fi

[[ -n "$LIBRARY" ]] || { echo "--library <folder> is required." >&2; usage >&2; exit 2; }
if [[ "$PRINT_ONLY" == 1 ]]; then
  render_unit
  exit 0
fi

[[ "$(id -u)" -eq 0 ]] || { echo "Run as root (sudo)." >&2; exit 1; }
[[ -x "$PREFIX/run.sh" ]] || { echo "LLNG is not installed in $PREFIX (run.sh missing)." >&2; exit 1; }
mkdir -p "$LIBRARY"
# The update package brings no Python environment; LLNG needs only the standard library.
if [[ ! -x "$PREFIX/.venv-runtime-lin/bin/python" ]]; then
  command -v python3 >/dev/null 2>&1 || { echo "python3 is required." >&2; exit 1; }
  python3 -m venv --without-pip --copies "$PREFIX/.venv-runtime-lin"
fi
# Program files must not be writable for everybody, however the package was unpacked.
chmod -R go-w "$PREFIX"
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --home-dir "$PREFIX/data" --no-create-home --shell /usr/sbin/nologin "$SERVICE_USER"
fi
# Clients that find only this server may connect without the approval code (LLNG-514).
if [[ "$OPEN_PAIRING" == 1 ]]; then
  mkdir -p "$PREFIX/data/lan"
  printf '{"open":true}' > "$PREFIX/data/lan/open-pairing.json"
fi
# The service writes its database, settings and state here, and the games into the library.
for dir in "$PREFIX/data" "$PREFIX/config" "$LIBRARY"; do
  mkdir -p "$dir"
  chown -R "$SERVICE_USER": "$dir"
done

render_unit > "$UNIT_PATH"
chmod 0644 "$UNIT_PATH"
systemctl daemon-reload
systemctl enable --now llng-headless.service

STATE="$PREFIX/data/lan/headless"
echo "LLNG Headless is running."
echo "Approval code for clients:  journalctl -u llng-headless | grep headless_server_code"
echo "                            (or: sudo cat $STATE/server-code.txt)"
echo "Admin start password:       sudo cat $STATE/admin-password.txt"
echo "Ports to open for the LAN:  28384/udp 28385/tcp 4433/udp 28386/udp 28387/tcp (big screen view)"
