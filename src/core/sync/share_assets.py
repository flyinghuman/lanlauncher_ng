"""Put the files a game needs next to its installation out of its channel folder.

The channel folder (``<game>/.iroh``) stays as it is, it is what other computers download.
The archive is unpacked from there; only the editable files and launch scripts are copied.
"""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path, PurePosixPath

from src.core.sync.ouisync_repository import _metadata_launch_names, _safe_entry_name

_LEGACY_SCRIPTS = ("game_start.cmd", "game_start.sh", "server_start.cmd", "server_start.sh")


def copy_channel_assets(
    channel_dir: Path,
    game_directory: Path,
    *,
    game_id: str,
    editable_files: tuple[str, ...] = (),
) -> list[str]:
    channel_dir, game_directory = Path(channel_dir), Path(game_directory)
    try:
        metadata = json.loads((channel_dir / "metadata.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        metadata = {}
    found = metadata.get("game_id") if isinstance(metadata, dict) else ""
    if found and str(found).casefold() != str(game_id).casefold():
        raise ValueError("share_game_id_mismatch")
    names = {_safe_entry_name(name) for name in editable_files}
    names |= _metadata_launch_names(channel_dir)
    names |= {name for name in _LEGACY_SCRIPTS if (channel_dir / name).is_file()}
    copied = []
    for name in sorted(names):
        relative = PurePosixPath(_safe_entry_name(name)).parts
        source = channel_dir.joinpath(*relative)
        if not source.is_file() or source.is_symlink():
            continue
        target = game_directory.joinpath(*relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.{uuid.uuid4().hex}.tmp")
        shutil.copy2(source, temporary)
        os.replace(temporary, target)
        copied.append(name)
    return copied
