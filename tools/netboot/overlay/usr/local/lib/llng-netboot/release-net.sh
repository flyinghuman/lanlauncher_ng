#!/bin/sh
# The initramfs asked DHCP for an address to download the image. NetworkManager would only "assume" that configuration
# (no DNS servers, no lease renewal), so the address is released here and NetworkManager asks DHCP itself (ADR-0008).
for device in /sys/class/net/*; do
    name="$(basename "$device")"
    [ "$name" = lo ] && continue
    ip -4 addr flush dev "$name" 2>/dev/null
    ip link set "$name" down 2>/dev/null
done
exit 0
