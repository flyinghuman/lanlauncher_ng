"""Progress of a running install (LLNG-463)."""

import io
import os
import tarfile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.core.launcher.game_manager import GameLifecycleManager


def _manager(root: Path) -> GameLifecycleManager:
    manager = GameLifecycleManager.__new__(GameLifecycleManager)
    manager._library_path = str(root)
    manager._install_progress = {}
    manager._platform = SimpleNamespace(platform_name=lambda: "linux")
    return manager


class UnrarOutputTests(unittest.TestCase):
    def _run(self, data: bytes) -> tuple[list[str], list[int]]:
        with tempfile.TemporaryDirectory() as directory:
            manager = _manager(Path(directory))
            lines: list[str] = []
            percents: list[int] = []
            read, write = os.pipe()
            os.write(write, data)
            os.close(write)
            with os.fdopen(read, "r", encoding="utf-8") as stdout:
                manager._stream_process_output(
                    SimpleNamespace(stdout=stdout), None, lines, percents.append
                )
            return lines, percents

    def test_overall_percentage_is_reported_and_removed_from_the_console(self) -> None:
        data = (
            b"\nExtracting  local/100% fun.bin      \b\b\b\b 12%\b\b\b\b 57%\b\b\b\b\b  OK \n"
            b"Extracting  local/big.bin      \b\b\b\b 98%\b\b\b\b\b  OK \nAll OK\n"
        )
        lines, percents = self._run(data)
        self.assertEqual(percents[-1], 98)
        self.assertEqual(percents, sorted(percents))
        self.assertNotIn(100, percents)
        self.assertEqual(lines[0], "Extracting  local/100% fun.bin        OK")
        self.assertFalse(any("\b" in line for line in lines))

    def test_percentage_split_between_two_reads(self) -> None:
        data = b"x" * 4094 + b"\b 42%\n"
        _lines, percents = self._run(data)
        self.assertEqual(percents, [42])


class TarProgressTests(unittest.TestCase):
    def test_tar_extraction_reports_the_position_in_the_archive(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / "demo"
            game.mkdir()
            archive = game / "demo.tar.gz"
            payload = os.urandom(3 * 1024 * 1024)
            with tarfile.open(archive, "w:gz") as tar:
                member = tarfile.TarInfo("big.bin")
                member.size = len(payload)
                tar.addfile(member, io.BytesIO(payload))
            percents: list[int] = []
            ok, detail = _manager(root)._extract_tar_gz_safely(
                archive, game / "local", None, percents.append
            )
            self.assertTrue(ok, detail)
            self.assertEqual(percents, sorted(percents))
            self.assertLess(percents[0], 60)
            self.assertGreaterEqual(percents[-1], 99)
            self.assertEqual((game / "local" / "big.bin").read_bytes(), payload)


class PhaseTests(unittest.TestCase):
    def test_phase_is_known_while_installing_and_cleared_afterwards(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            manager = _manager(Path(directory))
            seen: list[dict] = []

            def steps(game_id, _callback, _source):
                seen.append(manager.install_progress(game_id))
                manager._set_install_progress(game_id, "extracting", 130)
                seen.append(manager.install_progress(game_id))
                raise OSError("boom")

            manager._extract_archive_steps = steps
            with self.assertRaises(OSError):
                manager.install("demo")
            self.assertEqual(seen[0], {"install_phase": "preparing", "install_percent": None})
            self.assertEqual(seen[1], {"install_phase": "extracting", "install_percent": 100})
            self.assertEqual(
                manager.install_progress("demo"),
                {"install_phase": "", "install_percent": None},
            )

class StagingCheckTests(unittest.TestCase):
    """A tar.gz is read once; its version is checked before anything is moved (LLNG-464)."""

    def test_rejected_version_leaves_the_game_folder_untouched(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game = root / "demo"
            game.mkdir()
            archive = game / "demo.tar.gz"
            with tarfile.open(archive, "w:gz") as tar:
                member = tarfile.TarInfo("file.txt")
                member.size = 2
                tar.addfile(member, io.BytesIO(b"hi"))
            ok, detail = _manager(root)._extract_tar_gz_safely(
                archive, game / "local", None, None, lambda _staging: "archive_version_mismatch"
            )
            self.assertEqual((ok, detail), (False, "archive_version_mismatch"))
            self.assertFalse((game / "local").exists())


if __name__ == "__main__":
    unittest.main()
