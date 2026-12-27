"""Tests for the LAN party drinks and cash tally sheet (LLNG-341)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.party.events import PartyEventBus
from src.core.party.food import DEFAULT_PASSWORD, PartyFood
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tally import UNDO_SECONDS, PartyTally

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENT_A = "BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB-BBBBBBB"
CLIENT_B = "CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC-CCCCCCC"


def _admin() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class PartyTallyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_admin)
        self.now = [1000.0]
        self.food = PartyFood(self.service, self.state_dir)
        PartyTally(self.service, self.food, self.state_dir, clock=lambda: self.now[0])
        self.a = self.registry.get(CLIENT_A)
        self.b = self.registry.get(CLIENT_B)
        self.cola = self.act(_admin(), "tally.item_save", {"name": "Cola", "price_cents": 150})["item"]

    def tearDown(self) -> None:
        self.temp.cleanup()

    def act(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def test_items_are_managed_by_food_admins(self) -> None:
        self.assertEqual(self.act(self.a, "tally.item_save", {"name": "Bier", "price_cents": 200})["message"], "party_food_admin_required")
        self.act(self.a, "food.login", {"password": DEFAULT_PASSWORD})
        beer = self.act(self.a, "tally.item_save", {"name": "Bier", "price_cents": 200})["item"]
        self.assertEqual(self.act(self.a, "tally.item_save", {"name": "bier", "price_cents": 1})["message"], "party_tally_item_exists")
        for payload, key in (
            ({"name": "", "price_cents": 1}, "party_tally_item_invalid"),
            ({"name": "Wasser", "price_cents": -1}, "party_food_price_invalid"),
            ({"name": "Wasser", "price_cents": 1, "active": "yes"}, "party_action_invalid"),
            ({"id": "f" * 16, "name": "Wasser", "price_cents": 1}, "party_tally_item_unknown"),
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.act(self.a, "tally.item_save", payload)["message"], key)
        updated = self.act(self.a, "tally.item_save", {"id": beer["id"], "name": "Bier 0,5", "price_cents": 250, "active": False})
        self.assertEqual((updated["item"]["name"], updated["item"]["active"]), ("Bier 0,5", False))
        self.assertTrue(self.act(self.a, "tally.item_delete", {"id": beer["id"]})["ok"])
        self.assertEqual([item["name"] for item in self.act(self.b, "tally.state")["tally"]["items"]], ["Cola"])

    def test_players_tally_for_any_name_and_undo_briefly(self) -> None:
        entry = self.act(self.a, "tally.add", {"name": "Neo", "item_id": self.cola["id"], "quantity": 2})["entry"]
        self.assertEqual((entry["item_name"], entry["price_cents"], entry["quantity"]), ("Cola", 150, 2))
        self.act(self.a, "tally.add", {"name": "Trinity", "item_id": self.cola["id"]})
        self.assertEqual(self.act(self.a, "tally.add", {"name": "Neo", "item_id": "x" * 16})["message"], "party_tally_item_unknown")
        self.assertEqual(self.act(self.a, "tally.add", {"name": "Neo", "item_id": self.cola["id"], "quantity": 11})["message"], "party_food_quantity_invalid")
        # A later price change does not rewrite booked entries.
        self.act(_admin(), "tally.item_save", {"id": self.cola["id"], "name": "Cola", "price_cents": 200})
        self.assertEqual(self.act(self.a, "tally.state")["tally"]["entries"][0]["price_cents"], 150)
        # Inactive items cannot be tallied.
        self.act(_admin(), "tally.item_save", {"id": self.cola["id"], "name": "Cola", "price_cents": 200, "active": False})
        self.assertEqual(self.act(self.a, "tally.add", {"name": "Neo", "item_id": self.cola["id"]})["message"], "party_tally_item_unknown")

        self.assertEqual(self.act(self.b, "tally.entry_delete", {"id": entry["id"]})["message"], "party_food_admin_required")
        self.assertEqual(self.act(self.b, "tally.state")["tally"]["entries"], [])
        self.now[0] += UNDO_SECONDS + 1
        self.assertEqual(self.act(self.a, "tally.entry_delete", {"id": entry["id"]})["message"], "party_tally_undo_expired")
        self.assertTrue(self.act(_admin(), "tally.entry_delete", {"id": entry["id"]})["ok"])
        self.assertEqual(self.act(_admin(), "tally.entry_delete", {"id": entry["id"]})["message"], "party_tally_entry_unknown")

    def test_admins_book_larger_quantities_and_reset_parts_on_their_own(self) -> None:
        crate = self.act(_admin(), "tally.add", {"name": "Neo", "item_id": self.cola["id"], "quantity": 24})
        self.assertEqual(crate["entry"]["quantity"], 24)
        self.assertEqual(
            self.act(_admin(), "tally.add", {"name": "Neo", "item_id": self.cola["id"], "quantity": 101})["message"],
            "party_food_quantity_invalid",
        )
        self.act(_admin(), "tally.payment_add", {"name": "Neo", "amount_cents": 100})
        self.act(_admin(), "tally.reset", {"payments": False})
        state = self.act(_admin(), "tally.state")["tally"]
        self.assertEqual((len(state["entries"]), len(state["payments"])), (0, 1))
        self.act(_admin(), "tally.add", {"name": "Neo", "item_id": self.cola["id"]})
        self.act(_admin(), "tally.reset", {"entries": False})
        state = self.act(_admin(), "tally.state")["tally"]
        self.assertEqual((len(state["entries"]), len(state["payments"])), (1, 0))

    def test_payments_balances_visibility_persistence_and_reset(self) -> None:
        self.act(self.a, "tally.add", {"name": "Neo", "item_id": self.cola["id"], "quantity": 3})
        self.act(self.b, "tally.add", {"name": "Zed", "item_id": self.cola["id"]})
        self.assertEqual(self.act(self.a, "tally.payment_add", {"name": "Neo", "amount_cents": 450})["message"], "party_food_admin_required")
        for amount in (0, "4", 10_000_001):
            self.assertEqual(self.act(_admin(), "tally.payment_add", {"name": "Neo", "amount_cents": amount})["message"], "party_tally_amount_invalid")
        paid = self.act(_admin(), "tally.payment_add", {"name": "neo", "amount_cents": 400, "note": "bar"})["payment"]
        self.assertEqual((paid["by"], paid["note"]), ("Host", "bar"))
        self.act(_admin(), "tally.payment_add", {"name": "Zed", "amount_cents": -50, "note": "Korrektur"})

        mine = self.act(self.a, "tally.state")["tally"]
        self.assertEqual([entry["name"] for entry in mine["entries"]], ["Neo"])
        self.assertEqual([payment["amount_cents"] for payment in mine["payments"]], [400])
        self.assertFalse(mine["is_admin"])
        everything = self.act(_admin(), "tally.state")["tally"]
        self.assertEqual((len(everything["entries"]), len(everything["payments"])), (2, 2))

        restarted = PartyService(self.registry, PartyEventBus(), admin_identity=_admin)
        PartyTally(restarted, PartyFood(restarted, self.state_dir), self.state_dir)
        reloaded = restarted.perform(_admin(), "tally.state", {})["tally"]
        self.assertEqual((len(reloaded["items"]), len(reloaded["entries"]), len(reloaded["payments"])), (1, 2, 2))

        self.assertTrue(self.act(_admin(), "tally.payment_delete", {"id": paid["id"]})["ok"])
        self.assertTrue(self.act(_admin(), "tally.reset", {})["ok"])
        state = self.act(_admin(), "tally.state")["tally"]
        self.assertEqual((len(state["items"]), state["entries"], state["payments"]), (1, [], []))
        self.act(_admin(), "tally.reset", {"items": True})
        self.assertEqual(self.act(_admin(), "tally.state")["tally"]["items"], [])
        self.assertTrue(any(event.type == "tally.changed" for event in self.bus.wait(0, 0)))


if __name__ == "__main__":
    unittest.main()
