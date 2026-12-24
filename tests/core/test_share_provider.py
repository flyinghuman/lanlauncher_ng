from __future__ import annotations

import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from src.core.sync.share_provider import ShareError, ShareSyncProvider, channel_name

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "llng1:" + "ab" * 64

# Answers like the daemon, writes every command to "commands.jsonl" next to it.
FAKE_DAEMON = r"""
import json, sys, pathlib
log = pathlib.Path(__file__).with_name("commands.jsonl")
channels = {}
for line in sys.stdin:
    command = json.loads(line)
    with log.open("a") as handle:
        handle.write(line)
    reply = {"id": command["id"], "ok": True}
    name = command.get("name")
    if command["cmd"] == "node":
        reply["node"] = "node"
    elif command["cmd"] == "subscribe":
        channels[name] = {"name": name, "phase": "complete", "total_bytes": 10,
                          "done_bytes": 10, "downloaded": 10, "uploaded": 0,
                          "peers": [{"id": "aa", "connected": True}, {"id": "bb", "connected": False}]}
    elif command["cmd"] == "publish":
        reply["token"] = "llng1:" + "cd" * 64
    elif command["cmd"] == "status":
        reply["channels"] = list(channels.values())
    elif command["cmd"] == "hold" and name in channels:
        channels[name].update(revision=1, held=True)
        reply["revision"] = 1
    elif command["cmd"] == "release":
        channels[name]["held"] = False
    elif command["cmd"] == "hold" and name not in channels:
        reply = {"id": command["id"], "ok": False, "error": "channel_incomplete"}
    elif command["cmd"] == "pause" and name not in channels:
        reply = {"id": command["id"], "ok": False, "error": "unknown_channel"}
    print(json.dumps(reply), flush=True)
"""


# Answers "status" slowly once released by a marker file, to model a busy program.
SLOW_STATUS_DAEMON = FAKE_DAEMON.replace(
    '    elif command["cmd"] == "status":\n        reply["channels"] = list(channels.values())',
    '    elif command["cmd"] == "status":\n        import time\n        if pathlib.Path(__file__).with_name("slow").exists():\n            time.sleep(1.5)\n        reply["channels"] = list(channels.values())',
)


class ShareProviderTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        script = self.root / "daemon.py"
        script.write_text(FAKE_DAEMON, encoding="utf-8")
        self.command = [sys.executable, str(script)]
        self.folder = str(self.root / "game" / ".iroh")

    def provider(self) -> ShareSyncProvider:
        provider = ShareSyncProvider(
            binary_path="missing",
            state_dir="state",
            log_path="share.log",
            repo_root=str(self.root),
            command=self.command,
        )
        self.addCleanup(provider.stop)
        return provider

    def commands(self) -> list[dict]:
        log = self.root / "commands.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()]

    def test_subscriptions_are_repeated_after_a_restart(self) -> None:
        first = self.provider()
        self.assertTrue(first.start().running)
        self.assertEqual(first.ensure_folder_synced(self.folder, TOKEN), (True, "ok"))
        first.stop()

        second = self.provider()
        second.start()
        self.assertTrue(second.download_ready(self.folder))
        subscribes = [c for c in self.commands() if c["cmd"] == "subscribe"]
        self.assertEqual(len(subscribes), 2)
        self.assertEqual(subscribes[-1]["name"], channel_name(self.folder))
        self.assertEqual(subscribes[-1]["token"], TOKEN)

    def test_a_slow_status_reply_does_not_hold_up_the_other_askers(self) -> None:
        # LLNG-542: every request of the window asks for the status; behind a slow reply they
        # queued up and used all of the browser's connections to the launcher.
        script = self.root / "daemon.py"
        script.write_text(SLOW_STATUS_DAEMON, encoding="utf-8")
        provider = self.provider()
        provider.start()
        provider.ensure_folder_synced(self.folder, TOKEN)
        self.assertIsNotNone(provider.channel_status(self.folder))  # the answer to keep
        (self.root / "slow").write_text("1")
        provider._status_at = 0.001  # stale, but not "never asked"
        first = threading.Thread(target=provider.channel_status, args=(self.folder,))
        first.start()
        time.sleep(0.3)
        began = time.monotonic()
        stale = provider.channel_status(self.folder)
        self.assertLess(time.monotonic() - began, 0.5)
        self.assertEqual(stale["phase"], "complete")
        first.join(5)

    def test_the_program_is_started_with_a_lower_priority(self) -> None:
        provider = self.provider()
        with patch("src.core.sync.share_provider.process_priority.lower") as lower:
            provider.start()
        lower.assert_called_once()

    def test_channels_count_connected_peers_and_list_all(self) -> None:
        provider = self.provider()
        provider.start()
        provider.ensure_folder_synced(self.folder, TOKEN)
        provider._status_at = 0.0
        channel = provider.channels()[0]
        self.assertEqual(channel["peers"], 1)
        self.assertEqual([peer["id"] for peer in channel["peer_list"]], ["aa", "bb"])

    def test_program_stays_off_while_the_start_is_held(self) -> None:
        provider = self.provider()
        provider.hold_start()
        self.assertFalse(provider.start().running)
        self.assertFalse((self.root / "commands.jsonl").exists())
        provider.release_start()
        self.assertTrue(provider.status().running)

    def test_paused_channel_stays_paused_after_a_restart(self) -> None:
        first = self.provider()
        first.start()
        first.ensure_folder_synced(self.folder, TOKEN)
        self.assertEqual(first.pause_folder_sync(self.folder), (True, "ok"))
        self.assertFalse(first.folder_sync_status(self.folder)["active"])
        first.stop()
        second = self.provider()
        second.start()
        second.node_id()
        self.assertEqual(sum(c["cmd"] == "subscribe" for c in self.commands()), 1)

    def test_invalid_token_and_unknown_folder(self) -> None:
        provider = self.provider()
        provider.start()
        self.assertEqual(
            provider.ensure_folder_synced(self.folder, "secret"),
            (False, "share_invalid_token"),
        )
        self.assertEqual(
            provider.remove_folder_sync(self.folder),
            (True, "share_channel_not_found"),
        )
        with self.assertRaisesRegex(ShareError, "share_channel_incomplete"):
            provider.run_with_held_folder(self.folder, lambda path: path)

    def test_hold_is_released_when_the_callback_fails(self) -> None:
        provider = self.provider()
        provider.start()
        provider.ensure_folder_synced(self.folder, TOKEN)

        def fail(path: Path) -> None:
            raise ValueError(str(path))

        with self.assertRaises(ValueError):
            provider.run_with_held_folder(self.folder, fail)
        self.assertEqual(self.commands()[-1]["cmd"], "release")

    def test_a_network_pause_during_a_hold_is_applied_afterwards(self) -> None:
        provider = self.provider()
        provider.start()
        provider.ensure_folder_synced(self.folder, TOKEN)
        provider.run_with_held_folder(self.folder, lambda _path: provider.set_network_paused(True))
        self.assertEqual([command["cmd"] for command in self.commands()][-2:], ["release", "pause"])

    def test_missing_binary_is_reported(self) -> None:
        provider = ShareSyncProvider(
            binary_path="missing",
            state_dir="state",
            log_path="share.log",
            repo_root=str(self.root),
        )
        status = provider.start()
        self.assertEqual((status.state, status.last_error), ("failed", "share_binary_missing"))


def _built_binary() -> Path | None:
    name = "llng-share.exe" if sys.platform == "win32" else "llng-share"
    path = ROOT / "native" / "llng-share" / "target" / "release" / name
    return path if path.is_file() else None


@unittest.skipIf(_built_binary() is None, "llng-share is not built")
class ShareProgramTests(unittest.TestCase):
    """The provider against the real program, on this computer only."""

    def test_publish_download_hold_and_remove(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            def provider(name: str) -> tuple[ShareSyncProvider, int]:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                    probe.bind(("127.0.0.1", 0))
                    port = probe.getsockname()[1]
                made = ShareSyncProvider(
                    binary_path=str(_built_binary()),
                    state_dir=name,
                    log_path=f"{name}.log",
                    repo_root=temporary,
                    listen_port=port,
                    network="lan",
                )
                self.assertTrue(made.start().running, made.status().last_error)
                return made, port

            seed, port = provider("seed")
            leech, _ = provider("leech")
            try:
                source, target = root / "source", root / "target"
                source.mkdir()
                (source / "game.bin").write_bytes(b"x" * 100_000)
                token = seed.publish_folder(str(source))
                leech.set_seeds([{"id": seed.node_id(), "addrs": [f"127.0.0.1:{port}"]}])
                self.assertEqual(leech.ensure_folder_synced(str(target), token), (True, "ok"))
                deadline = time.monotonic() + 40
                while not leech.download_ready(str(target)):
                    self.assertLess(time.monotonic(), deadline, leech.debug_logs())
                    time.sleep(0.2)
                size = leech.run_with_held_folder(
                    str(target), lambda path: (path / "game.bin").stat().st_size
                )
                self.assertEqual(size, 100_000)
                self.assertEqual(leech.folder_sync_status(str(target))["progress_percent"], 100)
                self.assertEqual(leech.remove_folder_sync(str(target)), (True, "removed"))
            finally:
                leech.stop()
                seed.stop()


if __name__ == "__main__":
    unittest.main()
