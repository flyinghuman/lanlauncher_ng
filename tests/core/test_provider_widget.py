"""The header shows a provider widget only when the provider's program is there."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.sync.resilio_provider import ResilioSyncProvider


class ProviderWidgetTests(unittest.TestCase):
    def test_resilio_reports_whether_its_program_is_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "rslsync"
            provider = ResilioSyncProvider(
                binary_path=str(binary), config_path=f"{tmp}/config.json", pid_path=f"{tmp}/pid",
                log_path=f"{tmp}/log", license_key_path=f"{tmp}/key", api_url="http://127.0.0.1:1",
                api_key="", request_timeout_seconds=1, retry_count=1, startup_retry_seconds=1,
            )
            self.assertFalse(provider.binary_available())
            binary.write_bytes(b"")
            self.assertTrue(provider.binary_available())

    def test_the_header_leaves_out_a_provider_that_is_not_installed(self) -> None:
        service = Path("src/core/service/app.py").read_text(encoding="utf-8")
        page = Path("src/frontend/app/app.js").read_text(encoding="utf-8")
        self.assertIn('"installed": installed,', service)
        self.assertIn("installed: item?.installed !== false,", page)
        self.assertIn("providerInterfaceList().filter((item) => item.installed)", page)
