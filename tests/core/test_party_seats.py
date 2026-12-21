"""Tests for the LAN party seat plan (LLNG-349)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.seats import PartySeats
from src.core.party.service import PartyService

ADMIN_ID = "-".join(["AAAAAAA"] * 8)
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BC"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class SeatPlanTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state_dir = Path(temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            self.registry.issue(client_id)
        self.service = self._service()
        self.b, self.c = (self.registry.get(client_id) for client_id in CLIENTS)

    def _service(self) -> PartyService:
        service = PartyService(self.registry, PartyEventBus(), admin_identity=_server)
        PartySeats(service, self.state_dir, server_address=lambda: "10.0.0.1")
        return service

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def seats(self) -> list:
        return self.act(_server(), "seats.state")["seats"]

    def draw(self) -> None:
        result = self.act(_server(), "seats.layout", columns=3, rows=2, seats=[[0, 1], [2, 0], [1, 0]])
        self.assertTrue(result["ok"], result)

    def test_only_managers_draw_and_bad_plans_are_refused(self) -> None:
        self.assertEqual(self.act(self.b, "seats.layout", columns=1, rows=1, seats=[])["message"], "party_manager_required")
        for columns, rows, cells in ((0, 1, []), (21, 1, []), (2, 2, [[2, 0]]), (2, 2, [["0", 0]]), (2, 2, "x")):
            result = self.act(_server(), "seats.layout", columns=columns, rows=rows, seats=cells)
            self.assertEqual(result["message"], "party_seats_layout_invalid", (columns, rows, cells))
        self.draw()
        # Reading order: row by row.
        self.assertEqual([(s["x"], s["y"]) for s in self.seats()], [(1, 0), (2, 0), (0, 1)])

    def test_an_admin_seats_other_people_and_swaps_places(self) -> None:
        """LLNG-515."""
        self.draw()
        self.assertTrue(self.act(self.b, "seats.claim", x=1, y=0)["ok"])
        self.assertEqual(self.act(self.b, "seats.assign", x=2, y=0, client_id=self.c.client_id)["message"], "party_manager_required")
        self.assertEqual(self.act(self.b, "seats.state")["people"], [], "only admins get the list")
        people = self.act(_server(), "seats.state")["people"]
        self.assertEqual({item["client_id"] for item in people}, {ADMIN_ID, *CLIENTS})
        self.assertEqual(next(item for item in people if item["client_id"] == self.b.client_id)["seat"], "1,0")
        self.assertEqual(self.act(_server(), "seats.assign", x=2, y=0, client_id="nobody")["message"], "party_seats_unknown_person")
        self.assertEqual(self.act(_server(), "seats.assign", x=0, y=0, client_id=self.c.client_id)["message"], "party_seats_unknown")
        self.assertTrue(self.act(_server(), "seats.assign", x=2, y=0, client_id=self.c.client_id)["ok"])
        self.assertEqual([s["client_id"] for s in self.seats()], [self.b.client_id, self.c.client_id, ""])
        # Seating C on B's seat swaps them: B takes C's old seat.
        self.assertTrue(self.act(_server(), "seats.assign", x=1, y=0, client_id=self.c.client_id)["ok"])
        self.assertEqual([s["client_id"] for s in self.seats()], [self.c.client_id, self.b.client_id, ""])
        # A person who sits already moves; the old seat is free.
        self.assertTrue(self.act(_server(), "seats.assign", x=0, y=1, client_id=self.b.client_id)["ok"])
        self.assertEqual([s["client_id"] for s in self.seats()], [self.c.client_id, "", self.b.client_id])

    def test_claiming_moves_and_shows_who_is_where(self) -> None:
        self.draw()
        self.service.note_address(self.b.client_id, "10.0.0.7")
        self.service.stream_opened(self.b)
        self.assertTrue(self.act(self.b, "seats.claim", x=1, y=0)["ok"])
        self.assertTrue(self.act(self.b, "seats.claim", x=2, y=0)["ok"])
        self.assertEqual(self.act(self.c, "seats.claim", x=2, y=0)["message"], "party_seats_taken")
        self.assertEqual(self.act(self.c, "seats.claim", x=0, y=0)["message"], "party_seats_unknown")
        self.act(_server(), "seats.claim", x=0, y=1)
        first, second, third = self.seats()
        self.assertEqual(first["client_id"], "")
        self.assertEqual((second["nickname"], second["address"], second["online"]), (self.b.nickname, "10.0.0.7", True))
        self.assertEqual((third["nickname"], third["address"], third["online"]), ("Host", "10.0.0.1", True))

    def test_release_and_removed_devices(self) -> None:
        self.draw()
        self.act(self.b, "seats.claim", x=1, y=0)
        self.assertEqual(self.act(self.c, "seats.release", x=1, y=0)["message"], "party_manager_required")
        self.assertTrue(self.act(_server(), "seats.release", x=1, y=0)["ok"])
        self.act(self.b, "seats.claim", x=1, y=0)
        self.registry.revoke(self.b.client_id)
        self.assertEqual(self.seats()[0]["client_id"], "")
        self.assertTrue(self.act(self.c, "seats.claim", x=1, y=0)["ok"])

    def test_the_plan_survives_a_restart_and_removed_seats_lose_their_claim(self) -> None:
        self.draw()
        self.act(self.b, "seats.claim", x=1, y=0)
        self.service = self._service()
        self.assertEqual(self.seats()[0]["client_id"], self.b.client_id)
        self.act(_server(), "seats.layout", columns=3, rows=2, seats=[[2, 0]])
        self.act(_server(), "seats.layout", columns=3, rows=2, seats=[[1, 0], [2, 0]])
        self.assertEqual(self.seats()[0]["client_id"], "")


if __name__ == "__main__":
    unittest.main()
