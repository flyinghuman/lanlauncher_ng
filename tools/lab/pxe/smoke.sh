#!/usr/bin/env bash
# PXE boot test of the lab (ADR-0008, LLNG-507): boots a VM over the network from the real netboot service, once with BIOS
# and once with UEFI firmware, and checks what the netboot image promises:
#   1. the VM gets its boot loader (proxyDHCP beside the lab DHCP, or full DHCP with --full-dhcp) and boots the image;
#   2. the local disk is mounted and the LAN folder is found and set as the library of LLNG;
#   3. a file written in the guest is still there after a restart, and the image is not downloaded a second time.
#
#   tools/lab/pxe/smoke.sh [--image <folder>] [--firmware bios|uefi|both] [--full-dhcp] [--dirty]
set -euo pipefail

HERE="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../../.." && pwd)"
COMPOSE=(docker compose -f "$REPO/tools/lab/compose.yaml" -p llng-lab)
IMAGE=""
FIRMWARES=(bios uefi)
MODE=proxy
DIRTY=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --image) IMAGE="$2"; shift 2 ;;
        --firmware) if [[ "$2" == both ]]; then FIRMWARES=(bios uefi); else FIRMWARES=("$2"); fi; shift 2 ;;
        --full-dhcp) MODE=full; shift ;;
        --dirty) DIRTY=--dirty; shift ;;
        *) echo "unknown option $1" >&2; exit 2 ;;
    esac
done
[[ -n "$IMAGE" ]] || IMAGE="$(ls -dt "$REPO"/dist/netboot/*/ 2>/dev/null | head -1)"
[[ -f "$IMAGE/netboot.json" ]] || { echo "no netboot image in '$IMAGE' (tools/netboot/build.sh)" >&2; exit 1; }
STATUS_DIR="$(mktemp -d)"
chmod 0777 "$STATUS_DIR"
export LLNG_LAB_PXE_IMAGE="$IMAGE" LLNG_LAB_PXE_MODE="$MODE" LLNG_LAB_PXE_STATUS="$STATUS_DIR"
export LLNG_LAB_DNS="${LLNG_LAB_DNS:-10.77.0.1}"

failures=0
check() {
    local name="$1"; shift
    if "$@"; then echo "  ok   $name"; else echo "  FAIL $name"; failures=$((failures + 1)); fi
}
vm() { LLNG_LAB_PXE_FIRMWARE="$FW" "$HERE/vm.sh" "$@"; }
served() { python3 -c "import json,sys; d=json.load(open('$STATUS_DIR/netboot-status.json')); print(json.dumps(d['clients']))" 2>/dev/null || echo '[]'; }
rootfs_requests() { grep -c "rootfs.sfs" "$STATUS_DIR/http-requests.log" 2>/dev/null || true; }

wait_agent() {
    local limit="$1"
    for _ in $(seq 1 "$limit"); do
        if vm status 2>/dev/null | grep -q "agent: answers"; then return 0; fi
        sleep 5
    done
    return 1
}

cleanup() {
    for fw in bios uefi; do LLNG_LAB_PXE_FIRMWARE="$fw" "$HERE/vm.sh" stop >/dev/null 2>&1 || true; done
    "${COMPOSE[@]}" --profile pxe rm -sf netboot >/dev/null 2>&1 || true
    rm -rf "$STATUS_DIR"
}
trap cleanup EXIT

echo "== lab network, DHCP and netboot server ($MODE)"
if [[ "$MODE" == full ]]; then
    # The lab DHCP is still running: the netboot server must refuse to start its own DHCP beside it.
    "${COMPOSE[@]}" up -d dhcp >/dev/null
    "${COMPOSE[@]}" --profile pxe up -d --force-recreate netboot >/dev/null 2>&1 || true
    sleep 14
    check "a second DHCP server on the network is detected" bash -c "${COMPOSE[*]} --profile pxe logs netboot 2>&1 | grep -q netboot_dhcp_conflict"
    "${COMPOSE[@]}" --profile pxe rm -sf netboot >/dev/null 2>&1 || true
    "${COMPOSE[@]}" stop dhcp >/dev/null 2>&1 || true
    "${COMPOSE[@]}" up -d --no-deps dhcp >/dev/null 2>&1 && "${COMPOSE[@]}" stop dhcp >/dev/null
else
    "${COMPOSE[@]}" up -d dhcp >/dev/null
fi
"${COMPOSE[@]}" --profile pxe up -d --force-recreate netboot >/dev/null
for _ in $(seq 1 30); do
    [[ -s "$STATUS_DIR/netboot-status.json" ]] && break
    sleep 1
done
python3 -c "import json; d=json.load(open('$STATUS_DIR/netboot-status.json')); assert d['running'], d['error']" || { "${COMPOSE[@]}" logs netboot | tail -20; exit 1; }

for FW in "${FIRMWARES[@]}"; do
    echo "== $FW boot"
    vm reset $DIRTY
    if ! wait_agent 240; then
        echo "  FAIL the VM did not come up within 20 minutes"
        vm shot "$STATUS_DIR/$FW-fail.png" || true
        cp "$STATUS_DIR/$FW-fail.png" "$REPO/dist/netboot/lab-$FW-fail.png" 2>/dev/null || true
        python3 -c "import json; print(json.load(open('$STATUS_DIR/netboot-status.json'))['dnsmasq_log'])" | tail -15 || true
        failures=$((failures + 1))
        continue
    fi
    check "the netboot server saw the computer" bash -c "[[ \"\$(python3 -c \"import json; print(len(json.load(open('$STATUS_DIR/netboot-status.json'))['clients']))\")\" -ge 1 ]]"
    check "the system runs from the image" vm exec 'grep -q "LLNG_IMAGE=" /etc/llng-netboot.env && findmnt -n / | grep -q overlay'
    check "the local disk is mounted under its label" vm exec 'findmnt -n /run/media/llng/LANDISK >/dev/null'
    if [[ -z "$DIRTY" ]]; then
        check "the LAN folder is found and set as library" vm exec 'grep -q "ng_provider\|LAN" /run/llng-netboot/disks.json && grep -q "\"library_path_initialized\": true" /opt/lanlauncherng/data/settings.json && grep -q "LAN" /opt/lanlauncherng/data/settings.json'
    else
        check "a dirty NTFS volume is only mounted read-only" vm exec 'grep -q ntfs_dirty /run/llng-netboot/disks.json'
    fi
    if [[ -z "$DIRTY" ]]; then
        check "the settings of this computer are kept in a file on the disk" vm exec 'findmnt -n /opt/lanlauncherng/data | grep -q loop'
    else
        check "without a writable disk the image stays in RAM and nothing is saved" vm exec 'grep -q "LLNG_RAM=1" /etc/llng-netboot.env'
        check "the LAN folder is still found on the read-only disk" vm exec 'grep -q "/LAN" /run/llng-netboot/disks.json'
    fi
    if [[ "$MODE" == full ]]; then
        check "the computer got an address from the server and its DNS answers" vm exec 'ip -4 -br a | grep -q "10.77.0.6\|10.77.0.7\|10.77.0.80" && getent hosts llng-server.lan | grep -q 10.77.0.3'
    fi
    check "LLNG answers" vm exec 'for i in $(seq 1 60); do curl -fs http://127.0.0.1:18080/health >/dev/null && exit 0; sleep 3; done; exit 1'
    if [[ -n "$DIRTY" ]]; then vm stop; continue; fi
    vm exec 'echo marker-$$ > /home/player/netboot-marker; sync; cat /home/player/netboot-marker' | tee "$STATUS_DIR/marker" >/dev/null
    before="$(python3 -c "import json; d=json.load(open('$STATUS_DIR/netboot-status.json')); print(sum(1 for c in d['clients'] for f in c['files'] if f=='rootfs.sfs'))")"
    echo "== $FW restart"
    vm exec 'systemctl reboot' >/dev/null 2>&1 || true
    sleep 20
    if ! wait_agent 240; then
        echo "  FAIL the VM did not come back"
        failures=$((failures + 1))
        continue
    fi
    check "the settings are still there after the restart" vm exec "grep -q \"$(cat "$STATUS_DIR/marker")\" /home/player/netboot-marker"
    check "the image is taken from the disk, not downloaded again" vm exec 'grep -q "found on the disk" /run/llng/boot.log'
    vm stop
done

if [[ "$failures" -ne 0 ]]; then
    echo "PXE smoke test: $failures check(s) failed"
    exit 1
fi
echo "PXE smoke test: all checks passed"
