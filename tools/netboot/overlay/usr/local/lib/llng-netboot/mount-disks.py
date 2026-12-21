#!/usr/bin/python3
"""Mounts the local disks of a netbooted computer and finds the LAN folder (ADR-0008, LLNG-504).

Runs once per boot before the desktop starts. Result for LLNG: /run/llng-netboot/disks.json (mounted disks, LAN
folder candidates, problems) and, when exactly one LAN folder exists and the user has not chosen one, the library
path in the settings of LLNG (kept on the persistence image, so the choice stays after restarts).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

MOUNT_ROOT = Path("/run/media/llng")
STATE_DIR = Path("/run/llng-netboot")
SETTINGS = Path("/opt/lanlauncherng/data/settings.json")
USER_ID = 1000
SUPPORTED = {"ext4", "ext3", "ext2", "xfs", "btrfs", "ntfs", "exfat", "vfat", "f2fs"}
# A LAN folder holds the provider channel or the shared catalog.
MARKERS = ("ng_provider", "locallansync")


def run(*command: str) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, check=False)


def partitions() -> list[dict]:
    result = run("lsblk", "-J", "-b", "-o", "NAME,PATH,FSTYPE,LABEL,SIZE,MOUNTPOINT,RM,TYPE")
    try:
        tree = json.loads(result.stdout)
    except ValueError:
        return []
    found: list[dict] = []

    def walk(nodes: list[dict]) -> None:
        for node in nodes:
            if node.get("fstype") and node.get("type") in {"part", "disk", "lvm", "crypt", "loop"}:
                found.append(node)
            walk(node.get("children") or [])

    walk(tree.get("blockdevices") or [])
    return found


def safe_name(node: dict) -> str:
    raw = str(node.get("label") or node.get("name") or "disk")
    cleaned = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in raw).strip("._") or "disk"
    return cleaned[:40]


def mount_options(fstype: str, read_only: bool) -> tuple[str, str]:
    base = "ro" if read_only else "rw"
    owner = f"uid={USER_ID},gid={USER_ID}"
    if fstype == "ntfs":
        return "ntfs3", f"{base},{owner},dmask=022,fmask=133,windows_names,noatime"
    if fstype in {"exfat", "vfat"}:
        return fstype, f"{base},{owner},umask=022,noatime"
    return fstype, f"{base},noatime"


def mount_disk(node: dict) -> dict:
    fstype = str(node["fstype"])
    entry = {"device": node["path"], "label": node.get("label") or "", "fstype": fstype, "mountpoint": "", "writable": False}
    if node.get("mountpoint"):
        mounted = str(node["mountpoint"])
        if mounted.startswith("/run/llng/disks/"):
            # The initramfs mounted it (it holds the store). The device name (sda, sdb) can change between starts, so
            # the disk is also shown under a name from its label, which stays the same and is what LLNG saves.
            target = MOUNT_ROOT / safe_name(node)
            target.mkdir(parents=True, exist_ok=True)
            if run("mount", "--bind", mounted, str(target)).returncode == 0:
                mounted = str(target)
        entry["mountpoint"] = mounted
        entry["writable"] = os.access(mounted, os.W_OK)
        if fstype == "ntfs" and not entry["writable"]:
            # The initramfs took it read-only: Windows hibernation or fast start left it dirty.
            entry["problem"] = "ntfs_dirty"
        return entry
    target = MOUNT_ROOT / safe_name(node)
    suffix = 1
    while target.exists() and any(target.iterdir()):
        suffix += 1
        target = MOUNT_ROOT / f"{safe_name(node)}-{suffix}"
    target.mkdir(parents=True, exist_ok=True)
    for read_only in (False, True):
        kind, options = mount_options(fstype, read_only)
        if run("mount", "-t", kind, "-o", options, str(node["path"]), str(target)).returncode == 0:
            entry["mountpoint"] = str(target)
            entry["writable"] = not read_only
            if read_only and fstype == "ntfs":
                # Windows fast start or hibernation left the volume dirty; writing could damage it.
                entry["problem"] = "ntfs_dirty"
            return entry
    entry["problem"] = "mount_failed"
    return entry


def find_lan_folders(mountpoint: str) -> list[str]:
    root = Path(mountpoint)
    found: list[str] = []
    candidates = [root]
    try:
        candidates += [child for child in root.iterdir() if child.is_dir() and not child.name.startswith(".")]
    except OSError:
        return found
    for candidate in candidates:
        try:
            if any((candidate / marker).is_dir() for marker in MARKERS) or (
                candidate != root and candidate.name.lower() in {"lan", "lan-party", "lanparty"}
            ):
                found.append(str(candidate))
        except OSError:
            continue
    return found


def update_settings(folders: list[str], hint: str = "") -> str:
    """Sets the library path once. The user's own choice (a path that still exists) is never touched. When nothing
    can be decided, the welcome wizard still gets a suggestion (the first LAN folder, else the disk named like a LAN
    disk) in the path field."""
    try:
        data = json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.is_file() else {}
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    current = str(data.get("linux_install_path") or "")
    changed = False
    if data.get("linux_windows_runtime") in (None, "", "wine") and "linux_windows_runtime" not in data:
        data["linux_windows_runtime"] = "proton"
        changed = True
    proton = next(iter(sorted(Path("/usr/share/steam/compatibilitytools.d").glob("*/proton"))), None)
    if proton and not data.get("linux_proton_path"):
        data["linux_proton_path"] = str(proton)
        changed = True
    decision = "kept"
    chosen_still_there = bool(current) and Path(current).is_dir() and bool(data.get("library_path_initialized"))
    if not chosen_still_there and len(folders) == 1:
        data["linux_install_path"] = folders[0]
        data["library_path_initialized"] = True
        decision = "set"
        changed = True
    elif not chosen_still_there:
        decision = "ask" if folders else "none"
        suggestion = folders[0] if folders else hint
        if suggestion and data.get("linux_install_path") != suggestion:
            data["linux_install_path"] = suggestion
            changed = True
    if changed:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        temp = SETTINGS.with_suffix(".tmp")
        temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        os.chown(temp, USER_ID, USER_ID)
        temp.replace(SETTINGS)
    return decision


def main() -> int:
    MOUNT_ROOT.mkdir(parents=True, exist_ok=True)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    disks = [mount_disk(node) for node in partitions() if str(node.get("fstype")) in SUPPORTED and not str(node.get("path", "")).startswith("/dev/loop")]
    folders: list[str] = []
    for disk in disks:
        if disk["mountpoint"]:
            folders.extend(find_lan_folders(disk["mountpoint"]))
    # A disk whose label says LAN is the likely party disk even before it holds the LAN folder.
    hint = next(
        (d["mountpoint"] for d in disks if d["mountpoint"] and d["writable"] and "lan" in str(d["label"]).lower()),
        "",
    )
    decision = update_settings(folders, hint)
    (STATE_DIR / "disks.json").write_text(
        json.dumps({"disks": disks, "lan_folders": folders, "decision": decision}, indent=2), encoding="utf-8"
    )
    print(f"llng-netboot-disks: {len(disks)} disks, LAN folders {folders}, library {decision}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
