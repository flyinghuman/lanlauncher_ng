#!/usr/bin/env bash
# Builds llng-share (ADR-0007) for Linux x64 and Windows x64 and refreshes the bundled
# binaries, their manifest entries and the license notices. Requires docker, rust, the
# msvc target and cargo-xwin. Run from the repository root.
# "--arm64" also builds the program for an ARM64 publisher into native/llng-share/target.
set -euo pipefail

VERSION_VALUE="$(tr -d '[:space:]' < VERSION)"
# Cargo rejects leading zeros: VERSION 0.8.007 is 0.8.7 there.
CARGO_VERSION="$(printf '%s' "$VERSION_VALUE" | awk -F. '{printf "%d.%d.%d", $1, $2, $3}')"
sed -i "0,/^version = \".*\"/s//version = \"$CARGO_VERSION\"/" native/llng-share/Cargo.toml
sed -i "/^name = \"llng-share\"/{n;s/^version = \".*\"/version = \"$CARGO_VERSION\"/}" native/llng-share/Cargo.lock

SHARE="$PWD/native/llng-share"
mkdir -p "$SHARE/target/registry" "$SHARE/target/linux" vendor/bin/linux-x64 vendor/licenses/llng-share
# Debian bookworm keeps the program usable on glibc 2.36 and newer. The remapped paths
# keep the build machine out of the binary.
linux_build() {
    local target="$1" setup="$2"
    docker run --rm -v "$SHARE:/src:ro" -v "$SHARE/target/registry:/usr/local/cargo/registry" \
        -v "$SHARE/target/linux:/build" -e CARGO_TARGET_DIR=/build \
        -e RUSTFLAGS="--remap-path-prefix=/usr/local/cargo=/cargo" \
        rust:1-bookworm sh -c "$setup cargo build --release --locked --manifest-path /src/Cargo.toml $target \
            && chown -R $(id -u):$(id -g) /build /usr/local/cargo/registry"
}
linux_build "" ""
cp "$SHARE/target/linux/release/llng-share" vendor/bin/linux-x64/llng-share

if [[ "${1:-}" == "--arm64" ]]; then
    linux_build "--target aarch64-unknown-linux-gnu" \
        "apt-get update -qq >/dev/null && apt-get install -y -qq gcc-aarch64-linux-gnu libc6-dev-arm64-cross >/dev/null \
         && rustup target add aarch64-unknown-linux-gnu >/dev/null \
         && export CARGO_TARGET_AARCH64_UNKNOWN_LINUX_GNU_LINKER=aarch64-linux-gnu-gcc CC_aarch64_unknown_linux_gnu=aarch64-linux-gnu-gcc &&"
fi

SYSROOT="$(rustc --print sysroot)"
# crt-static: the program needs no VCRUNTIME140.dll.
RUSTFLAGS="-C target-feature=+crt-static --remap-path-prefix=$HOME=/build --remap-path-prefix=$PWD=/src --remap-path-prefix=$SYSROOT=/rust" \
    cargo xwin build --release --locked --manifest-path native/llng-share/Cargo.toml --target x86_64-pc-windows-msvc
cp native/llng-share/target/x86_64-pc-windows-msvc/release/llng-share.exe vendor/bin/windows-amd64/llng-share.exe

python3 - "$VERSION_VALUE" <<'PY'
import hashlib, json, subprocess, sys
from pathlib import Path

version = sys.argv[1]
manifest = json.load(open("tools/manifest.json"))
for platform, name in (("windows-amd64", "llng-share.exe"), ("linux-x64", "llng-share")):
    path = f"vendor/bin/{platform}/{name}"
    entry = next((t for t in manifest["tools"]
                  if t["name"] == "llng-share" and t["platform"] == platform), None)
    if entry is None:
        entry = {"name": "llng-share", "platform": platform, "path": path}
        manifest["tools"].append(entry)
    entry.update(
        version=version,
        sha256=hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        license_file="vendor/licenses/llng-share/THIRD-PARTY-NOTICES.txt",
        required=True,
        notes="Distribution of games and updates over iroh (Rust, ADR-0007); built from "
              "native/llng-share with tools/scripts/build-llng-share.sh. Linux needs glibc 2.36 or newer",
    )
open("tools/manifest.json", "w").write(json.dumps(manifest, indent=2) + "\n")

# Every crate that is linked into one of the two builds, with its license texts.
crates = {}
for target in ("x86_64-unknown-linux-gnu", "x86_64-pc-windows-msvc"):
    data = json.loads(subprocess.check_output(
        ["cargo", "metadata", "--format-version", "1", "--locked", "--filter-platform", target,
         "--manifest-path", "native/llng-share/Cargo.toml"]))
    nodes = {node["id"]: node for node in data["resolve"]["nodes"]}
    todo, seen = [data["resolve"]["root"]], set()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        todo += [d["pkg"] for d in nodes[current]["deps"]
                 if any(k["kind"] is None for k in d["dep_kinds"])]
    for package in data["packages"]:
        if package["id"] in seen and package["name"] != "llng-share":
            crates[(package["name"], package["version"])] = package
texts, listing = {}, []
for (name, crate_version), package in sorted(crates.items()):
    listing.append(f"{name} {crate_version}: {package['license'] or package['license_file']}")
    for file in sorted(Path(package["manifest_path"]).parent.iterdir()):
        if file.is_file() and file.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE", "UNLICENSE")):
            text = file.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n").strip()
            texts.setdefault(text, []).append(f"{name} {crate_version}")
body = [f"llng-share {version} contains these libraries:", "", *listing]
for text, users in sorted(texts.items(), key=lambda item: item[1]):
    body += ["", "=" * 78, "Used by: " + ", ".join(users), "=" * 78, "", text]
Path("vendor/licenses/llng-share/THIRD-PARTY-NOTICES.txt").write_text("\n".join(body) + "\n", encoding="utf-8")
print(f"llng-share {version}: {len(crates)} libraries")
PY
