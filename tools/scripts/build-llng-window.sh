#!/usr/bin/env bash
# Cross-builds the native Windows window (ADR-0006) and refreshes the bundled binary plus its
# manifest entry. Requires rust, the msvc target and cargo-xwin. Run from the repository root.
set -euo pipefail

# The window program carries the launcher's version (VERSION), so the file properties and
# the tool manifest always match the release.
VERSION_VALUE="$(tr -d '[:space:]' < VERSION)"
# Cargo rejects leading zeros: VERSION 0.8.007 is 0.8.7 there.
CARGO_VERSION="$(printf '%s' "$VERSION_VALUE" | awk -F. '{printf "%d.%d.%d", $1, $2, $3}')"
sed -i "0,/^version = \".*\"/s//version = \"$CARGO_VERSION\"/" native/llng-window/Cargo.toml
sed -i "/^name = \"llng-window\"/{n;s/^version = \".*\"/version = \"$CARGO_VERSION\"/}" native/llng-window/Cargo.lock
# llng-share (ADR-0007) carries the same version.
sed -i "0,/^version = \".*\"/s//version = \"$CARGO_VERSION\"/" native/llng-share/Cargo.toml
sed -i "/^name = \"llng-share\"/{n;s/^version = \".*\"/version = \"$CARGO_VERSION\"/}" native/llng-share/Cargo.lock
sed -i "1s/^llng-window [^ ]*/llng-window $VERSION_VALUE/" vendor/licenses/llng-window/THIRD-PARTY-NOTICES.txt

TARGET="x86_64-pc-windows-msvc"
DEST="vendor/bin/windows-amd64/llng-window.exe"

# Panic locations embed source paths; remap the home folder, the workspace and the sysroot so
# the shipped binary names no path of the build machine.
SYSROOT="$(rustc --print sysroot)"
# RUSTFLAGS replaces the config file flags, so crt-static (no VCRUNTIME140.dll needed) is repeated here.
export RUSTFLAGS="${RUSTFLAGS:-} -C target-feature=+crt-static --remap-path-prefix=$HOME=/build --remap-path-prefix=$PWD=/src --remap-path-prefix=$SYSROOT=/rust"
(cd native/llng-window && cargo xwin build --release --locked --target "$TARGET")
cp "native/llng-window/target/$TARGET/release/llng-window.exe" "$DEST"

python3 - "$DEST" "$VERSION_VALUE" <<'PY'
import hashlib, json, sys
dest = sys.argv[1]
sha = hashlib.sha256(open(dest, "rb").read()).hexdigest()
version = sys.argv[2]
manifest = json.load(open("tools/manifest.json"))
for tool in manifest["tools"]:
    if tool["name"] == "llng-window":
        tool["sha256"], tool["version"] = sha, version
        break
else:
    raise SystemExit("llng-window entry missing in tools/manifest.json")
open("tools/manifest.json", "w").write(json.dumps(manifest, indent=2) + "\n")
print(f"llng-window {version} sha256={sha}")
PY
