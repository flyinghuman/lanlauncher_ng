"""Tests for the LAN fee, the expenses and the food admin's corrections (LLNG-605)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.party.events import PartyEventBus
from src.core.party.food import PartyFood
from src.core.party.identity import PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tally import FEE_ITEM_ID, PartyTally
from tests.core.test_party_tally import CLIENT_A, CLIENT_B, _admin

ORDER = {"name": "Uwe", "number": "12", "quantity": 1, "size": "", "wishes": "", "price_cents": 800}


class PartyCashboxTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_admin)
        for client_id in (CLIENT_A, CLIENT_B):
            self.registry.issue(client_id)
        self.service, self.food = self._start()
        self.a = self.registry.get(CLIENT_A)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _start(self):
        service = PartyService(self.registry, PartyEventBus(), admin_identity=_admin)
        food = PartyFood(service, self.state_dir)
        PartyTally(service, food, self.state_dir)
        return service, food

    def act(self, client, name, payload=None) -> dict:
        return self.service.perform(client, name, payload or {})

    def tally(self, client=None) -> dict:
        return self.act(client or _admin(), "tally.state")["tally"]

    def set_fee(self, price=2500, participants=20) -> None:
        self.assertTrue(self.act(_admin(), "tally.fee_save", {"price_cents": price, "participants": participants})["ok"])

    def book_fee(self, client, name, **extra) -> dict:
        return self.act(client, "tally.add", {"name": name, "item_id": FEE_ITEM_ID, "quantity": 1, **extra})

    def test_fee_needs_a_price_and_can_be_booked_several_times(self) -> None:
        self.assertEqual(self.book_fee(self.a, "Uwe")["message"], "party_tally_item_unknown")
        self.set_fee()
        self.assertTrue(self.book_fee(self.a, "Uwe")["ok"])
        self.assertTrue(self.book_fee(self.a, "Uwe")["ok"])
        self.set_fee(price=3000)
        self.assertEqual([entry["price_cents"] for entry in self.tally()["entries"]], [2500, 2500])
        self.assertEqual(self.tally()["fee_booked_cents"], 5000)

    def test_everything_survives_a_restart(self) -> None:
        self.set_fee()
        self.act(_admin(), "tally.person_save", {"name": "Oma"})
        self.book_fee(_admin(), "Oma", client_id="")
        self.act(_admin(), "tally.expense_save", {"title": "Room", "amount_cents": 40000, "note": "hall"})
        self.act(_admin(), "food.order_add", {**ORDER, "client_id": ""})
        before = self.tally()
        self.service, self.food = self._start()
        after = self.tally()
        for key in ("entries", "persons", "expenses", "fee"):
            self.assertEqual(after[key], before[key], key)
        self.assertEqual(self.act(_admin(), "food.state")["food"]["orders"][0]["client_id"], "")

    def test_players_cannot_act_for_others_or_manage(self) -> None:
        self.set_fee()
        entry = self.book_fee(self.a, "Uwe", client_id=CLIENT_B)["entry"]
        self.assertEqual(entry["client_id"], CLIENT_A)
        for name, payload in (
            ("tally.entry_update", {"id": entry["id"], "name": "x", "quantity": 1, "price_cents": 0}),
            ("tally.payment_update", {"id": "x", "name": "x", "amount_cents": 1, "note": ""}),
            ("tally.person_save", {"name": "x"}),
            ("tally.person_delete", {"name": "x"}),
            ("tally.fee_save", {"price_cents": 0, "participants": 0}),
            ("tally.expense_save", {"title": "x", "amount_cents": 1, "note": ""}),
            ("tally.expense_delete", {"id": "x"}),
        ):
            self.assertEqual(self.act(self.a, name, payload)["message"], "party_food_admin_required", name)
        self.act(_admin(), "food.open")
        order = self.act(self.a, "food.order_add", {**ORDER, "client_id": CLIENT_B})["order"]
        self.assertEqual(order["client_id"], CLIENT_A)
        self.assertEqual(self.tally(self.a)["persons"], [])

    def test_food_admin_edits_entries_and_payments(self) -> None:
        self.set_fee()
        entry = self.book_fee(_admin(), "Uwe", client_id=CLIENT_A)["entry"]
        bad = {"id": entry["id"], "name": "Eva", "quantity": 2, "price_cents": 1000, "client_id": "nonsense"}
        self.assertFalse(self.act(_admin(), "tally.entry_update", bad)["ok"])
        self.assertEqual(self.tally()["entries"][0], entry)
        self.assertTrue(self.act(_admin(), "tally.entry_update", {**bad, "client_id": CLIENT_B})["ok"])
        changed = self.tally()["entries"][0]
        self.assertEqual((changed["name"], changed["quantity"], changed["price_cents"], changed["client_id"]),
                         ("Eva", 2, 1000, CLIENT_B))
        payment = self.act(_admin(), "tally.payment_add", {"name": "Eva", "amount_cents": 500, "note": ""})["payment"]
        self.act(_admin(), "tally.payment_update", {"id": payment["id"], "name": "Eva", "amount_cents": 700, "note": "cash"})
        self.assertEqual(self.tally()["payments"][0]["amount_cents"], 700)

    def test_renaming_a_person_moves_their_account(self) -> None:
        self.set_fee()
        self.act(_admin(), "tally.person_save", {"name": "Oma"})
        self.book_fee(_admin(), "Oma", client_id="")
        self.act(_admin(), "tally.person_save", {"name": "Erna", "previous": "Oma"})
        self.assertEqual(self.tally()["entries"][0]["name"], "Erna")
        self.assertEqual([p["name"] for p in self.tally()["persons"] if p["manual"]], ["Erna"])
        self.assertEqual(self.act(_admin(), "tally.person_save", {"name": "erna"})["message"], "party_tally_person_exists")
        self.act(_admin(), "tally.person_delete", {"name": "Erna"})
        self.assertEqual(len(self.tally()["entries"]), 1)

    def test_expenses_and_reset(self) -> None:
        expense = self.act(_admin(), "tally.expense_save", {"title": "Power", "amount_cents": 5000, "note": ""})["expense"]
        self.act(_admin(), "tally.expense_save", {"id": expense["id"], "title": "Power", "amount_cents": 6000, "note": ""})
        self.assertEqual([item["amount_cents"] for item in self.tally(self.a)["expenses"]], [6000])
        self.act(_admin(), "tally.reset", {})
        self.assertEqual(len(self.tally()["expenses"]), 1)
        self.act(_admin(), "tally.reset", {"expenses": True})
        self.assertEqual(self.tally()["expenses"], [])

    def test_food_admin_adds_to_a_closed_order(self) -> None:
        self.assertEqual(self.act(self.a, "food.order_add", ORDER)["message"], "party_food_closed")
        self.assertTrue(self.act(_admin(), "food.order_add", {**ORDER, "client_id": CLIENT_A})["ok"])
        self.assertEqual(self.act(self.a, "food.state")["food"]["orders"][0]["client_id"], CLIENT_A)


if __name__ == "__main__":
    unittest.main()
