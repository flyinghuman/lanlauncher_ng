"""Install script resolution and install-check rules."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class InstallScriptInfo:
    game_id: str
    platform: str
    exists: bool
    path: str


class InstallSupport:
    def __init__(self, scripts_root: str):
        self._scripts_root = Path(scripts_root)

    def install_script_for(self, game_id: str, platform_name: str) -> InstallScriptInfo:
        extension = ".ps1" if platform_name == "windows" else ".sh"
        candidate = self._scripts_root / platform_name / f"{game_id}{extension}"
        if not candidate.exists():
            candidate = self._scripts_root / platform_name / f"install-game{extension}"

        return InstallScriptInfo(
            game_id=game_id,
            platform=platform_name,
            exists=candidate.exists(),
            path=str(candidate),
        )
