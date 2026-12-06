"""Tests for LAN party food orders and flyers (LLNG-340)."""

from __future__ import annotations

import json
import tempfile

import unittest
from pathlib import Path

from src.core.party.events import PartyEventBus
from src.core.party.food import (
    DEFAULT_PASSWORD,
    LOGIN_LOCKOUT_SECONDS,
    MAX_FLYERS,
    PartyFood,
    sniff_image_type,
)
from src.core.party.hub import PartyHub
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.relay import PartyAccess, PartyRelay
from src.core.party.server import PartyLanServer
from src.core.party.service import PartyService

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 16
ORDER = {"name": "Neo", "number": "23a", "quantity": 2, "size": "32 cm", "wishes": "Knobi, keine Ananas", "price_cents": 850}


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class SniffTests(unittest.TestCase):
    def test_image_types_come_from_signatures(self) -> None:
        self.assertEqual(sniff_image_type(PNG), "image/png")
        self.assertEqual(sniff_image_type(JPEG), "image/jpeg")
        self.assertEqual(sniff_image_type(WEBP), "image/webp")
        for data in (b"", b"<svg onload=alert(1)>", b"GIF89a....", b"RIFF\x00\x00\x00\x00WAVE"):
            self.assertEqual(sniff_image_type(data), "")


class PartyFoodTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.now = [1000.0]
        self.food = PartyFood(self.service, self.state_dir, clock=lambda: self.now[0])
        self.a = self.registry.get(CLIENT_A)
        self.b = self.registry.get(CLIENT_B)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def act(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def _events(self, event_type: str) -> list[dict]:
        return [event.data for event in self.bus.wait(0, 0) if event.type == event_type]

    def test_login_with_default_password_and_lockout(self) -> None:
        self.assertEqual(self.act(self.a, "food.open")["message"], "party_food_admin_required")
        for _ in range(5):
            self.assertEqual(self.act(self.a, "food.login", {"password": "nope"})["message"], "party_food_password_wrong")
        self.assertEqual(
            self.act(self.a, "food.login", {"password": DEFAULT_PASSWORD})["message"], "party_food_login_locked"
        )
        # Another client is not affected, and the lock ends after the window.
        self.assertTrue(self.act(self.b, "food.login", {"password": DEFAULT_PASSWORD})["food"]["is_food_admin"])
        self.now[0] += LOGIN_LOCKOUT_SECONDS
        result = self.act(self.a, "food.login", {"password": DEFAULT_PASSWORD})
        self.assertTrue(result["food"]["is_food_admin"])
        self.assertTrue(self.act(self.a, "food.open")["ok"])
        self.assertFalse(self.act(self.a, "food.logout")["food"]["is_food_admin"])
        self.assertEqual(self.act(self.a, "food.close")["message"], "party_food_admin_required")
        stored = (self.state_dir / "party-food.json").read_text(encoding="utf-8")
        self.assertNotIn(DEFAULT_PASSWORD, stored)

    def test_only_the_server_changes_the_password_and_sessions_end(self) -> None:
        self.act(self.a, "food.login", {"password": DEFAULT_PASSWORD})
        self.assertEqual(self.act(self.a, "food.set_password", {"password": "pizza123"})["message"], "party_admin_required")
        for bad in ("abc", " spaced ", "x" * 65, 5):
            self.assertEqual(self.act(_admin(), "food.set_password", {"password": bad})["message"], "party_food_password_invalid")
        self.assertTrue(self.act(_admin(), "food.set_password", {"password": "pizza123"})["ok"])
        self.assertFalse(self.act(self.a, "food.state")["food"]["is_food_admin"])
        self.assertEqual(self.act(self.a, "food.login", {"password": DEFAULT_PASSWORD})["message"], "party_food_password_wrong")
        self.assertTrue(self.act(self.a, "food.login", {"password": "pizza123"})["ok"])
        # The server machine is always a food admin.
        self.assertTrue(self.act(_admin(), "food.state")["food"]["is_food_admin"])

    def test_players_order_edit_and_delete_only_while_open(self) -> None:
        self.assertEqual(self.act(self.a, "food.order_add", ORDER)["message"], "party_food_closed")
        self.act(_admin(), "food.open")
        order = self.act(self.a, "food.order_add", ORDER)["order"]
        self.assertEqual((order["client_id"], order["quantity"], order["price_cents"], order["paid"]), (CLIENT_A, 2, 850, False))
        # Ordering for a neighbour: another name, same device.
        self.assertTrue(self.act(self.a, "food.order_add", {**ORDER, "name": "Trinity", "quantity": 1})["ok"])
        for field, value, key in (
            ("quantity", 0, "party_food_quantity_invalid"),
            ("quantity", "2", "party_food_quantity_invalid"),
            ("price_cents", -1, "party_food_price_invalid"),
            ("price_cents", 8.5, "party_food_price_invalid"),
            ("name", "", "party_food_name_invalid"),
            ("number", "", "party_food_number_invalid"),
            ("wishes", "x" * 201, "party_food_wishes_invalid"),
            ("size", "bad‮size", "party_food_size_invalid"),
        ):
            with self.subTest(field=field, value=value):
                self.assertEqual(self.act(self.a, "food.order_add", {**ORDER, field: value})["message"], key)
        updated = self.act(self.a, "food.order_update", {**ORDER, "id": order["id"], "wishes": "extra Kräuter"})
        self.assertEqual(updated["order"]["wishes"], "extra Kräuter")
        self.assertEqual(
            self.act(self.b, "food.order_update", {**ORDER, "id": order["id"]})["message"], "party_food_admin_required"
        )
        self.assertEqual(self.act(self.b, "food.order_delete", {"id": order["id"]})["message"], "party_food_admin_required")
        # Players see only their own entries.
        self.assertEqual(len(self.act(self.a, "food.state")["food"]["orders"]), 2)
        self.assertEqual(self.act(self.b, "food.state")["food"]["orders"], [])

        self.act(_admin(), "food.close")
        self.assertEqual(self.act(self.a, "food.order_delete", {"id": order["id"]})["message"], "party_food_closed")
        self.assertEqual(
            self.act(self.a, "food.order_update", {**ORDER, "id": order["id"]})["message"], "party_food_closed"
        )
        self.assertIn({"status": "closed", "by": "Host"}, self._events("food.status"))

    def test_food_admin_fixes_entries_marks_paid_and_resets(self) -> None:
        self.act(_admin(), "food.open")
        first = self.act(self.a, "food.order_add", ORDER)["order"]
        second = self.act(self.b, "food.order_add", {**ORDER, "name": "Zed"})["order"]
        self.act(_admin(), "food.close")
        self.act(self.b, "food.login", {"password": DEFAULT_PASSWORD})
        self.assertTrue(self.act(self.b, "food.order_update", {**ORDER, "id": first["id"], "number": "24"})["ok"])
        self.assertTrue(self.act(self.b, "food.order_paid", {"ids": [first["id"], second["id"]], "paid": True})["ok"])
        self.assertEqual(self.act(self.b, "food.order_paid", {"id": "x" * 16, "paid": True})["message"], "party_food_order_unknown")
        overview = self.act(self.b, "food.state")["food"]["orders"]
        self.assertEqual([(item["number"], item["paid"]) for item in overview], [("24", True), ("23a", True)])
        self.assertTrue(self.act(self.b, "food.order_delete", {"id": second["id"]})["ok"])

        self.assertTrue(self.act(self.b, "food.set_notice", {"notice": "2 € Liefergebühr pro Eintrag", "fee_cents": 200})["ok"])
        self.assertEqual(self._events("food.notice")[-1], {"notice": "2 € Liefergebühr pro Eintrag", "fee_cents": 200, "by": "Player-CCCC"})
        self.assertEqual(self.act(self.b, "food.set_notice", {"notice": "", "fee_cents": -5})["message"], "party_food_price_invalid")
        state = self.act(self.a, "food.state")["food"]
        self.assertEqual((state["notice"], state["fee_cents"]), ("2 € Liefergebühr pro Eintrag", 200))

        self.assertEqual(self.act(self.a, "food.reset")["message"], "party_food_admin_required")
        self.assertTrue(self.act(self.b, "food.reset")["ok"])
        state = self.act(self.b, "food.state")["food"]
        self.assertEqual((state["orders"], state["notice"], state["fee_cents"], state["status"]), ([], "", 0, "closed"))
        self.assertGreater(len(self._events("food.changed")), 5)

    def test_flyers_upload_replace_move_delete_and_persist(self) -> None:
        self.assertEqual(self.service.upload(self.a, "flyers", PNG, {})["message"], "party_food_admin_required")
        self.act(self.a, "food.login", {"password": DEFAULT_PASSWORD})
        self.assertEqual(self.service.upload(self.a, "flyers", b"<svg/>", {})["message"], "party_food_flyer_type_invalid")
        first = self.service.upload(self.a, "flyers", PNG, {})["flyer"]["id"]
        second = self.service.upload(self.a, "flyers", JPEG, {})["flyer"]["id"]
        self.assertEqual(self.service.download(self.b, "flyers", first), (PNG, "image/png"))
        self.assertIsNone(self.service.download(self.b, "flyers", "../../etc/passwd"))

        replaced = self.service.upload(self.a, "flyers", WEBP, {"replace": first})["flyer"]["id"]
        self.assertNotEqual(replaced, first)
        self.assertIsNone(self.service.download(self.b, "flyers", first))
        self.assertFalse(any(path.name.startswith(first) for path in (self.state_dir / "party-food-flyers").iterdir()))
        self.assertEqual(self.service.upload(self.a, "flyers", PNG, {"replace": "f" * 16})["message"], "party_food_flyer_unknown")

        self.assertTrue(self.act(self.a, "food.flyer_move", {"id": second, "direction": -1})["ok"])
        ids = [item["id"] for item in self.act(self.b, "food.state")["food"]["flyers"]]
        self.assertEqual(ids, [second, replaced])
        self.assertEqual(self.act(self.a, "food.flyer_move", {"id": second, "direction": 2})["message"], "party_action_invalid")

        restarted = PartyService(self.registry, PartyEventBus(), admin_identity=_admin)
        PartyFood(restarted, self.state_dir)
        self.assertEqual([item["id"] for item in restarted.perform(self.b, "food.state", {})["food"]["flyers"]], ids)
        self.assertEqual(restarted.download(self.b, "flyers", replaced), (WEBP, "image/webp"))

        self.assertTrue(self.act(self.a, "food.flyer_delete", {"id": second})["ok"])
        self.assertTrue(self.act(self.a, "food.reset", {"flyers": True})["ok"])
        self.assertEqual(self.act(self.b, "food.state")["food"]["flyers"], [])
        self.assertEqual(list((self.state_dir / "party-food-flyers").iterdir()), [])

    def test_flyer_limit(self) -> None:
        for _ in range(MAX_FLYERS):
            self.assertTrue(self.service.upload(_admin(), "flyers", PNG, {})["ok"])
        self.assertEqual(self.service.upload(_admin(), "flyers", PNG, {})["message"], "party_food_flyer_limit")


class FoodOverLanTests(unittest.TestCase):
    """Flyer upload and download through the real LAN listener and relay."""

    def test_client_uploads_and_downloads_flyers_through_the_relay(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            registry = PartyClientRegistry(None, admin_identity=_admin)
            token = registry.issue(CLIENT_A)
            service = PartyService(registry, PartyEventBus(), admin_identity=_admin)
            PartyFood(service, Path(tmp))
            server = PartyLanServer(service, host="127.0.0.1", port=0, heartbeat_seconds=0.2)
            server.start()
            self.addCleanup(server.close)
            relay = PartyRelay(PartyEventBus(), heartbeat_seconds=0.2)
            self.addCleanup(relay.close)
            relay.configure(PartyAccess("srv", "127.0.0.1", server.port, token))

            self.assertEqual(relay.upload("flyers", PNG, {})["message"], "party_food_admin_required")
            self.assertTrue(relay.post_action("food.login", {"password": DEFAULT_PASSWORD})["ok"])
            flyer_id = relay.upload("flyers", JPEG, {})["flyer"]["id"]
            self.assertEqual(relay.download("flyers", flyer_id), (JPEG, "image/jpeg"))
            self.assertIsNone(relay.download("flyers", "0" * 16))
            self.assertEqual(relay.upload("flyers", b"", {})["message"], "party_food_flyer_too_large")


class HubFoodTests(unittest.TestCase):
    def test_client_hub_caches_downloads_and_rejects_non_images(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host", host="127.0.0.1", port=0)
            self.addCleanup(hub.close)
            hub.refresh("client")
            calls = []

            def download(kind, item_id):
                calls.append(item_id)
                return {"aaaaaaaaaaaaaaaa": (PNG, "text/html"), "bbbbbbbbbbbbbbbb": (b"<html>", "image/png")}.get(item_id)

            hub.relay.download = download
            self.assertEqual(hub.download("flyers", "a" * 16), (PNG, "image/png"))
            self.assertEqual(hub.download("flyers", "a" * 16), (PNG, "image/png"))
            self.assertEqual(calls, ["a" * 16])
            self.assertIsNone(hub.download("flyers", "b" * 16))
            hub.refresh("off")
            self.assertIsNone(hub.download("flyers", "a" * 16))
            self.assertEqual(hub.upload("flyers", PNG, {})["message"], "party_disabled")

    def test_server_hub_uploads_as_admin(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            hub = PartyHub(Path(tmp), device_id=lambda: ADMIN_ID, nickname=lambda: "Host", host="127.0.0.1", port=0)
            self.addCleanup(hub.close)
            hub.refresh("server")
            flyer_id = hub.upload("flyers", PNG, {})["flyer"]["id"]
            self.assertEqual(hub.download("flyers", flyer_id), (PNG, "image/png"))
            stored = json.loads((Path(tmp) / "party-food.json").read_text(encoding="utf-8"))
            self.assertEqual(stored["flyers"], [{"id": flyer_id, "type": "image/png"}])



if __name__ == "__main__":
    unittest.main()
