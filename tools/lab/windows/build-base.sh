#!/usr/bin/env bash
# Builds the Windows base image of the LLNG test lab (LLNG-362):
#   1. dockur/windows downloads Windows 11 Enterprise Evaluation and installs it
#      unattended in its own container (llng-lab-win-install) and storage folder,
#   2. the OEM script enables SSH, disables BitLocker/sleep and powers off,
#   3. the disk is converted to $LLNG_LAB_STORAGE/windows/base.qcow2 for libvirt.
# LLNG_LAB_WINDOWS=win10 builds the Windows 10 22H2 base image instead (LLNG-419): the install
# media is not downloaded but given as LLNG_LAB_WIN10_ISO (a German Windows 10 22H2 x64 ISO),
# and the files live under $LLNG_LAB_STORAGE/windows/win10. The same OEM script applies.
# It never touches the productive WinBoat container or its storage.
set -euo pipefail

LAB_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=profile.sh
source "$LAB_DIR/profile.sh"
INSTALL_DIR="$DIR/install"
CONTAINER=llng-lab-win-install
VIEW_PORT=18006
WIN_VERSION=11e
ISO_ARGS=()
if [[ "$LLNG_LAB_WINDOWS" == win10 ]]; then
    CONTAINER=llng-lab-win10-install
    VIEW_PORT=18007
    WIN_VERSION=10
    ISO="${LLNG_LAB_WIN10_ISO:-}"
    [[ -f "$ISO" ]] || { echo "Set LLNG_LAB_WIN10_ISO to the Windows 10 22H2 ISO" >&2; exit 1; }
    ISO_ARGS=(-v "$ISO:/boot.iso:ro")
fi
IMAGE="${LLNG_LAB_DOCKUR_IMAGE:-ghcr.io/dockur/windows:5.14}"

if [[ -e "$BASE" ]]; then
    echo "Base image exists: $BASE (delete it to rebuild)" >&2
    exit 1
fi
mkdir -p "$INSTALL_DIR/oem"
# VM images on btrfs: disable copy-on-write for new files in these folders.
chattr +C "$DIR" "$INSTALL_DIR" 2>/dev/null || true
[[ -f "$KEY" ]] || ssh-keygen -q -t ed25519 -N "" -C "llng-lab" -f "$KEY"
cp "$LAB_DIR/oem/install.bat" "$LAB_DIR/oem/setup-lab.ps1" "$INSTALL_DIR/oem/"
cp "$KEY.pub" "$INSTALL_DIR/oem/lab_ed25519.pub"

if ! docker container inspect "$CONTAINER" >/dev/null 2>&1; then
    docker run -d --name "$CONTAINER" \
        --device /dev/kvm --device /dev/net/tun --cap-add NET_ADMIN \
        -p "127.0.0.1:$VIEW_PORT:8006" \
        -e "VERSION=$WIN_VERSION" -e LANGUAGE=German -e REGION=de-DE -e KEYBOARD=de-DE \
        -e RAM_SIZE=6G -e CPU_CORES=4 -e DISK_SIZE=64G \
        -e USERNAME=player -e PASSWORD=llng-lab \
        -v "$INSTALL_DIR:/storage" -v "$INSTALL_DIR/oem:/oem" "${ISO_ARGS[@]}" \
        --stop-timeout 120 \
        "$IMAGE" >/dev/null
fi
echo "Installing Windows; watch it at http://127.0.0.1:$VIEW_PORT"
docker wait "$CONTAINER" >/dev/null
docker logs --tail 20 "$CONTAINER"
disk="$(find "$INSTALL_DIR" -maxdepth 1 -name 'data.*' -type f | head -n 1)"
[[ -n "$disk" ]] || { echo "No installed disk found in $INSTALL_DIR" >&2; exit 1; }
docker run --rm --user "$(id -u):$(id -g)" --entrypoint qemu-img -v "$DIR:/w" "$IMAGE" \
    convert -O qcow2 "/w/install/$(basename "$disk")" /w/base.qcow2
chmod 0444 "$BASE"
docker rm "$CONTAINER" >/dev/null
echo "Base image ready: $BASE"
