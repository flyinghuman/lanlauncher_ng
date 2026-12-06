"""Tests for the LAN party info pages (LLNG-343)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.party.admin import PartyAdmin
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.pages import CONTENT_MAX_LENGTH, MAX_PAGES, PartyPages
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.server import PartyLanServer
from src.core.party.service import PartyService

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class PartyPagesTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state_dir = Path(temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_server)
        self.token = self.registry.issue(CLIENT_A)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_server)
        self.admin = PartyAdmin(self.service, None)
        self.pages = PartyPages(self.service, self.state_dir)
        self.a = self.registry.get(CLIENT_A)

    def act(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def save(self, title="WLAN", content="Passwort: **geheim**", client=None, **extra) -> dict:
        return self.act(client or _server(), "pages.save", {"title": title, "content": content, **extra})

    def test_everyone_reads_only_admins_write(self) -> None:
        for name in ("pages.save", "pages.delete", "pages.move"):
            self.assertEqual(self.act(self.a, name)["message"], "party_manager_required", name)
        self.save()
        state = self.act(self.a, "pages.state")
        self.assertFalse(state["can_edit"])
        self.assertEqual((state["pages"][0]["title"], state["pages"][0]["editor"]), ("WLAN", "Host"))
        self.act(_server(), "admin.set_password", {"password": "geheim123"})
        self.act(self.a, "admin.login", {"password": "geheim123"})
        self.assertTrue(self.act(self.a, "pages.state")["can_edit"])
        self.assertTrue(self.save("Regeln", client=self.a)["ok"])

    def test_changes_are_announced_persisted_and_reordered(self) -> None:
        first = self.save("A")["page"]["id"]
        second = self.save("B")["page"]["id"]
        self.assertTrue(self.act(_server(), "pages.move", {"id": second, "step": -1})["ok"])
        titles = [page["title"] for page in PartyPages(self.service, self.state_dir)._pages]  # noqa: SLF001
        self.assertEqual(titles, ["B", "A"])
        self.assertTrue(self.act(_server(), "pages.delete", {"id": first})["ok"])
        events = [event.data for event in self.bus.wait(0, 0) if event.type == "pages.changed"]
        self.assertEqual([event["revision"] for event in events], [1, 2, 3, 4])
        self.assertEqual(self.act(_server(), "pages.delete", {"id": first})["message"], "party_pages_unknown")

    def test_a_second_editor_cannot_silently_overwrite(self) -> None:
        page = self.save()["page"]
        update = {"id": page["id"], "base_revision": page["revision"]}
        self.assertTrue(self.save(content="neu", **update)["ok"])
        self.assertEqual(self.save(content="alt", **update)["message"], "party_pages_conflict")
        self.assertEqual(self.act(self.a, "pages.state")["pages"][0]["content"], "neu")

    def test_input_is_validated(self) -> None:
        for title in ("", "x" * 61, "a‮b", None):
            self.assertEqual(self.save(title)["message"], "party_pages_title_invalid", repr(title))
        self.assertEqual(self.save(content="x" * (CONTENT_MAX_LENGTH + 1))["message"], "party_pages_content_too_long")
        for content in ("a\x00b", "evil‮txt", 5):
            self.assertEqual(self.save(content=content)["message"], "party_pages_content_invalid", repr(content))
        self.assertTrue(self.save(content="a\r\n\tb \U0001f468‍\U0001f4bb <b>kein html</b>")["ok"])
        for _ in range(MAX_PAGES - 1):
            self.save()
        self.assertEqual(self.save()["message"], "party_pages_limit_reached")

    def test_long_pages_cross_the_lan_for_admins_only(self) -> None:
        server = PartyLanServer(self.service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
        server.start()
        self.addCleanup(server.close)
        relay = PartyRelay(PartyEventBus(), heartbeat_seconds=0.2)
        self.addCleanup(relay.close)
        relay.configure(PartyAccess("srv", "127.0.0.1", server.port, self.token))
        payload = {"title": "Lang", "content": "ü" * CONTENT_MAX_LENGTH}
        self.assertEqual(relay.post_action("pages.save", payload)["message"], "party_request_too_large")
        self.act(_server(), "admin.set_password", {"password": "geheim123"})
        relay.post_action("admin.login", {"password": "geheim123"})
        self.assertTrue(relay.post_action("pages.save", payload)["ok"])
        self.assertEqual(len(relay.post_action("pages.state")["pages"][0]["content"]), CONTENT_MAX_LENGTH)


if __name__ == "__main__":
    unittest.main()
