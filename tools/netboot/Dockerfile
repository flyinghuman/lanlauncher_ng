# Builder image of the LLNG netboot image (ADR-0008): CachyOS (BASE=cachyos) or Arch Linux (BASE=arch)
# with the tools that create the root file system, the initramfs and the squashfs.
ARG BASE_IMAGE=cachyos/cachyos:latest
FROM ${BASE_IMAGE}
RUN pacman -Syu --noconfirm --needed arch-install-scripts squashfs-tools mkinitcpio libarchive dosfstools \
    && pacman -Scc --noconfirm
WORKDIR /build
COPY . /build/tools-netboot
