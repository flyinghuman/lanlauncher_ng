"""Tests for LAN party chat and announcements (LLNG-339)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.core.party.chat import PartyChat, normalize_message
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService, RateLimiter

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class NormalizeMessageTests(unittest.TestCase):
    def test_text_is_trimmed_and_unsafe_characters_are_rejected(self) -> None:
        self.assertEqual(normalize_message("  hello   world  ", 50), "hello world")
        self.assertEqual(normalize_message("\n\nline 1\r\n  line 2 \n\n", 50), "line 1\nline 2")
        for value in ("", "   \n ", "x" * 51, "bell\u0007", "rtl‮override", "\n".join("a" * 11), None):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "party_chat_text_invalid"):
                normalize_message(value, 50)


class PartyChatTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.storage = Path(self.temp.name) / "party-chat.json"
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.registry.set_nickname(CLIENT_A, "Neo")
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.now = [1000.0]
        self.chat = self._chat()
        self.neo = self.registry.get(CLIENT_A)
        self.other = self.registry.get(CLIENT_B)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _chat(self) -> PartyChat:
        return PartyChat(
            self.service,
            self.storage,
            clock=lambda: self.now[0],
            rate_limiter=RateLimiter(rate_per_second=1, burst=2, clock=lambda: self.now[0]),
        )

    def _events(self, event_type: str) -> list[dict]:
        return [event.data for event in self.bus.wait(0, 0) if event.type == event_type]

    def test_send_broadcasts_and_persists_history(self) -> None:
        result = self.service.perform(self.neo, "chat.send", {"text": " hi all "})
        self.assertTrue(result["ok"])
        message = self._events("chat.message")[0]
        self.assertEqual(
            {key: message[key] for key in ("client_id", "nickname", "admin", "text", "ts")},
            {"client_id": CLIENT_A, "nickname": "Neo", "admin": False, "text": "hi all", "ts": 1000000},
        )
        self.assertEqual(
            self.service.perform(self.neo, "chat.send", {"text": "\u0000"})["message"],
            "party_chat_text_invalid",
        )
        # A restarted server keeps the history.
        restarted = PartyService(self.registry, PartyEventBus(), admin_identity=_admin)
        PartyChat(restarted, self.storage)
        history = restarted.perform(self.other, "chat.history", {})
        self.assertEqual([item["text"] for item in history["messages"]], ["hi all"])
        self.assertFalse(history["self_muted"])

    def test_chat_rate_limit_is_per_client(self) -> None:
        results = [self.service.perform(self.neo, "chat.send", {"text": f"m{n}"})["message"] for n in range(3)]
        self.assertEqual(results, ["ok", "ok", "party_chat_rate_limited"])
        self.assertTrue(self.service.perform(self.other, "chat.send", {"text": "me too"})["ok"])
        self.now[0] += 1.0
        self.assertTrue(self.service.perform(self.neo, "chat.send", {"text": "later"})["ok"])

    def test_admin_moderation_deletes_and_mutes(self) -> None:
        sent = self.service.perform(self.neo, "chat.send", {"text": "spam"})["chat_message"]
        self.assertEqual(
            self.service.perform(self.other, "chat.delete", {"message_id": sent["id"]})["message"],
            "party_manager_required",
        )
        self.assertTrue(self.service.perform(_admin(), "chat.delete", {"message_id": sent["id"]})["ok"])
        self.assertEqual(self._events("chat.deleted"), [{"id": sent["id"]}])
        self.assertEqual(
            self.service.perform(_admin(), "chat.delete", {"message_id": sent["id"]})["message"],
            "party_chat_message_unknown",
        )

        self.assertTrue(self.service.perform(_admin(), "chat.mute", {"client_id": CLIENT_A, "muted": True})["ok"])
        self.assertEqual(self.service.perform(self.neo, "chat.send", {"text": "hey"})["message"], "party_chat_muted")
        self.assertTrue(self.service.perform(self.neo, "chat.history", {})["self_muted"])
        self.assertEqual(
            self.service.perform(_admin(), "chat.mute", {"client_id": ADMIN_ID, "muted": True})["message"],
            "party_client_invalid",
        )
        self.assertEqual(
            self.service.perform(_admin(), "chat.mute", {"client_id": CLIENT_A, "muted": "yes"})["message"],
            "party_action_invalid",
        )
        # Mutes survive a restart until lifted.
        restarted = PartyService(self.registry, PartyEventBus(), admin_identity=_admin)
        PartyChat(restarted, self.storage)
        self.assertEqual(restarted.perform(self.neo, "chat.send", {"text": "x"})["message"], "party_chat_muted")
        self.assertTrue(self.service.perform(_admin(), "chat.mute", {"client_id": CLIENT_A, "muted": False})["ok"])
        self.now[0] += 5
        self.assertTrue(self.service.perform(self.neo, "chat.send", {"text": "back"})["ok"])
        self.assertEqual(self._events("chat.muted")[-1], {"client_id": CLIENT_A, "muted": False})

    def test_announcements_are_admin_only_and_kept_in_history(self) -> None:
        self.assertEqual(
            self.service.perform(self.neo, "announcement.send", {"text": "Pizza!"})["message"],
            "party_manager_required",
        )
        self.assertEqual(
            self.service.perform(_admin(), "announcement.send", {"text": "x", "level": "urgent"})["message"],
            "party_action_invalid",
        )
        result = self.service.perform(_admin(), "announcement.send", {"text": "Pizza is here", "level": "important"})
        self.assertTrue(result["ok"])
        posted = self._events("announcement.posted")[0]
        self.assertEqual((posted["text"], posted["level"], posted["nickname"]), ("Pizza is here", "important", "Host"))
        history = self.service.perform(self.neo, "chat.history", {})
        self.assertEqual([item["text"] for item in history["announcements"]], ["Pizza is here"])

    def test_corrupt_history_entries_are_skipped(self) -> None:
        self.storage.write_text(
            json.dumps(
                {
                    "messages": [
                        {"id": "0" * 16, "client_id": CLIENT_A, "nickname": "Neo", "text": "ok", "ts": 1},
                        {"id": "bad", "client_id": CLIENT_A, "nickname": "Neo", "text": "x", "ts": 1},
                        {"id": "1" * 16, "client_id": CLIENT_A, "nickname": "Neo", "text": "\u0007", "ts": 1},
                        "junk",
                    ],
                    "announcements": [
                        {"id": "2" * 16, "client_id": ADMIN_ID, "nickname": "Host", "text": "a", "ts": 1, "level": "loud"}
                    ],
                    "muted": ["nope", CLIENT_B],
                }
            ),
            encoding="utf-8",
        )
        service = PartyService(self.registry, PartyEventBus(), admin_identity=_admin)
        PartyChat(service, self.storage)
        history = service.perform(self.neo, "chat.history", {})
        self.assertEqual([item["text"] for item in history["messages"]], ["ok"])
        self.assertEqual(history["announcements"], [])
        self.assertEqual(history["muted"], [CLIENT_B])


if __name__ == "__main__":
    unittest.main()
