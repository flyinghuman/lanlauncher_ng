"""Tests for LAN party tournaments (LLNG-346)."""

from __future__ import annotations

import itertools
import random
import tempfile
import unittest
from pathlib import Path

from src.core.party import bracket
from src.core.party.admin import PartyAdmin
from src.core.party.events import PartyEventBus
from src.core.party.identity import PartyClient, PartyClientRegistry
from src.core.party.service import PartyService
from src.core.party.tournament import PartyTournaments

ADMIN_ID = "AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA-AAAAAAA"
CLIENTS = ["-".join([letter * 7] * 8) for letter in "BCD"]


def _server() -> PartyClient:
    return PartyClient(client_id=ADMIN_ID, nickname="Host", admin=True)


class BracketTests(unittest.TestCase):
    def play(self, format_name: str, count: int, pick) -> tuple[list, dict, list[str]]:
        """Play every due match; ``pick`` chooses the winning side."""
        seeds = [f"p{index}" for index in range(count)]
        matches = bracket.build_matches(format_name, count)
        results: dict[str, dict] = {}
        while True:
            states = bracket.resolve(matches, seeds, results)
            due = next((m for m in matches if states[m.id]["status"] == "ready"), None)
            if due is None:
                return matches, states, seeds
            a_wins = pick(states[due.id])
            results[due.id] = {"a": int(a_wins), "b": int(not a_wins)}

    def test_best_seeds_get_the_byes_and_meet_last(self) -> None:
        self.assertEqual(bracket.seed_order(8), [0, 7, 3, 4, 1, 6, 2, 5])
        states = bracket.resolve(bracket.build_matches("single", 6), list("abcdef"), {})
        byes = {state["winner"] for state in states.values() if state["status"] == "bye"}
        self.assertEqual(byes, {"a", "b"})

    def test_every_size_and_format_ends_with_a_champion(self) -> None:
        randomizer = random.Random(1)
        for format_name, minimum, maximum in (("single", 2, 32), ("double", 3, 32), ("round_robin", 2, 16)):
            for count, _round in itertools.product(range(minimum, maximum + 1), range(4)):
                with self.subTest(format=format_name, count=count):
                    matches, states, seeds = self.play(format_name, count, lambda _s: randomizer.random() < 0.5)
                    self.assertTrue(bracket.is_complete(matches, states))
                    table = bracket.standings(format_name, matches, seeds, states)
                    self.assertEqual({row["entrant"] for row in table}, set(seeds))
                    self.assertEqual(table[0]["rank"], 1)
                    played = sum(1 for state in states.values() if state["status"] == "done")
                    if format_name == "single":
                        self.assertEqual(played, count - 1)
                        self.assertEqual(sum(row["losses"] > 0 for row in table), count - 1)
                    elif format_name == "double":
                        # Everyone but the champion loses twice; the champion at most once.
                        self.assertIn(played, (2 * count - 2, 2 * count - 1))
                        self.assertTrue(all(row["losses"] == 2 for row in table[1:]))
                        self.assertLessEqual(table[0]["losses"], 1)
                    else:
                        self.assertEqual(played, count * (count - 1) // 2)
                        pairs = {frozenset((s["a"], s["b"])) for s in states.values()}
                        self.assertEqual(len(pairs), played)

    def test_second_final_only_if_the_losers_bracket_player_wins_the_first(self) -> None:
        _matches, states, _seeds = self.play("double", 4, lambda _state: True)
        self.assertEqual(states["f2"]["status"], "skipped")
        # The better seed wins everywhere except as side a of the first final.
        seeds = list("abcd")
        matches = bracket.build_matches("double", 4)
        results: dict[str, dict] = {}
        while True:
            states = bracket.resolve(matches, seeds, results)
            due = next((m for m in matches if states[m.id]["status"] == "ready"), None)
            if due is None:
                break
            a_wins = False if due.id == "f1" else states[due.id]["a"] < states[due.id]["b"]
            results[due.id] = {"a": int(a_wins), "b": int(not a_wins)}
        self.assertEqual(states["f2"]["status"], "done")
        self.assertEqual(bracket.standings("double", matches, seeds, states)[0]["entrant"], states["f2"]["winner"])


class TournamentTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state_dir = Path(temp.name)
        self.registry = PartyClientRegistry(None, admin_identity=_server)
        for client_id in CLIENTS:
            self.registry.issue(client_id)
        self.bus = PartyEventBus()
        self.service = PartyService(self.registry, self.bus, admin_identity=_server)
        # No shuffling: the seeding follows the order of sign-up.
        self.tournaments = PartyTournaments(self.service, self.state_dir, shuffle=lambda _seeds: None)
        self.b, self.c, self.d = (self.registry.get(client_id) for client_id in CLIENTS)

    def act(self, client, action, /, **payload) -> dict:
        return self.service.perform(client, action, payload)

    def create(self, format_name="single", team_size=1) -> str:
        return self.act(_server(), "tournament.create", title="Cup", game="CS", format=format_name,
                        team_size=team_size)["id"]

    def view(self, client=None) -> dict:
        return self.act(client or _server(), "tournament.state")["tournaments"][0]

    def entrant(self, name: str) -> str:
        return next(e["id"] for e in self.view()["entrants"] if e["name"] == name)

    def test_only_admins_set_up_and_enter_results(self) -> None:
        tid = self.create()
        for name in ("create", "add_entrant", "remove_entrant", "start", "set_result", "clear_result", "delete"):
            result = self.act(self.b, f"tournament.{name}", id=tid)
            self.assertEqual(result["message"], "party_manager_required", name)
        self.assertEqual(self.act(_server(), "tournament.start", id=tid)["message"], "party_tournament_too_few")

    def test_admins_change_a_tournament_afterwards(self) -> None:
        tid = self.create()
        for client in (self.b, self.c):
            self.act(client, "tournament.join", id=tid)
        self.act(_server(), "tournament.start", id=tid)
        self.assertEqual(self.act(self.b, "tournament.update", id=tid, title="X")["message"], "party_manager_required")
        self.assertTrue(self.act(_server(), "tournament.update", id=tid, title="Finals", game="Quake")["ok"])
        self.assertEqual((self.view()["title"], self.view()["game"], self.view()["status"]), ("Finals", "Quake", "running"))
        changed = self.act(_server(), "tournament.update", id=tid, title="Finals", format="double")
        self.assertEqual(changed["message"], "party_tournament_closed")
        self.assertTrue(self.act(_server(), "tournament.reopen", id=tid)["ok"])
        self.assertEqual((self.view()["status"], self.view()["matches"]), ("signup", []))
        self.assertTrue(self.act(_server(), "tournament.update", id=tid, title="Finals", team_size=2)["ok"])
        self.assertEqual(self.view()["team_size"], 2)

    def test_admins_enter_and_correct_results(self) -> None:
        tid = self.create()
        for client in (self.b, self.c, self.d):
            self.assertTrue(self.act(client, "tournament.join", id=tid)["ok"])
        self.assertEqual(self.act(self.b, "tournament.join", id=tid)["message"], "party_tournament_already_joined")
        self.assertTrue(self.act(_server(), "tournament.start", id=tid)["ok"])
        self.assertEqual(self.act(self.b, "tournament.join", id=tid)["message"], "party_tournament_closed")
        # Seed 1 has the bye; seeds 2 and 3 play first.
        semi = next(m for m in self.view(self.c)["matches"] if m["status"] == "ready")
        self.assertTrue(semi["mine"])

        def enter(match: str, a: int, b: int, **extra) -> str:
            return self.act(_server(), "tournament.set_result", id=tid, match=match, score_a=a, score_b=b, **extra)[
                "message"
            ]

        self.assertEqual(enter(semi["id"], 5, 5), "party_tournament_draw_not_allowed")
        self.assertEqual(enter(semi["id"], 16, 9), "ok")
        final = next(m for m in self.view()["matches"] if m["status"] == "ready")
        self.assertEqual(enter(final["id"], 2, 1), "ok")
        done = self.view()
        self.assertEqual((done["status"], done["standings"][0]["entrant"]), ("finished", self.entrant(self.b.nickname)))
        # Only the score changes: the final stays.
        self.assertEqual(enter(semi["id"], 16, 14), "ok")
        self.assertEqual(self.view()["status"], "finished")
        # Someone else advances: the final is only dropped if the admin agrees.
        self.assertEqual(enter(semi["id"], 3, 16), "party_tournament_later_results")
        self.assertEqual(
            self.act(_server(), "tournament.clear_result", id=tid, match=semi["id"])["message"],
            "party_tournament_later_results",
        )
        self.assertEqual(enter(semi["id"], 3, 16, discard_later=True), "ok")
        view = self.view()
        self.assertEqual(view["status"], "running")
        self.assertEqual(next(m for m in view["matches"] if m["id"] == final["id"])["status"], "ready")
        self.assertTrue(self.act(_server(), "tournament.clear_result", id=tid, match=semi["id"])["ok"])

    def test_an_admin_login_may_run_a_tournament_and_add_guests_to_teams(self) -> None:
        admin = PartyAdmin(self.service, None)
        self.assertIsNotNone(admin)
        self.act(_server(), "admin.set_password", password="geheim123")
        self.act(self.b, "admin.login", password="geheim123")
        tid = self.act(self.b, "tournament.create", title="Cup", format="single", team_size=2)["id"]
        self.assertTrue(self.act(self.c, "tournament.join", id=tid, team="Red")["ok"])
        self.assertTrue(self.act(self.b, "tournament.add_entrant", id=tid, name="Gast Ina", team="red")["ok"])
        full = self.act(self.b, "tournament.add_entrant", id=tid, name="Gast Tom", team="Red")
        self.assertEqual(full["message"], "party_tournament_team_full")
        self.assertTrue(self.act(self.b, "tournament.add_entrant", id=tid, name="Gäste")["ok"])
        self.assertEqual(self.view()["entrants"][0]["members"], [self.c.nickname, "Gast Ina"])
        self.assertTrue(self.act(self.b, "tournament.start", id=tid)["ok"])
        match = self.view()["matches"][0]["id"]
        result = self.act(self.b, "tournament.set_result", id=tid, match=match, score_a=1, score_b=0)
        self.assertTrue(result["ok"], result)

    def test_teams_guests_and_persistence(self) -> None:
        tid = self.create("round_robin", team_size=2)
        self.assertEqual(self.act(self.b, "tournament.join", id=tid)["message"], "party_tournament_team_invalid")
        self.assertTrue(self.act(self.b, "tournament.join", id=tid, team="Red")["ok"])
        self.assertTrue(self.act(self.c, "tournament.join", id=tid, team="red")["ok"])
        self.assertEqual(self.act(self.d, "tournament.join", id=tid, team="Red")["message"], "party_tournament_team_full")
        self.assertTrue(self.act(_server(), "tournament.add_entrant", id=tid, name="Guests")["ok"])
        self.assertEqual(
            self.act(_server(), "tournament.add_entrant", id=tid, name="guests")["message"],
            "party_tournament_name_taken",
        )
        self.assertTrue(self.act(_server(), "tournament.start", id=tid)["ok"])
        match = self.view()["matches"][0]
        draw = self.act(_server(), "tournament.set_result", id=tid, match=match["id"], score_a=3, score_b=3)
        self.assertTrue(draw["ok"], draw)
        reopened = PartyTournaments(self.service, self.state_dir)
        stored = reopened._tournaments[0]  # noqa: SLF001
        self.assertEqual(stored["results"][match["id"]], {"a": 3, "b": 3})
        self.assertEqual([e["name"] for e in stored["entrants"]], ["Red", "Guests"])

    def test_input_is_validated_and_old_finished_tournaments_make_room(self) -> None:
        for payload in ({"title": ""}, {"title": "x" * 61}, {"title": "a‮b"}):
            result = self.act(_server(), "tournament.create", format="single", **payload)
            self.assertEqual(result["message"], "party_tournament_title_invalid", payload)
        self.assertEqual(self.act(_server(), "tournament.create", title="x", format="ladder")["message"],
                         "party_action_invalid")
        ids = [self.create() for _ in range(30)]
        self.assertEqual(
            self.act(_server(), "tournament.create", title="y", format="single")["message"],
            "party_tournament_limit_reached",
        )
        self.tournaments._tournaments[0]["status"] = "finished"  # noqa: SLF001
        self.create()
        self.assertNotIn(ids[0], [item["id"] for item in self.tournaments._tournaments])  # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
