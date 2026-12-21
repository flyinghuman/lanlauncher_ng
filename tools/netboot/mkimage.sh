#!/usr/bin/env bash
# Runs inside the builder container (privileged): creates the root file system with pacstrap, adds the LLNG
# program and the overlay, builds the initramfs and the squashfs and writes netboot.json (ADR-0008).
# Environment: IMAGE_VERSION, BASE (cachyos|arch), WORK (build area), OUT (output folder), LLNG_PACKAGE
# (folder with install.sh and the lanlauncherng payload, from packaging/linux/package-linux.sh).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$WORK/rootfs"
KVER_PKG="linux-cachyos"
NVIDIA_PKG="linux-cachyos-nvidia-open"

packages() {
    grep -v '^\s*#' "$HERE/packages.txt" | sed '/^\s*$/d'
}

if [[ "$BASE" == "arch" ]]; then
    # Plain Arch: stock kernel and Nvidia modules; no CachyOS-only packages.
    KVER_PKG="linux"
    NVIDIA_PKG="nvidia-open"
    packages | grep -vE '^(proton-cachyos-slr|umu-launcher|vulkan-nouveau)$' \
        | sed -e 's/^linux-cachyos$/linux/' -e 's/^linux-cachyos-nvidia-open$/nvidia-open/' > "$WORK/packages.list"
else
    packages > "$WORK/packages.list"
fi

rm -rf "$ROOT"
mkdir -p "$ROOT" "$OUT"
echo "== pacstrap ($BASE, $(wc -l < "$WORK/packages.list") packages)"
pacstrap -c "$ROOT" $(cat "$WORK/packages.list")

# The repositories of the build host stay in the image so that a rebuild of the same list resolves the same.
cp /etc/pacman.conf "$ROOT/etc/pacman.conf"
[[ -d /etc/pacman.d ]] && cp -r /etc/pacman.d/*mirrorlist* "$ROOT/etc/pacman.d/" 2>/dev/null || true

echo "== LLNG"
mkdir -p "$ROOT/root/llng-package"
cp -a "$LLNG_PACKAGE"/. "$ROOT/root/llng-package/"
arch-chroot "$ROOT" env PREFIX=/opt/lanlauncherng BIN_LINK=/usr/local/bin/lanlauncherng bash /root/llng-package/install.sh
rm -rf "$ROOT/root/llng-package"
LLNG_VERSION="$(cat "$ROOT/opt/lanlauncherng/VERSION" 2>/dev/null | tr -d '[:space:]')"

echo "== overlay"
cp -a "$HERE/overlay/." "$ROOT/"
chmod 0755 "$ROOT"/usr/local/lib/llng-netboot/* "$ROOT"/usr/lib/initcpio/hooks/llng-netboot 2>/dev/null || true
arch-chroot "$ROOT" /bin/bash -euo pipefail <<'CHROOT'
useradd -m -u 1000 -G wheel,audio,video,input,render,games player 2>/dev/null || useradd -m -u 1000 -G wheel,audio,video,input player
passwd -d player
echo 'player ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/10-player
chmod 0440 /etc/sudoers.d/10-player
echo llng-play > /etc/hostname
ln -sf /usr/share/zoneinfo/Europe/Berlin /etc/localtime
sed -i -e 's/^#de_DE.UTF-8/de_DE.UTF-8/' -e 's/^#en_US.UTF-8/en_US.UTF-8/' /etc/locale.gen
locale-gen >/dev/null
echo 'LANG=de_DE.UTF-8' > /etc/locale.conf
echo 'KEYMAP=de-latin1' > /etc/vconsole.conf
systemctl enable NetworkManager systemd-resolved sddm sshd avahi-daemon qemu-guest-agent llng-netboot-disks.service llng-netboot-net.service >/dev/null
systemctl --global enable pipewire pipewire-pulse wireplumber >/dev/null
# The LLNG data folder lives on the per-machine persistence image (mounted over it at boot).
mkdir -p /opt/lanlauncherng/data
chown -R player:player /opt/lanlauncherng/data /opt/lanlauncherng/config
CHROOT

# No KDE Wallet at all: Chromium and other programs must not start it through D-Bus.
rm -f "$ROOT"/usr/share/dbus-1/services/org.kde.kwalletd5.service "$ROOT"/usr/share/dbus-1/services/org.kde.kwalletd6.service
rm -f "$ROOT"/usr/share/dbus-1/services/org.freedesktop.secrets.service "$ROOT"/usr/share/dbus-1/services/org.gnome.keyring.service

echo "== initramfs"
KERNEL_DIR="$(ls -d "$ROOT"/usr/lib/modules/*/ | head -1)"
KERNEL_VERSION="$(basename "$KERNEL_DIR")"
cp "$KERNEL_DIR/vmlinuz" "$OUT/vmlinuz"
arch-chroot "$ROOT" mkinitcpio -c /etc/llng-netboot-mkinitcpio.conf -k "$KERNEL_VERSION" -g /root/initramfs.img
cp "$ROOT/root/initramfs.img" "$OUT/initramfs.img"
rm -f "$ROOT/root/initramfs.img"

echo "== clean"
# Nothing of the build stays in the image: caches, logs, machine id, host keys, local paths.
rm -rf "$ROOT"/var/cache/pacman/pkg/* "$ROOT"/var/log/* "$ROOT"/var/lib/pacman/sync/* "$ROOT"/boot/initramfs-* 2>/dev/null || true
: > "$ROOT/etc/machine-id"
rm -f "$ROOT"/etc/ssh/ssh_host_* "$ROOT/etc/resolv.conf"
# Name resolution through systemd-resolved (NetworkManager hands it the DNS servers from DHCP).
ln -sf /run/systemd/resolve/stub-resolv.conf "$ROOT/etc/resolv.conf"
find "$ROOT/opt/lanlauncherng" -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true

echo "== squashfs"
rm -f "$OUT/rootfs.sfs"
mksquashfs "$ROOT" "$OUT/rootfs.sfs" -comp zstd -Xcompression-level 15 -b 1M -noappend -no-progress -e boot

echo "== netboot.json"
python3 - "$OUT" "$IMAGE_VERSION" "$LLNG_VERSION" "$BASE" "$KERNEL_VERSION" <<'PY'
import hashlib, json, sys
from pathlib import Path

out, version, llng, base, kernel = sys.argv[1:6]
files = {}
for name in ("vmlinuz", "initramfs.img", "rootfs.sfs"):
    path = Path(out) / name
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    files[name] = {"size": path.stat().st_size, "sha256": digest.hexdigest()}
(Path(out) / "netboot.json").write_text(json.dumps({
    "schema_version": 1, "type": "netboot-image", "version": version, "llng_version": llng,
    "base": base, "kernel": kernel, "files": files,
}, indent=2) + "\n")
print(json.dumps(files, indent=2))
PY
echo "== done: $OUT"
