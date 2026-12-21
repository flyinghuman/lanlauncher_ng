#!/usr/bin/env bash
# PXE test VM of the LLNG lab (ADR-0008, LLNG-507): a machine without an operating system that boots over the network,
# once with BIOS and once with UEFI firmware (LLNG_LAB_PXE_FIRMWARE=bios|uefi), run by the system libvirt on the lab
# bridge llnglab0. Its disk is a "Windows data disk": NTFS with a LAN folder (ng_provider). Only the domains
# "llng-lab-pxe-bios" and "llng-lab-pxe-uefi" and files under $LLNG_LAB_STORAGE/pxe are touched.
set -euo pipefail

HERE="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FIRMWARE="${LLNG_LAB_PXE_FIRMWARE:-bios}"
STORAGE="${LLNG_LAB_STORAGE:-$HOME/llng-lab}/pxe"
case "$FIRMWARE" in
bios) DOMAIN=llng-lab-pxe-bios; MAC=52:54:00:77:00:52; ADDRESS=10.77.0.52 ;;
uefi) DOMAIN=llng-lab-pxe-uefi; MAC=52:54:00:77:00:53; ADDRESS=10.77.0.53 ;;
*) echo "LLNG_LAB_PXE_FIRMWARE must be bios or uefi" >&2; exit 2 ;;
esac
DISK="$STORAGE/data-$FIRMWARE.img"
VIRSH=(env LC_ALL=C virsh -c qemu:///system)

usage() {
    cat <<'TXT'
Usage: LLNG_LAB_PXE_FIRMWARE=bios|uefi tools/lab/pxe/vm.sh <command>

  disk     Make a fresh data disk: NTFS, label LANDISK, folder LAN\ng_provider (add --dirty to set the dirty flag)
  reset    New data disk, then boot the VM from the network
  start    Boot the VM with its current disk
  stop     Power the VM off
  status   VM state and whether the guest agent answers
  exec <command>   Run a shell command in the guest through the guest agent and print its output
  shot <file>      Save a screenshot
  destroy  Remove the VM definition and its disk
TXT
}

state() {
    local value
    value="$("${VIRSH[@]}" domstate "$DOMAIN" 2>/dev/null | grep -m1 . || true)"
    echo "${value:-undefined}"
}

grant_traverse() {
    local qemu_user path
    qemu_user="$(awk -F'"' '/^\s*user\s*=/{print $2}' /etc/libvirt/qemu.conf 2>/dev/null)"
    qemu_user="${qemu_user:-libvirt-qemu}"
    path="$STORAGE"
    while [[ "$path" != "/" ]]; do
        if [[ -O "$path" ]] && ! getfacl -p "$path" 2>/dev/null | grep -q "^user:$qemu_user:..x"; then
            setfacl -m "u:$qemu_user:x" "$path"
        fi
        path="$(dirname "$path")"
    done
    setfacl -m "u:$qemu_user:rw" "$DISK"
}

make_disk() {
    mkdir -p "$STORAGE"
    rm -f "$DISK"
    truncate -s 24G "$DISK"
    # The disk is made in a throw-away container: NTFS tools and a FUSE mount, nothing on the host.
    docker run --rm --device /dev/fuse --cap-add SYS_ADMIN --security-opt apparmor:unconfined \
        -v "$STORAGE:/disks" -e "DISK=data-$FIRMWARE.img" -e "DIRTY=${1:-}" debian:bookworm-slim bash -euc '
        apt-get update -qq >/dev/null && apt-get install -y -qq ntfs-3g >/dev/null
        mkntfs -F -Q -f -L LANDISK "/disks/$DISK" >/dev/null
        mkdir -p /mnt/d
        ntfs-3g -o rw,no_detach "/disks/$DISK" /mnt/d &
        mount_pid=$!
        sleep 3
        mkdir -p /mnt/d/LAN/ng_provider /mnt/d/Windows-Stuff
        echo "marker" > /mnt/d/LAN/ng_provider/README.txt
        echo "not a lan folder" > /mnt/d/Windows-Stuff/file.txt
        sync
        umount /mnt/d
        wait "$mount_pid" || true
    '
}

# Sets the dirty flag in the $Volume record of the NTFS volume, as Windows hibernation or fast start leave it.
set_dirty() {
    python3 - "$DISK" <<'PY'
import struct, sys
with open(sys.argv[1], "r+b") as disk:
    boot = disk.read(512)
    bytes_per_sector, sectors_per_cluster = struct.unpack_from("<HB", boot, 0x0B)
    mft_cluster = struct.unpack_from("<Q", boot, 0x30)[0]
    raw = struct.unpack_from("<b", boot, 0x40)[0]
    record_size = raw * sectors_per_cluster * bytes_per_sector if raw > 0 else 1 << -raw
    mirror_cluster = struct.unpack_from("<Q", boot, 0x38)[0]
    # $MFTMirr keeps a copy of the first records and must match, or the volume is refused as damaged.
    for cluster in (mft_cluster, mirror_cluster):
        record = cluster * sectors_per_cluster * bytes_per_sector + 3 * record_size
        disk.seek(record)
        data = bytearray(disk.read(record_size))
        assert data[:4] == b"FILE", "no $Volume record"
        offset = struct.unpack_from("<H", data, 0x14)[0]
        while struct.unpack_from("<I", data, offset)[0] != 0xFFFFFFFF:
            kind, length = struct.unpack_from("<II", data, offset)
            if kind == 0x70:
                content = struct.unpack_from("<H", data, offset + 0x14)[0]
                flags_at = offset + content + 10
                flags = struct.unpack_from("<H", data, flags_at)[0] | 0x0001
                disk.seek(record + flags_at)
                disk.write(struct.pack("<H", flags))
                break
            offset += length
        else:
            raise SystemExit("no volume information attribute")
PY
}

domain_xml() {
    local os_xml
    if [[ "$FIRMWARE" == uefi ]]; then
        os_xml="<os firmware='efi'><type arch='x86_64' machine='q35'>hvm</type><firmware><feature enabled='no' name='secure-boot'/></firmware><boot dev='network'/></os>"
    else
        os_xml="<os><type arch='x86_64' machine='q35'>hvm</type><boot dev='network'/></os>"
    fi
    cat <<XML
<domain type='kvm'>
  <name>$DOMAIN</name>
  <memory unit='GiB'>${LLNG_LAB_PXE_RAM_GIB:-6}</memory>
  <vcpu>${LLNG_LAB_PXE_CPUS:-4}</vcpu>
  $os_xml
  <features><acpi/><apic/></features>
  <cpu mode='host-passthrough' check='none' migratable='off'/>
  <on_poweroff>destroy</on_poweroff>
  <on_reboot>restart</on_reboot>
  <devices>
    <controller type='scsi' model='virtio-scsi'/>
    <disk type='file' device='disk'>
      <driver name='qemu' type='raw' discard='unmap'/>
      <source file='$DISK'/>
      <target dev='sda' bus='scsi'/>
    </disk>
    <interface type='bridge'>
      <source bridge='llnglab0'/>
      <mac address='$MAC'/>
      <model type='virtio'/>
      <rom bar='on'/>
    </interface>
    <channel type='unix'>
      <target type='virtio' name='org.qemu.guest_agent.0'/>
    </channel>
    <graphics type='spice' autoport='yes' listen='127.0.0.1'/>
    <video><model type='virtio'/></video>
    <rng model='virtio'><backend model='random'>/dev/urandom</backend></rng>
  </devices>
</domain>
XML
}

define() {
    local xml
    if [[ "$(state)" != "undefined" ]]; then
        "${VIRSH[@]}" destroy "$DOMAIN" >/dev/null 2>&1 || true
        "${VIRSH[@]}" undefine --nvram "$DOMAIN" >/dev/null
    fi
    xml="$(mktemp)"
    domain_xml > "$xml"
    "${VIRSH[@]}" define "$xml" >/dev/null
    rm -f "$xml"
}

guest_exec() {
    local pid out status
    pid="$("${VIRSH[@]}" qemu-agent-command "$DOMAIN" "$(python3 - "$1" <<'PY'
import json, sys
print(json.dumps({"execute": "guest-exec", "arguments": {"path": "/bin/sh", "arg": ["-c", sys.argv[1]], "capture-output": True}}))
PY
)" | python3 -c 'import json,sys; print(json.load(sys.stdin)["return"]["pid"])')"
    for _ in $(seq 1 120); do
        out="$("${VIRSH[@]}" qemu-agent-command "$DOMAIN" "{\"execute\":\"guest-exec-status\",\"arguments\":{\"pid\":$pid}}")"
        status="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["return"]["exited"])' <<<"$out")"
        if [[ "$status" == "True" ]]; then
            OUT="$out" python3 - <<'PY'
import base64, json, os, sys
data = json.loads(os.environ["OUT"])["return"]
for key in ("out-data", "err-data"):
    if data.get(key):
        sys.stdout.write(base64.b64decode(data[key]).decode("utf-8", "replace"))
sys.exit(int(data.get("exitcode", 0)))
PY
            return $?
        fi
        sleep 1
    done
    return 124
}

cmd="${1:-}"
shift || true
case "$cmd" in
disk) make_disk "${1:-}"; [[ "${1:-}" == --dirty ]] && set_dirty ;;
reset)
    "${VIRSH[@]}" destroy "$DOMAIN" >/dev/null 2>&1 || true
    make_disk "${1:-}"
    [[ "${1:-}" == --dirty ]] && set_dirty
    grant_traverse
    define
    "${VIRSH[@]}" start "$DOMAIN" >/dev/null
    ;;
start)
    [[ -f "$DISK" ]] || { echo "no disk; run reset first" >&2; exit 1; }
    grant_traverse
    [[ "$(state)" == running ]] || { define; "${VIRSH[@]}" start "$DOMAIN" >/dev/null; }
    ;;
stop) "${VIRSH[@]}" destroy "$DOMAIN" >/dev/null 2>&1 || true ;;
status)
    echo "VM: $(state)"
    if "${VIRSH[@]}" qemu-agent-command "$DOMAIN" '{"execute":"guest-ping"}' >/dev/null 2>&1; then echo "agent: answers"; else echo "agent: no answer"; fi
    ;;
exec) guest_exec "$1" ;;
shot) "${VIRSH[@]}" screenshot "$DOMAIN" "$1" >/dev/null ;;
destroy)
    "${VIRSH[@]}" destroy "$DOMAIN" >/dev/null 2>&1 || true
    [[ "$(state)" == undefined ]] || "${VIRSH[@]}" undefine --nvram "$DOMAIN" >/dev/null
    rm -f "$DISK"
    ;;
*) usage; exit 2 ;;
esac
