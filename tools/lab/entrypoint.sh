#!/bin/sh
# Starts one LLNG instance inside a lab container (LLNG-362).
#   install: installs /dist/lanlauncherng-installer.tar.gz once per container, like a
#            fresh machine, and runs the installed launcher as the unprivileged user.
#   dev:     runs the bind-mounted repository sources (/src) with container-local data.
set -eu

MODE="${LLNG_LAB_MODE:-install}"
PLAYER=player

# The launcher API only answers loopback clients. socat forwards the published lab port
# to it from inside the container, so the host reaches the UI without weakening that check.
forward_ui_port() {
    socat TCP-LISTEN:18090,fork,reuseaddr TCP:127.0.0.1:18080 &
}

# More detailed logs for debugging.
lab_config() {
    python3 - "$1" <<'PY'
import json, sys
path = sys.argv[1]
with open(path, encoding="utf-8") as handle:
    config = json.load(handle)
config["log_level"] = "INFO"
with open(path, "w", encoding="utf-8") as handle:
    json.dump(config, handle, indent=2)
PY
}

case "$MODE" in
install)
    ROOT=/opt/lanlauncherng
    if [ ! -x "$ROOT/run.sh" ]; then
        archive=/dist/lanlauncherng-installer.tar.gz
        [ -f "$archive" ] || { echo "missing $archive (run: tools/lab/lab.sh build)" >&2; exit 1; }
        work=$(mktemp -d)
        tar -C "$work" -xzf "$archive"
        # install.sh runs as root and hands data/ and config/ to SUDO_USER.
        SUDO_USER="$PLAYER" LLNG_SKIP_FIREWALL=1 "$work/lanlauncherng-installer/install.sh"
        rm -rf "$work"
        lab_config "$ROOT/config/core.json"
    fi
    cd "$ROOT"
    forward_ui_port
    export LLNG_NO_BROWSER=1
    exec runuser -u "$PLAYER" -- ./run.sh
    ;;
dev)
    ROOT=/llng
    mkdir -p "$ROOT/data" "$ROOT/config"
    ln -sfn /src "$ROOT/app"
    ln -sfn /src/vendor "$ROOT/vendor"
    ln -sfn /src/scripts "$ROOT/scripts"
    # Config is copied from the sources on each start; runtime state stays in data/.
    cp -r /src/config/. "$ROOT/config/"
    # Same core.json as the Linux package (taken from its heredoc in package-linux.sh).
    sed -n "/<<'JSON'/,/^JSON\$/p" /src/packaging/linux/package-linux.sh | sed '1d;$d' > "$ROOT/config/core.json"
    lab_config "$ROOT/config/core.json"
    chown -R "$PLAYER:$PLAYER" "$ROOT/data" "$ROOT/config"
    cd "$ROOT"
    forward_ui_port
    export LLNG_NO_BROWSER=1 PYTHONPATH=app PYTHONDONTWRITEBYTECODE=1
    exec runuser -u "$PLAYER" -- python3 -m src.core.main --config config/core.json
    ;;
*)
    echo "unknown LLNG_LAB_MODE: $MODE" >&2
    exit 2
    ;;
esac
