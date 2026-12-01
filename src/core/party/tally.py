"""LAN party drinks and cash tally sheet (LLNG-341); managed by food admins."""

from __future__ import annotations

import json
import os
import secrets
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from src.core.party.food import MAX_PRICE_CENTS, PartyFood, _clean_text
from src.core.party.identity import CLIENT_ID_PATTERN, PartyClient
from src.core.party.service import PartyService

MAX_ITEMS = 50
MAX_ENTRIES = 5000
MAX_PAYMENTS = 1000
MAX_TALLY_QUANTITY = 10
MAX_PAYMENT_CENTS = 1_000_000
UNDO_SECONDS = 600
_ID_LENGTH = 16


def _id_ok(value: object) -> bool:
    return isinstance(value, str) and len(value) == _ID_LENGTH


class PartyTally:
    """Items, tally entries and payments; balances are derived, never stored."""

    def __init__(
        self,
        service: PartyService,
        food: PartyFood,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._service = service
        self._food = food
        self._clock = clock
        self._storage = state_dir / "party-tally.json" if state_dir is not None else None
        self._lock = threading.RLock()
        self._state = self._load()
        for name, handler in (
            ("tally.state", self._get_state),
            ("tally.item_save", self._item_save),
            ("tally.item_delete", self._item_delete),
            ("tally.add", self._add),
            ("tally.entry_delete", self._entry_delete),
            ("tally.payment_add", self._payment_add),
            ("tally.payment_delete", self._payment_delete),
            ("tally.reset", self._reset),
        ):
            service.register_action(name, handler)

    # -- persistence --------------------------------------------------------
    def _load(self) -> dict:
        state: dict = {"items": [], "entries": [], "payments": [], "revision": 0}
        if self._storage is None:
            return state
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return state
        if not isinstance(data, dict):
            return state
        for item in data.get("items", [])[:MAX_ITEMS] if isinstance(data.get("items"), list) else []:
            try:
                if _id_ok(item.get("id")):
                    state["items"].append({"id": item["id"], **self._item_fields(item)})
            except (AttributeError, ValueError):
                continue
        for entry in data.get("entries", [])[:MAX_ENTRIES] if isinstance(data.get("entries"), list) else []:
            loaded = self._stored_entry(entry)
            if loaded is not None:
                state["entries"].append(loaded)
        for payment in data.get("payments", [])[:MAX_PAYMENTS] if isinstance(data.get("payments"), list) else []:
            loaded = self._stored_payment(payment)
            if loaded is not None:
                state["payments"].append(loaded)
        if type(data.get("revision")) is int:
            state["revision"] = data["revision"]
        return state

    @staticmethod
    def _stored_entry(entry: object) -> dict | None:
        if not isinstance(entry, dict) or not _id_ok(entry.get("id")):
            return None
        try:
            name = _clean_text(entry.get("name"), min_length=1, max_length=32, key="x")
            item_name = _clean_text(entry.get("item_name"), min_length=1, max_length=40, key="x")
        except ValueError:
            return None
        quantity, price, ts = entry.get("quantity"), entry.get("price_cents"), entry.get("ts")
        client_id = entry.get("client_id")
        if type(quantity) is not int or not 1 <= quantity <= MAX_TALLY_QUANTITY:
            return None
        if type(price) is not int or not 0 <= price <= MAX_PRICE_CENTS or type(ts) is not int:
            return None
        if not isinstance(client_id, str) or not CLIENT_ID_PATTERN.fullmatch(client_id):
            return None
        return {
            "id": entry["id"], "client_id": client_id, "name": name, "item_id": str(entry.get("item_id") or ""),
            "item_name": item_name, "price_cents": price, "quantity": quantity, "ts": ts,
        }

    @staticmethod
    def _stored_payment(payment: object) -> dict | None:
        if not isinstance(payment, dict) or not _id_ok(payment.get("id")):
            return None
        try:
            name = _clean_text(payment.get("name"), min_length=1, max_length=32, key="x")
            note = _clean_text(payment.get("note"), min_length=0, max_length=60, key="x")
            by = _clean_text(payment.get("by"), min_length=0, max_length=32, key="x")
        except ValueError:
            return None
        amount, ts = payment.get("amount_cents"), payment.get("ts")
        if type(amount) is not int or not -MAX_PAYMENT_CENTS <= amount <= MAX_PAYMENT_CENTS or amount == 0:
            return None
        if type(ts) is not int:
            return None
        return {"id": payment["id"], "name": name, "amount_cents": amount, "note": note, "by": by, "ts": ts}

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-tally-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._state, handle, ensure_ascii=False, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    def _changed_locked(self) -> None:
        self._state["revision"] += 1
        self._save_locked()
        self._service.bus.publish("tally.changed", {"revision": self._state["revision"]})

    def _require_admin(self, client: PartyClient) -> None:
        if not self._food.is_food_admin(client):
            raise ValueError("party_food_admin_required")

    # -- state --------------------------------------------------------------
    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        admin = self._food.is_food_admin(client)
        with self._lock:
            entries = [dict(entry) for entry in self._state["entries"] if admin or entry["client_id"] == client.client_id]
            # Players see payments for the names they tallied under, so their balance is complete.
            names = {entry["name"].casefold() for entry in entries}
            payments = [
                dict(payment) for payment in self._state["payments"] if admin or payment["name"].casefold() in names
            ]
            return {
                "ok": True,
                "message": "ok",
                "tally": {
                    "items": [dict(item) for item in self._state["items"]],
                    "entries": entries,
                    "payments": payments,
                    "is_admin": admin,
                    "undo_seconds": UNDO_SECONDS,
                    "now": int(self._clock() * 1000),
                    "revision": self._state["revision"],
                },
            }

    # -- items --------------------------------------------------------------
    @staticmethod
    def _item_fields(payload: dict) -> dict:
        price = payload.get("price_cents")
        if type(price) is not int or not 0 <= price <= MAX_PRICE_CENTS:
            raise ValueError("party_food_price_invalid")
        active = payload.get("active", True)
        if not isinstance(active, bool):
            raise ValueError("party_action_invalid")
        return {
            "name": _clean_text(payload.get("name"), min_length=1, max_length=40, key="party_tally_item_invalid"),
            "price_cents": price,
            "active": active,
        }

    def _item_save(self, client: PartyClient, payload: dict) -> dict:
        self._require_admin(client)
        fields = self._item_fields(payload)
        item_id = payload.get("id")
        with self._lock:
            items = self._state["items"]
            if any(
                item["name"].casefold() == fields["name"].casefold() and item["id"] != item_id for item in items
            ):
                return {"ok": False, "message": "party_tally_item_exists"}
            if item_id:
                item = next((entry for entry in items if entry["id"] == item_id), None)
                if item is None:
                    return {"ok": False, "message": "party_tally_item_unknown"}
                item.update(fields)
            else:
                if len(items) >= MAX_ITEMS:
                    return {"ok": False, "message": "party_tally_full"}
                item = {"id": secrets.token_hex(_ID_LENGTH // 2), **fields}
                items.append(item)
            self._changed_locked()
            return {"ok": True, "message": "ok", "item": dict(item)}

    def _item_delete(self, client: PartyClient, payload: dict) -> dict:
        self._require_admin(client)
        with self._lock:
            item = next((entry for entry in self._state["items"] if entry["id"] == payload.get("id")), None)
            if item is None:
                return {"ok": False, "message": "party_tally_item_unknown"}
            # Existing tally entries keep their own name and price snapshot.
            self._state["items"].remove(item)
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    # -- entries ------------------------------------------------------------
    def _add(self, client: PartyClient, payload: dict) -> dict:
        name = _clean_text(payload.get("name"), min_length=1, max_length=32, key="party_food_name_invalid")
        quantity = payload.get("quantity", 1)
        if type(quantity) is not int or not 1 <= quantity <= MAX_TALLY_QUANTITY:
            return {"ok": False, "message": "party_food_quantity_invalid"}
        with self._lock:
            item = next((entry for entry in self._state["items"] if entry["id"] == payload.get("item_id")), None)
            if item is None or not item["active"]:
                return {"ok": False, "message": "party_tally_item_unknown"}
            if len(self._state["entries"]) >= MAX_ENTRIES:
                return {"ok": False, "message": "party_tally_full"}
            entry = {
                "id": secrets.token_hex(_ID_LENGTH // 2),
                "client_id": client.client_id,
                "name": name,
                "item_id": item["id"],
                "item_name": item["name"],
                "price_cents": item["price_cents"],
                "quantity": quantity,
                "ts": int(self._clock() * 1000),
            }
            self._state["entries"].append(entry)
            self._changed_locked()
        return {"ok": True, "message": "ok", "entry": dict(entry)}

    def _entry_delete(self, client: PartyClient, payload: dict) -> dict:
        admin = self._food.is_food_admin(client)
        with self._lock:
            entry = next((item for item in self._state["entries"] if item["id"] == payload.get("id")), None)
            if entry is None:
                return {"ok": False, "message": "party_tally_entry_unknown"}
            if not admin:
                if entry["client_id"] != client.client_id:
                    return {"ok": False, "message": "party_food_admin_required"}
                # Players may undo mistakes for a short time only; later the cash admin decides.
                if self._clock() * 1000 - entry["ts"] > UNDO_SECONDS * 1000:
                    return {"ok": False, "message": "party_tally_undo_expired"}
            self._state["entries"].remove(entry)
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    # -- payments -----------------------------------------------------------
    def _payment_add(self, client: PartyClient, payload: dict) -> dict:
        self._require_admin(client)
        name = _clean_text(payload.get("name"), min_length=1, max_length=32, key="party_food_name_invalid")
        note = _clean_text(payload.get("note"), min_length=0, max_length=60, key="party_tally_note_invalid")
        amount = payload.get("amount_cents")
        # Negative amounts record refunds or corrections.
        if type(amount) is not int or amount == 0 or not -MAX_PAYMENT_CENTS <= amount <= MAX_PAYMENT_CENTS:
            return {"ok": False, "message": "party_tally_amount_invalid"}
        with self._lock:
            if len(self._state["payments"]) >= MAX_PAYMENTS:
                return {"ok": False, "message": "party_tally_full"}
            payment = {
                "id": secrets.token_hex(_ID_LENGTH // 2),
                "name": name,
                "amount_cents": amount,
                "note": note,
                "by": client.nickname[:32],
                "ts": int(self._clock() * 1000),
            }
            self._state["payments"].append(payment)
            self._changed_locked()
        return {"ok": True, "message": "ok", "payment": dict(payment)}

    def _payment_delete(self, client: PartyClient, payload: dict) -> dict:
        self._require_admin(client)
        with self._lock:
            payment = next((item for item in self._state["payments"] if item["id"] == payload.get("id")), None)
            if payment is None:
                return {"ok": False, "message": "party_tally_payment_unknown"}
            self._state["payments"].remove(payment)
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        self._require_admin(client)
        with self._lock:
            self._state["entries"] = []
            self._state["payments"] = []
            if payload.get("items") is True:
                self._state["items"] = []
            self._changed_locked()
        return {"ok": True, "message": "ok"}
