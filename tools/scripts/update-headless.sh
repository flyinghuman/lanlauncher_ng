#!/usr/bin/env bash
# Updates an installed LLNG Headless server from the library's update channel (LLNG-586).
#   sudo update-headless.sh [--check] [--manifest <update-manifest.json>] [--prefix /opt/lanlauncherng]
set -euo pipefail

# One function, read as a whole: the folder this file lies in is replaced while it runs.
main() {
  local here prefix
  here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  prefix="$(cd "$here/../../.." && pwd)"
  local args=("$@")
  while [[ $# -gt 0 ]]; do
    if [[ "$1" == "--prefix" && $# -gt 1 ]]; then prefix="$2"; shift; fi
    shift
  done
  local python="$prefix/.venv-runtime-lin/bin/python"
  [[ -x "$python" ]] || python="$(command -v python3)"
  cd "$prefix"
  PYTHONPATH="$prefix/app" exec "$python" -B -m src.core.service.headless_update "${args[@]}"
}
main "$@"
