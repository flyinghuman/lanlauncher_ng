#!/usr/bin/env bash
# Builds the LLNG netboot image in a Docker container (ADR-0008, LLNG-502).
#   tools/netboot/build.sh [--base cachyos|arch] [--output <dir>] [--version <v>] [--llng-package <dir>]
# Output: <dir>/<version>/{vmlinuz,initramfs.img,rootfs.sfs,netboot.json}. Needs docker and about 25 GB free.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BASE="cachyos"
OUTPUT="$REPO/dist/netboot"
VERSION="$(date +%Y.%m.%d)"
PACKAGE=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --base) BASE="$2"; shift 2 ;;
        --output) OUTPUT="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --llng-package) PACKAGE="$2"; shift 2 ;;
        *) echo "unknown option $1" >&2; exit 2 ;;
    esac
done
case "$BASE" in
    cachyos) BASE_IMAGE="cachyos/cachyos:latest" ;;
    arch) BASE_IMAGE="archlinux:latest" ;;
    *) echo "--base must be cachyos or arch" >&2; exit 2 ;;
esac

if [[ -z "$PACKAGE" ]]; then
    # The Linux package of this checkout (the one used for updates): payload folder plus install.sh.
    PACKAGE="$REPO/dist/netboot/.pkg"
    rm -rf "$PACKAGE"
    (cd "$REPO" && bash packaging/linux/package-linux.sh dist/netboot/.pkg/lanlauncherng >/dev/null)
    cp "$REPO/packaging/linux/install.sh" "$PACKAGE/install.sh"
fi
[[ -f "$PACKAGE/install.sh" && -d "$PACKAGE/lanlauncherng" ]] || { echo "no LLNG package in $PACKAGE" >&2; exit 1; }

mkdir -p "$OUTPUT/$VERSION"
docker build -q -t "llng-netboot-builder:$BASE" --build-arg "BASE_IMAGE=$BASE_IMAGE" "$REPO/tools/netboot"
# privileged: pacstrap mounts proc, sys and dev in the new root; the container is thrown away afterwards.
docker run --rm --privileged \
    -e "IMAGE_VERSION=$VERSION" -e "BASE=$BASE" -e WORK=/work -e OUT=/out -e LLNG_PACKAGE=/llng-package \
    -v llng-netboot-work:/work -v llng-netboot-cache:/var/cache/pacman/pkg -v "$OUTPUT/$VERSION:/out" -v "$PACKAGE:/llng-package:ro" \
    "llng-netboot-builder:$BASE" bash /build/tools-netboot/mkimage.sh

# The work area is a Docker volume, not a folder: the pacman database has names with a colon, which many file
# systems of data disks (NTFS, exFAT) do not allow. It holds the whole root file system; delete it afterwards.
docker volume rm -f llng-netboot-work >/dev/null
# llng-netboot-cache keeps the downloaded packages for the next build; "docker volume rm llng-netboot-cache" frees them.

# No path of this machine in the files that are published.
if grep -rIl -e "$HOME" "$OUTPUT/$VERSION/netboot.json" >/dev/null 2>&1; then
    echo "local path found in netboot.json" >&2
    exit 1
fi
echo "image: $OUTPUT/$VERSION"
