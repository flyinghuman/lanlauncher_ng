"""Windows makes the firewall rules before llng-share first listens (LLNG-469)."""

from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from src.core.service.app import Application


class ShareFirewallStartTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.events: list[str] = []
        self.programs = ["llng-share.exe"]
        self.pending = False

        def release() -> None:
            self.events.append("release")

        share = SimpleNamespace(hold_start=lambda: self.events.append("hold"), release_start=release)
        adapter = SimpleNamespace(
            platform_name=lambda: "windows",
            firewall_status=lambda _rules: {"active": True, "programs": self.programs},
            firewall_open=lambda _rules: self.events.append("rules") or SimpleNamespace(message="ok"),
        )
        cleanup = SimpleNamespace(
            system_pending=lambda: self.pending,
            run_system=lambda: self.events.append("cleanup"),
        )
        self.app = SimpleNamespace(
            _share_provider=lambda: share,
            _state=SimpleNamespace(platform_adapter=adapter),
            _ouisync_cleanup=cleanup,
            _firewall_rules=lambda: [],
            _apply_all_extra_sync_items=lambda: self.events.append("extras"),
            _firewall_asked_path=Path(temporary.name) / "share" / "firewall-asked",
        )

    def prepare(self) -> list[str]:
        self.events.clear()
        Application._prepare_share_start(self.app)
        for thread in threading.enumerate():
            if thread.name == "share-firewall":
                thread.join(5)
        return list(self.events)

    def test_missing_rule_is_added_before_the_program_starts_and_asked_once(self) -> None:
        self.assertEqual(self.prepare(), ["hold", "rules", "release", "extras"])
        self.assertEqual(self.prepare(), [])

    def test_nothing_happens_when_the_rule_is_there(self) -> None:
        self.programs = []
        self.assertEqual(self.prepare(), [])

    def test_switch_from_ouisync_uses_the_one_prompt_of_the_cleanup(self) -> None:
        self.pending = True
        self.assertEqual(self.prepare(), ["hold", "cleanup", "release", "extras"])


if __name__ == "__main__":
    unittest.main()
