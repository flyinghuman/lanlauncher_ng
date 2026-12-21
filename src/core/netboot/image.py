"""The netboot image folder (``netboot.json`` plus the three files) as downloaded by LLNG Share (ADR-0008)."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

IMAGE_FILES = ("vmlinuz", "initramfs.img", "rootfs.sfs")
_VERSION_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


@dataclass(frozen=True)
class NetbootImage:
    root: Path
    version: str
    llng_version: str
    base: str
    sizes: dict[str, int]
    sha256: dict[str, str]

    def path(self, name: str) -> Path | None:
        return self.root / name if name in IMAGE_FILES else None

    def as_dict(self) -> dict:
        return {
            "version": self.version,
            "llng_version": self.llng_version,
            "base": self.base,
            "size_bytes": sum(self.sizes.values()),
        }


def locate_image(game_root: Path) -> Path | None:
    """The folder with ``netboot.json``: the channel files lie in ``.iroh`` (or in the game folder itself)."""
    for candidate in (game_root / ".iroh", game_root):
        if (candidate / "netboot.json").is_file():
            return candidate
    return None


def load_image(folder: Path, *, verify: bool = False) -> NetbootImage:
    """Reads ``netboot.json`` and checks that the files exist with the sizes it names.

    ``verify`` also checks the SHA-256 of ``rootfs.sfs`` (slow for several GB); the client checks it again anyway.
    Raises ``ValueError`` with a stable key.
    """
    try:
        data = json.loads((folder / "netboot.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError("netboot_image_invalid") from exc
    if not isinstance(data, dict) or data.get("type") != "netboot-image" or data.get("schema_version") != 1:
        raise ValueError("netboot_image_invalid")
    version = str(data.get("version") or "")
    if not _VERSION_RE.match(version):
        raise ValueError("netboot_image_invalid")
    files = data.get("files")
    if not isinstance(files, dict):
        raise ValueError("netboot_image_invalid")
    sizes: dict[str, int] = {}
    hashes: dict[str, str] = {}
    for name in IMAGE_FILES:
        entry = files.get(name)
        if not isinstance(entry, dict):
            raise ValueError("netboot_image_invalid")
        digest = str(entry.get("sha256") or "").lower()
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("netboot_image_invalid")
        path = folder / name
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise ValueError("netboot_image_incomplete") from exc
        if size != int(entry.get("size") or -1):
            raise ValueError("netboot_image_incomplete")
        sizes[name] = size
        hashes[name] = digest
    if verify:
        hasher = hashlib.sha256()
        with (folder / "rootfs.sfs").open("rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                hasher.update(chunk)
        if hasher.hexdigest() != hashes["rootfs.sfs"]:
            raise ValueError("netboot_image_corrupt")
    return NetbootImage(
        root=folder,
        version=version,
        llng_version=str(data.get("llng_version") or ""),
        base=str(data.get("base") or ""),
        sizes=sizes,
        sha256=hashes,
    )
