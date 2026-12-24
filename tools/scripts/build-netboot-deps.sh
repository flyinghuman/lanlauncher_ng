#!/usr/bin/env bash
# Builds the programs of the netboot service (ADR-0008, LLNG-500) in an Alpine container and refreshes
# vendor/ and tools/manifest.json: a static dnsmasq and the iPXE loaders (BIOS, UEFI) with an embedded
# script that chains to the LLNG server. Needs docker. Run from the repository root.
set -euo pipefail

DNSMASQ_VERSION="2.91"
DNSMASQ_SHA256="2d26a048df452b3cfa7ba05efbbcdb19b12fe7a0388761eb5d00938624bd76c8"
IPXE_TAG="v2.0.0"
OUT="$(mktemp -d)"
trap 'rm -rf "$OUT"' EXIT

cat > "$OUT/build.sh" <<INNER
set -euo pipefail
apk add --no-cache git build-base perl xz-dev mtools bash coreutils linux-headers >/dev/null
cd /tmp
wget -q https://thekelleys.org.uk/dnsmasq/dnsmasq-$DNSMASQ_VERSION.tar.gz
echo "$DNSMASQ_SHA256  dnsmasq-$DNSMASQ_VERSION.tar.gz" | sha256sum -c -
tar xf dnsmasq-$DNSMASQ_VERSION.tar.gz
# dnsmasq is built without DBus, IDN, conntrack and Lua; static against musl so it runs on any Linux.
make -C dnsmasq-$DNSMASQ_VERSION LDFLAGS=-static CFLAGS="-O2 -ffile-prefix-map=/tmp=/src" COPTS="" -j"\$(nproc)" >/dev/null
strip dnsmasq-$DNSMASQ_VERSION/src/dnsmasq
cp dnsmasq-$DNSMASQ_VERSION/src/dnsmasq /out/dnsmasq
cp dnsmasq-$DNSMASQ_VERSION/COPYING /out/dnsmasq-COPYING
cp dnsmasq-$DNSMASQ_VERSION/COPYING-v3 /out/dnsmasq-COPYING-v3

git clone -q --depth 1 --branch $IPXE_TAG https://github.com/ipxe/ipxe.git
cd ipxe
git rev-parse HEAD > /out/ipxe-commit
cat > /tmp/chain.ipxe <<'EMB'
#!ipxe
# The DHCP answer (also the proxyDHCP answer of the LLNG server) names the boot script of the server.
:retry
dhcp || goto retry
isset \${filename} || goto retry
chain \${filename} || goto retry
EMB
cd src
make -j"\$(nproc)" bin/undionly.kpxe bin-x86_64-efi/ipxe.efi EMBED=/tmp/chain.ipxe NO_WERROR=1 >/dev/null
cp bin/undionly.kpxe bin-x86_64-efi/ipxe.efi /out/
cp ../COPYING ../COPYING.GPLv2 /out/ 2>/dev/null || true
chown -R "$(id -u):$(id -g)" /out
INNER

docker run --rm -v "$OUT:/out" alpine:latest sh -c "apk add --no-cache bash >/dev/null && bash /out/build.sh"

mkdir -p vendor/bin/linux-x64/netboot vendor/licenses/dnsmasq vendor/licenses/ipxe
install -m 0755 "$OUT/dnsmasq" vendor/bin/linux-x64/dnsmasq
install -m 0644 "$OUT/undionly.kpxe" "$OUT/ipxe.efi" vendor/bin/linux-x64/netboot/
cp "$OUT/dnsmasq-COPYING" vendor/licenses/dnsmasq/COPYING
cp "$OUT/dnsmasq-COPYING-v3" vendor/licenses/dnsmasq/COPYING-v3
cp "$OUT/COPYING" vendor/licenses/ipxe/COPYING 2>/dev/null || true
cp "$OUT/COPYING.GPLv2" vendor/licenses/ipxe/COPYING.GPLv2 2>/dev/null || true
IPXE_COMMIT="$(cat "$OUT/ipxe-commit")"
cat > vendor/licenses/dnsmasq/SOURCE.txt <<TXT
dnsmasq $DNSMASQ_VERSION, GNU GPL version 2 or 3 (COPYING, COPYING-v3).
Source: https://thekelleys.org.uk/dnsmasq/dnsmasq-$DNSMASQ_VERSION.tar.gz
Built unmodified, statically linked, by tools/scripts/build-netboot-deps.sh. On request the maintainers
of LANLauncherNG provide the source and the build script.
TXT
cat > vendor/licenses/ipxe/SOURCE.txt <<TXT
iPXE $IPXE_TAG (commit $IPXE_COMMIT), GNU GPL version 2 with the exceptions of the iPXE project (COPYING).
Source: https://github.com/ipxe/ipxe
Built unmodified except for the embedded script, by tools/scripts/build-netboot-deps.sh:
the loaders ask DHCP (or the proxyDHCP answer of the LLNG server) for the boot script URL and chain to it.
TXT

python3 - "$DNSMASQ_VERSION" "$IPXE_TAG" <<'PY'
import hashlib, json, sys
from pathlib import Path

dnsmasq_version, ipxe_tag = sys.argv[1:3]
manifest = json.load(open("tools/manifest.json"))
wanted = {
    "dnsmasq": ("vendor/bin/linux-x64/dnsmasq", dnsmasq_version, "vendor/licenses/dnsmasq/COPYING",
                "DHCP, proxyDHCP, TFTP and DNS of the netboot service (ADR-0008); static build by "
                "tools/scripts/build-netboot-deps.sh. Needed only to serve network boots"),
    "ipxe-bios": ("vendor/bin/linux-x64/netboot/undionly.kpxe", ipxe_tag, "vendor/licenses/ipxe/COPYING",
                  "iPXE loader for BIOS clients with an embedded script (ADR-0008)"),
    "ipxe-uefi": ("vendor/bin/linux-x64/netboot/ipxe.efi", ipxe_tag, "vendor/licenses/ipxe/COPYING",
                  "iPXE loader for UEFI x64 clients with an embedded script (ADR-0008)"),
}
manifest["tools"] = [t for t in manifest["tools"] if t["name"] not in wanted]
for name, (path, version, license_file, notes) in wanted.items():
    manifest["tools"].append({
        "name": name, "platform": "linux-x64", "path": path, "version": version,
        "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        "license_file": license_file, "required": False, "notes": notes,
    })
open("tools/manifest.json", "w").write(json.dumps(manifest, indent=2) + "\n")
for name, (path, *_rest) in wanted.items():
    print(name, Path(path).stat().st_size)
PY
