#!/usr/bin/env bash
# Control script for the LLNG test lab (LLNG-362). Only touches the "llng-lab" Compose
# project, its llng-lab network and llng-lab-* images.
set -euo pipefail

LAB_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$LAB_DIR/../.." && pwd)"
COMPOSE=(docker compose -f "$LAB_DIR/compose.yaml" -p llng-lab)
# DNS server handed to lab VMs by DHCP: the host's first non-loopback resolver.
if [[ -z "${LLNG_LAB_DNS:-}" ]]; then
    for conf in /run/systemd/resolve/resolv.conf /etc/resolv.conf; do
        LLNG_LAB_DNS="$(awk '$1 == "nameserver" && $2 !~ /^127\./ && $2 ~ /^[0-9.]+$/ {print $2; exit}' "$conf" 2>/dev/null || true)"
        [[ -n "$LLNG_LAB_DNS" ]] && break
    done
fi
export LLNG_LAB_DNS
SERVICES=(server client-debian client-ubuntu)

usage() {
    cat <<'TXT'
Usage: tools/lab/lab.sh <command> [args]

  build            Build the Linux installer (dist/linux/installer) and the lab images
  up [--dev]       Start all instances (install mode, or repository sources with --dev)
  reset [--dev]    Throw away all instance state and start clean
  down             Stop and remove the lab containers
  status           Show containers, versions and UI addresses
  logs <service>   Follow the launcher log of one instance
  shell <service>  Open a root shell in one instance
  smoke [--windows]  Reset (install mode), start and run the clean smoke test;
                   --windows also resets the Windows VM and installs the Windows setup

Services: server (UI http://127.0.0.1:18081), client-debian (18082), client-ubuntu (18083)
TXT
}

mode_from_args() {
    if [[ "${1:-}" == "--dev" ]]; then echo dev; else echo install; fi
}

require_installer() {
    if [[ ! -f "$REPO_ROOT/dist/linux/installer/lanlauncherng-installer.tar.gz" ]]; then
        echo "Linux installer missing; run: tools/lab/lab.sh build" >&2
        exit 1
    fi
}

cmd="${1:-}"
shift || true
case "$cmd" in
build)
    (cd "$REPO_ROOT" && ./tools/scripts/build-installer-linux.sh)
    "${COMPOSE[@]}" build
    ;;
up)
    mode="$(mode_from_args "${1:-}")"
    [[ "$mode" == install ]] && require_installer
    LLNG_LAB_MODE="$mode" "${COMPOSE[@]}" up -d --no-build
    ;;
reset)
    mode="$(mode_from_args "${1:-}")"
    [[ "$mode" == install ]] && require_installer
    "${COMPOSE[@]}" down --remove-orphans --timeout 20
    LLNG_LAB_MODE="$mode" "${COMPOSE[@]}" up -d --no-build --force-recreate
    ;;
down)
    "${COMPOSE[@]}" down --remove-orphans --timeout 20
    ;;
status)
    "${COMPOSE[@]}" ps
    for port in 18081 18082 18083; do
        printf '127.0.0.1:%s  ' "$port"
        curl -fsS --max-time 2 "http://127.0.0.1:$port/version" 2>/dev/null || printf 'not reachable'
        echo
    done
    mapfile -t ids < <("${COMPOSE[@]}" ps -q)
    if (( ${#ids[@]} )); then
        docker stats --no-stream --format 'table {{.Name}}\t{{.MemUsage}}\t{{.CPUPerc}}' "${ids[@]}"
    fi
    ;;
logs)
    service="${1:?service name required}"
    "${COMPOSE[@]}" exec "$service" sh -c \
        'tail -n 200 -F /opt/lanlauncherng/data/logs/log.txt /llng/data/logs/log.txt 2>/dev/null'
    ;;
shell)
    service="${1:?service name required}"
    "${COMPOSE[@]}" exec "$service" bash
    ;;
smoke)
    require_installer
    "$0" reset
    if [[ " $* " == *" --windows "* ]]; then
        "$LAB_DIR/windows/vm.sh" reset
        "$LAB_DIR/windows/deploy.sh"
        "$LAB_DIR/windows/vm.sh" tunnel
    fi
    python3 "$LAB_DIR/smoke.py" "$@"
    ;;
*)
    usage
    [[ -z "$cmd" ]] && exit 0 || exit 2
    ;;
esac
