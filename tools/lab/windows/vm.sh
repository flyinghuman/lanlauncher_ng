#!/usr/bin/env bash
# Windows client VM of the LLNG test lab (LLNG-362), run by the system libvirt on the
# lab bridge llnglab0. Every "reset" starts from base.qcow2 with a fresh throw-away
# overlay, so each run is a clean machine. Only the domain "llng-lab-win" (or "llng-lab-win10"
# with LLNG_LAB_WINDOWS=win10) and files under $LLNG_LAB_STORAGE/windows are touched; the productive WinBoat instance stays untouched.
set -euo pipefail

# shellcheck source=profile.sh
source "$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)/profile.sh"
TUNNEL_PORT=18084
[[ "$LLNG_LAB_WINDOWS" == win10 ]] && TUNNEL_PORT=18085
# LC_ALL=C: domstate must be compared in English, not in the user locale.
VIRSH=(env LC_ALL=C virsh -c qemu:///system)
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR
     -o ConnectTimeout=5 "player@$ADDRESS")

usage() {
    cat <<'TXT'
Usage: tools/lab/windows/vm.sh <command>

  reset    Discard the VM state and boot a clean copy of the base image
  start    Boot the VM with its current state
  stop     Shut the VM down (forced after 60 s)
  status   Show VM state and whether SSH answers
  wait     Wait until SSH answers
  ssh      Open PowerShell on the VM (or run the given command)
  tunnel   Forward the VM's launcher UI to http://127.0.0.1:18084, win10: 18085 (background SSH)
  console  Open the VM screen in virt-manager
  webview2        Report whether the WebView2 runtime is installed in the running VM
  webview2-image  Make base-webview2.qcow2: plain base + Evergreen WebView2 runtime (needs
                  internet in the VM); use it with LLNG_LAB_BASE=webview2
  destroy  Stop the VM and remove its definition and overlay (base image stays)

Environment: LLNG_LAB_WINDOWS=win11 (default) or win10 selects the VM, LLNG_LAB_BASE=plain
(default) or webview2 the base image (see profile.sh).

Requires: qemu-desktop, edk2-ovmf, libvirt; base image from build-base.sh;
the lab network (tools/lab/lab.sh up) for DHCP on llnglab0.
TXT
}

require_base() {
    [[ -f "$BASE" ]] || { echo "Base image missing; run tools/lab/windows/build-base.sh (LLNG_LAB_WINDOWS=$LLNG_LAB_WINDOWS)" >&2; exit 1; }
    ip link show llnglab0 >/dev/null 2>&1 || { echo "Lab network missing; run tools/lab/lab.sh up" >&2; exit 1; }
}

grant_traverse() {
    # libvirt runs QEMU as libvirt-qemu, which needs to pass through the private home
    # directory to reach the images. Grant traverse (x) only, never read.
    local qemu_user path
    qemu_user="$(awk -F'"' '/^\s*user\s*=/{print $2}' /etc/libvirt/qemu.conf 2>/dev/null)"
    qemu_user="${qemu_user:-libvirt-qemu}"
    path="$DIR"
    while [[ "$path" != "/" ]]; do
        if [[ -O "$path" ]] && ! getfacl -p "$path" 2>/dev/null | grep -q "^user:$qemu_user:..x"; then
            setfacl -m "u:$qemu_user:x" "$path"
        fi
        path="$(dirname "$path")"
    done
}

domain_xml() {
    cat <<XML
<domain type='kvm'>
  <name>$DOMAIN</name>
  <memory unit='GiB'>${LLNG_LAB_WIN_RAM_GIB:-4}</memory>
  <vcpu>${LLNG_LAB_WIN_CPUS:-4}</vcpu>
  <os firmware='efi'>
    <type arch='x86_64' machine='q35'>hvm</type>
    <firmware><feature enabled='no' name='secure-boot'/></firmware>
  </os>
  <features>
    <acpi/><apic/>
    <hyperv mode='custom'>
      <relaxed state='on'/><vapic state='on'/><spinlocks state='on' retries='8191'/>
      <vpindex state='on'/><synic state='on'/><stimer state='on'/><frequencies state='on'/>
    </hyperv>
    <vmport state='off'/>
  </features>
  <cpu mode='host-passthrough' check='none' migratable='off'/>
  <clock offset='localtime'>
    <timer name='hypervclock' present='yes'/><timer name='hpet' present='no'/>
  </clock>
  <on_poweroff>destroy</on_poweroff>
  <on_reboot>restart</on_reboot>
  <devices>
    <controller type='scsi' model='virtio-scsi'/>
    <disk type='file' device='disk'>
      <driver name='qemu' type='qcow2' discard='unmap'/>
      <source file='$RUN'/>
      <target dev='sda' bus='scsi'/>
    </disk>
    <interface type='bridge'>
      <source bridge='llnglab0'/>
      <mac address='$MAC'/>
      <model type='virtio'/>
    </interface>
    <graphics type='spice' autoport='yes' listen='127.0.0.1'/>
    <video><model type='virtio'/></video>
    <input type='tablet' bus='usb'/>
    <rng model='virtio'><backend model='random'>/dev/urandom</backend></rng>
  </devices>
</domain>
XML
}

state() {
    local value
    # virsh prints an empty line on stdout when the domain does not exist.
    value="$("${VIRSH[@]}" domstate "$DOMAIN" 2>/dev/null | grep -m1 . || true)"
    echo "${value:-undefined}"
}

stop_vm() {
    [[ "$(state)" == "running" ]] || return 0
    "${VIRSH[@]}" shutdown "$DOMAIN" >/dev/null || true
    for _ in $(seq 1 60); do
        [[ "$(state)" == "running" ]] || return 0
        sleep 1
    done
    "${VIRSH[@]}" destroy "$DOMAIN" >/dev/null || true
}

define() {
    local xml
    # A re-define without the old UUID is refused; the stopped VM is defined afresh.
    if [[ "$(state)" != "undefined" ]]; then
        "${VIRSH[@]}" undefine --nvram "$DOMAIN" >/dev/null
    fi
    xml="$(mktemp)"
    domain_xml > "$xml"
    "${VIRSH[@]}" define "$xml" >/dev/null
    rm -f "$xml"
}

wait_ssh() {
    for _ in $(seq 1 180); do
        if "${SSH[@]}" "exit 0" >/dev/null 2>&1; then
            echo "Windows VM reachable: ssh player@$ADDRESS"
            return 0
        fi
        sleep 2
    done
    echo "SSH on $ADDRESS did not answer within 6 minutes" >&2
    return 1
}

run_webview2() {
    scp -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
        "$(dirname "${BASH_SOURCE[0]}")/webview2.ps1" "player@$ADDRESS:webview2.ps1"
    "${SSH[@]}" "powershell -NoProfile -ExecutionPolicy Bypass -File \"\$HOME\\webview2.ps1\" $1"
}

cmd="${1:-}"
shift || true
case "$cmd" in
reset)
    require_base
    stop_vm
    grant_traverse
    rm -f "$RUN"
    qemu-img create -q -f qcow2 -F qcow2 -b "$BASE" "$RUN"
    define
    "${VIRSH[@]}" start "$DOMAIN" >/dev/null
    wait_ssh
    ;;
start)
    require_base
    grant_traverse
    [[ -f "$RUN" ]] || qemu-img create -q -f qcow2 -F qcow2 -b "$BASE" "$RUN"
    if [[ "$(state)" != "running" ]]; then
        define
        "${VIRSH[@]}" start "$DOMAIN" >/dev/null
    fi
    wait_ssh
    ;;
stop)
    stop_vm
    ;;
status)
    echo "VM: $(state)"
    if "${SSH[@]}" "exit 0" >/dev/null 2>&1; then echo "SSH: player@$ADDRESS ok"; else echo "SSH: no answer"; fi
    ;;
wait)
    wait_ssh
    ;;
ssh)
    exec "${SSH[@]}" "$@"
    ;;
tunnel)
    # The launcher API only answers loopback clients; an SSH tunnel keeps that intact.
    pkill -f "ssh .*-L 127.0.0.1:${TUNNEL_PORT}:127.0.0.1:18080 .*player@$ADDRESS" 2>/dev/null || true
    ssh -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR \
        -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 \
        -f -N -L 127.0.0.1:${TUNNEL_PORT}:127.0.0.1:18080 "player@$ADDRESS"
    echo "Windows launcher UI: http://127.0.0.1:${TUNNEL_PORT}"
    ;;
webview2)
    run_webview2 status
    ;;
webview2-image)
    [[ "${LLNG_LAB_BASE:-plain}" == plain ]] || { echo "Run without LLNG_LAB_BASE" >&2; exit 2; }
    "$0" reset
    run_webview2 install
    "$0" stop
    out="$DIR/base-webview2.qcow2"
    rm -f "$out"
    qemu-img convert -O qcow2 "$RUN" "$out"
    chmod 0444 "$out"
    echo "WebView2 base image ready: $out (use LLNG_LAB_BASE=webview2)"
    ;;
console)
    exec virt-manager --connect qemu:///system --show-domain-console "$DOMAIN"
    ;;
destroy)
    stop_vm
    "${VIRSH[@]}" undefine --nvram "$DOMAIN" >/dev/null 2>&1 || true
    rm -f "$RUN"
    ;;
*)
    usage
    [[ -z "$cmd" ]] && exit 0 || exit 2
    ;;
esac
