#!/usr/bin/env bash
# Builds the Windows base image of the LLNG test lab (LLNG-362):
#   1. dockur/windows downloads Windows 11 Enterprise Evaluation and installs it
#      unattended in its own container (llng-lab-win-install) and storage folder,
#   2. the OEM script enables SSH, disables BitLocker/sleep and powers off,
#   3. the disk is converted to $LLNG_LAB_STORAGE/windows/base.qcow2 for libvirt.
# It never touches the productive WinBoat container or its storage.
set -euo pipefail

LAB_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STORAGE="${LLNG_LAB_STORAGE:-$HOME/llng-lab}"
INSTALL_DIR="$STORAGE/windows/install"
BASE="$STORAGE/windows/base.qcow2"
KEY="$HOME/.ssh/llng_lab_ed25519"
CONTAINER=llng-lab-win-install
IMAGE="${LLNG_LAB_DOCKUR_IMAGE:-ghcr.io/dockur/windows:5.14}"

if [[ -e "$BASE" ]]; then
    echo "Base image exists: $BASE (delete it to rebuild)" >&2
    exit 1
fi
mkdir -p "$INSTALL_DIR/oem"
# VM images on btrfs: disable copy-on-write for new files in these folders.
chattr +C "$STORAGE/windows" "$INSTALL_DIR" 2>/dev/null || true
[[ -f "$KEY" ]] || ssh-keygen -q -t ed25519 -N "" -C "llng-lab" -f "$KEY"
cp "$LAB_DIR/oem/install.bat" "$LAB_DIR/oem/setup-lab.ps1" "$INSTALL_DIR/oem/"
cp "$KEY.pub" "$INSTALL_DIR/oem/lab_ed25519.pub"

if ! docker container inspect "$CONTAINER" >/dev/null 2>&1; then
    docker run -d --name "$CONTAINER" \
        --device /dev/kvm --device /dev/net/tun --cap-add NET_ADMIN \
        -p 127.0.0.1:18006:8006 \
        -e VERSION=11e -e LANGUAGE=German -e REGION=de-DE -e KEYBOARD=de-DE \
        -e RAM_SIZE=6G -e CPU_CORES=4 -e DISK_SIZE=64G \
        -e USERNAME=player -e PASSWORD=llng-lab \
        -v "$INSTALL_DIR:/storage" -v "$INSTALL_DIR/oem:/oem" \
        --stop-timeout 120 \
        "$IMAGE" >/dev/null
fi
echo "Installing Windows; watch it at http://127.0.0.1:18006"
docker wait "$CONTAINER" >/dev/null
docker logs --tail 20 "$CONTAINER"
disk="$(find "$INSTALL_DIR" -maxdepth 1 -name 'data.*' -type f | head -n 1)"
[[ -n "$disk" ]] || { echo "No installed disk found in $INSTALL_DIR" >&2; exit 1; }
docker run --rm --user "$(id -u):$(id -g)" --entrypoint qemu-img -v "$STORAGE/windows:/w" "$IMAGE" \
    convert -O qcow2 "/w/install/$(basename "$disk")" /w/base.qcow2
chmod 0444 "$BASE"
docker rm "$CONTAINER" >/dev/null
echo "Base image ready: $BASE"
