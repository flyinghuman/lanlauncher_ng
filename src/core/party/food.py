"""LAN party food orders with flyer images and a password-based food admin (LLNG-340)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable

from src.core.party.identity import CLIENT_ID_PATTERN, PartyClient
from src.core.party.service import PartyService

DEFAULT_PASSWORD = "lanfood"
PASSWORD_MIN_LENGTH = 4
PASSWORD_MAX_LENGTH = 64
PBKDF2_ITERATIONS = 200_000
LOGIN_MAX_FAILURES = 5
LOGIN_LOCKOUT_SECONDS = 300
MAX_FLYERS = 20
MAX_FLYER_BYTES = 8 * 1024 * 1024
MAX_ORDERS = 500
MAX_PRICE_CENTS = 100_000
MAX_FEE_CENTS = 10_000
MAX_QUANTITY = 20
NOTICE_MAX_LENGTH = 300
IMAGE_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
_ID_LENGTH = 16


def sniff_image_type(data: bytes) -> str:
    """Return the MIME type from the file signature; never trust the client's header."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _clean_text(value: object, *, min_length: int, max_length: int, key: str) -> str:
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ValueError(key)
    text = unicodedata.normalize("NFC", " ".join(value.split()))
    if not min_length <= len(text) <= max_length:
        raise ValueError(key)
    if any(unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"} for char in text):
        raise ValueError(key)
    return text


def hash_password(password: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return {"salt": salt.hex(), "hash": digest.hex(), "iterations": PBKDF2_ITERATIONS}


def verify_password(password: str, record: dict) -> bool:
    try:
        salt = bytes.fromhex(record["salt"])
        iterations = int(record["iterations"])
        expected = bytes.fromhex(record["hash"])
    except (KeyError, TypeError, ValueError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(digest, expected)


class PartyFood:
    """Food orders, flyers and food-admin sessions, persisted on the server."""

    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._service = service
        self._clock = clock
        self._storage = state_dir / "party-food.json" if state_dir is not None else None
        self._flyer_dir = state_dir / "party-food-flyers" if state_dir is not None else None
        self._flyer_memory: dict[str, bytes] = {}
        self._lock = threading.RLock()
        self._failures: dict[str, tuple[int, float]] = {}
        self._state = self._load()
        for name, handler, admin_only in (
            ("food.state", self._get_state, False),
            ("food.login", self._login, False),
            ("food.logout", self._logout, False),
            ("food.open", self._open, False),
            ("food.close", self._close, False),
            ("food.set_notice", self._set_notice, False),
            ("food.order_add", self._order_add, False),
            ("food.order_update", self._order_update, False),
            ("food.order_delete", self._order_delete, False),
            ("food.order_paid", self._order_paid, False),
            ("food.reset", self._reset, False),
            ("food.flyer_move", self._flyer_move, False),
            ("food.flyer_delete", self._flyer_delete, False),
        ):
            service.register_action(name, handler, admin_only=admin_only)
        service.register_action("food.set_password", self._set_password, server_admin=True)
        service.register_upload("flyers", self.store_flyer)
        service.register_download("flyers", self.read_flyer)

    # -- persistence --------------------------------------------------------
    def _load(self) -> dict:
        state = {
            "password": hash_password(DEFAULT_PASSWORD),
            "food_admins": [],
            "status": "closed",
            "notice": "",
            "fee_cents": 0,
            "flyers": [],
            "orders": [],
            "revision": 0,
        }
        if self._storage is None:
            return state
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return state
        if not isinstance(data, dict):
            return state
        if isinstance(data.get("password"), dict) and {"salt", "hash", "iterations"} <= set(data["password"]):
            state["password"] = data["password"]
        admins = data.get("food_admins")
        if isinstance(admins, list):
            state["food_admins"] = [item for item in admins if isinstance(item, str) and CLIENT_ID_PATTERN.fullmatch(item)]
        if data.get("status") in {"open", "closed"}:
            state["status"] = data["status"]
        try:
            state["notice"] = _clean_text(data.get("notice"), min_length=0, max_length=NOTICE_MAX_LENGTH, key="x")
        except ValueError:
            pass
        if type(data.get("fee_cents")) is int and 0 <= data["fee_cents"] <= MAX_FEE_CENTS:
            state["fee_cents"] = data["fee_cents"]
        flyers = data.get("flyers")
        if isinstance(flyers, list):
            state["flyers"] = [
                {"id": item["id"], "type": item["type"]}
                for item in flyers
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and len(item["id"]) == _ID_LENGTH
                and item.get("type") in IMAGE_TYPES
            ][:MAX_FLYERS]
        orders = data.get("orders")
        if isinstance(orders, list):
            for item in orders[:MAX_ORDERS]:
                order = self._valid_stored_order(item)
                if order is not None:
                    state["orders"].append(order)
        if type(data.get("revision")) is int:
            state["revision"] = data["revision"]
        return state

    def _valid_stored_order(self, item: object) -> dict | None:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or len(item["id"]) != _ID_LENGTH:
            return None
        if not isinstance(item.get("client_id"), str) or (
            item["client_id"] and not CLIENT_ID_PATTERN.fullmatch(item["client_id"])
        ):
            return None
        try:
            fields = self._order_fields(item)
        except ValueError:
            return None
        return {
            "id": item["id"],
            "client_id": item["client_id"],
            **fields,
            "paid": bool(item.get("paid")),
            "created": int(item.get("created") or 0),
            "updated": int(item.get("updated") or 0),
        }

    def _save_locked(self) -> None:
        if self._storage is None:
            return
        self._storage.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".party-food-", dir=self._storage.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(self._state, handle, ensure_ascii=False, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(name, 0o600)
            except OSError:
                pass
            os.replace(name, self._storage)
        finally:
            Path(name).unlink(missing_ok=True)

    def _changed_locked(self) -> None:
        self._state["revision"] += 1
        self._save_locked()
        revision = self._state["revision"]
        # Clients re-read food.state: orders are filtered per participant there.
        self._service.bus.publish("food.changed", {"revision": revision})

    # -- permissions --------------------------------------------------------
    def is_food_admin(self, client: PartyClient) -> bool:
        with self._lock:
            return self._service.is_manager(client) or client.client_id in self._state["food_admins"]

    def _require_food_admin(self, client: PartyClient) -> None:
        if not self.is_food_admin(client):
            raise ValueError("party_food_admin_required")

    # -- state --------------------------------------------------------------
    def _public_state_locked(self, client: PartyClient) -> dict:
        admin = self.is_food_admin(client)
        orders = [
            dict(order) for order in self._state["orders"] if admin or order["client_id"] == client.client_id
        ]
        return {
            "status": self._state["status"],
            "notice": self._state["notice"],
            "fee_cents": self._state["fee_cents"],
            "flyers": [{"id": item["id"]} for item in self._state["flyers"]],
            "orders": orders,
            "is_food_admin": admin,
            "revision": self._state["revision"],
        }

    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {"ok": True, "message": "ok", "food": self._public_state_locked(client)}

    def _login(self, client: PartyClient, payload: dict) -> dict:
        password = payload.get("password")
        if not isinstance(password, str) or len(password) > PASSWORD_MAX_LENGTH:
            return {"ok": False, "message": "party_food_password_wrong"}
        now = self._clock()
        with self._lock:
            # Count failures per client in a window starting at the first failure;
            # the short default password is otherwise easy to guess over the LAN.
            failures, first = self._failures.get(client.client_id, (0, now))
            if now - first >= LOGIN_LOCKOUT_SECONDS:
                failures, first = 0, now
            if failures >= LOGIN_MAX_FAILURES:
                return {"ok": False, "message": "party_food_login_locked"}
            if not verify_password(password, self._state["password"]):
                self._failures[client.client_id] = (failures + 1, first)
                return {"ok": False, "message": "party_food_password_wrong"}
            self._failures.pop(client.client_id, None)
            if not client.admin and client.client_id not in self._state["food_admins"]:
                self._state["food_admins"].append(client.client_id)
                self._save_locked()
            return {"ok": True, "message": "ok", "food": self._public_state_locked(client)}

    def _logout(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            if client.client_id in self._state["food_admins"]:
                self._state["food_admins"].remove(client.client_id)
                self._save_locked()
            return {"ok": True, "message": "ok", "food": self._public_state_locked(client)}

    def _set_password(self, _client: PartyClient, payload: dict) -> dict:
        password = payload.get("password")
        if (
            not isinstance(password, str)
            or not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH
            or password != password.strip()
        ):
            return {"ok": False, "message": "party_food_password_invalid"}
        with self._lock:
            self._state["password"] = hash_password(password)
            # A new password ends every food-admin session.
            self._state["food_admins"] = []
            self._failures.clear()
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _open(self, client: PartyClient, _payload: dict) -> dict:
        return self._set_status(client, "open")

    def _close(self, client: PartyClient, _payload: dict) -> dict:
        return self._set_status(client, "closed")

    def _set_status(self, client: PartyClient, status: str) -> dict:
        self._require_food_admin(client)
        with self._lock:
            if self._state["status"] != status:
                self._state["status"] = status
                self._changed_locked()
        self._service.bus.publish("food.status", {"status": status, "by": client.nickname})
        return {"ok": True, "message": "ok"}

    def _set_notice(self, client: PartyClient, payload: dict) -> dict:
        self._require_food_admin(client)
        notice = _clean_text(payload.get("notice"), min_length=0, max_length=NOTICE_MAX_LENGTH, key="party_food_notice_invalid")
        fee = payload.get("fee_cents", 0)
        if type(fee) is not int or not 0 <= fee <= MAX_FEE_CENTS:
            return {"ok": False, "message": "party_food_price_invalid"}
        with self._lock:
            self._state["notice"] = notice
            self._state["fee_cents"] = fee
            self._changed_locked()
        if notice or fee:
            self._service.bus.publish("food.notice", {"notice": notice, "fee_cents": fee, "by": client.nickname})
        return {"ok": True, "message": "ok"}

    # -- orders -------------------------------------------------------------
    @staticmethod
    def _order_fields(payload: dict) -> dict:
        quantity = payload.get("quantity")
        price = payload.get("price_cents")
        if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
            raise ValueError("party_food_quantity_invalid")
        if type(price) is not int or not 0 <= price <= MAX_PRICE_CENTS:
            raise ValueError("party_food_price_invalid")
        return {
            "name": _clean_text(payload.get("name"), min_length=1, max_length=32, key="party_food_name_invalid"),
            "number": _clean_text(payload.get("number"), min_length=1, max_length=16, key="party_food_number_invalid"),
            "quantity": quantity,
            "size": _clean_text(payload.get("size"), min_length=0, max_length=24, key="party_food_size_invalid"),
            "wishes": _clean_text(payload.get("wishes"), min_length=0, max_length=200, key="party_food_wishes_invalid"),
            "price_cents": price,
        }

    def _find_locked(self, order_id: object) -> dict:
        order = next((item for item in self._state["orders"] if item["id"] == order_id), None)
        if order is None:
            raise ValueError("party_food_order_unknown")
        return order

    def _may_edit_locked(self, client: PartyClient, order: dict) -> None:
        if self.is_food_admin(client):
            return
        if order["client_id"] != client.client_id:
            raise ValueError("party_food_admin_required")
        if self._state["status"] != "open":
            raise ValueError("party_food_closed")

    def _owner(self, client: PartyClient, payload: dict, current: str) -> str:
        """Whose entry it is. The food admin enters and changes orders for others; "" is
        somebody without a launcher."""
        if "client_id" not in payload or not self.is_food_admin(client):
            return current
        owner = payload["client_id"]
        if owner != "" and not (isinstance(owner, str) and CLIENT_ID_PATTERN.fullmatch(owner)):
            raise ValueError("party_action_invalid")
        return owner

    def _order_add(self, client: PartyClient, payload: dict) -> dict:
        fields = self._order_fields(payload)
        owner = self._owner(client, payload, client.client_id)
        now = int(self._clock() * 1000)
        with self._lock:
            # The food admin still adds to a closed order, for example a forgotten one.
            if self._state["status"] != "open" and not self.is_food_admin(client):
                return {"ok": False, "message": "party_food_closed"}
            if len(self._state["orders"]) >= MAX_ORDERS:
                return {"ok": False, "message": "party_food_full"}
            order = {
                "id": secrets.token_hex(_ID_LENGTH // 2),
                "client_id": owner,
                **fields,
                "paid": False,
                "created": now,
                "updated": now,
            }
            self._state["orders"].append(order)
            self._changed_locked()
        return {"ok": True, "message": "ok", "order": dict(order)}

    def _order_update(self, client: PartyClient, payload: dict) -> dict:
        fields = self._order_fields(payload)
        with self._lock:
            order = self._find_locked(payload.get("id"))
            self._may_edit_locked(client, order)
            owner = self._owner(client, payload, order["client_id"])
            order.update(fields, client_id=owner)
            order["updated"] = int(self._clock() * 1000)
            self._changed_locked()
            return {"ok": True, "message": "ok", "order": dict(order)}

    def _order_delete(self, client: PartyClient, payload: dict) -> dict:
        with self._lock:
            order = self._find_locked(payload.get("id"))
            self._may_edit_locked(client, order)
            self._state["orders"].remove(order)
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _order_paid(self, client: PartyClient, payload: dict) -> dict:
        self._require_food_admin(client)
        paid = payload.get("paid")
        if not isinstance(paid, bool):
            return {"ok": False, "message": "party_action_invalid"}
        ids = payload.get("ids") if isinstance(payload.get("ids"), list) else [payload.get("id")]
        with self._lock:
            orders = [self._find_locked(order_id) for order_id in ids]
            for order in orders:
                order["paid"] = paid
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _reset(self, client: PartyClient, payload: dict) -> dict:
        self._require_food_admin(client)
        include_flyers = payload.get("flyers") is True
        with self._lock:
            self._state["orders"] = []
            self._state["status"] = "closed"
            self._state["notice"] = ""
            self._state["fee_cents"] = 0
            if include_flyers:
                for flyer in self._state["flyers"]:
                    self._delete_flyer_file(flyer)
                self._state["flyers"] = []
            self._changed_locked()
        return {"ok": True, "message": "ok"}

    # -- flyers -------------------------------------------------------------
    def _flyer_path(self, flyer: dict) -> Path | None:
        if self._flyer_dir is None:
            return None
        return self._flyer_dir / f"{flyer['id']}.{IMAGE_TYPES[flyer['type']]}"

    def _delete_flyer_file(self, flyer: dict) -> None:
        self._flyer_memory.pop(flyer["id"], None)
        path = self._flyer_path(flyer)
        if path is not None:
            path.unlink(missing_ok=True)

    def store_flyer(self, client: PartyClient, data: bytes, params: dict) -> dict:
        """Store an uploaded flyer, or replace one (rotate/crop happen in the browser)."""
        self._require_food_admin(client)
        if not data or len(data) > MAX_FLYER_BYTES:
            return {"ok": False, "message": "party_food_flyer_too_large"}
        content_type = sniff_image_type(data)
        if not content_type:
            return {"ok": False, "message": "party_food_flyer_type_invalid"}
        replace = params.get("replace") or ""
        flyer = {"id": secrets.token_hex(_ID_LENGTH // 2), "type": content_type}
        with self._lock:
            flyers = self._state["flyers"]
            index = next((i for i, item in enumerate(flyers) if item["id"] == replace), None)
            if replace and index is None:
                return {"ok": False, "message": "party_food_flyer_unknown"}
            if index is None and len(flyers) >= MAX_FLYERS:
                return {"ok": False, "message": "party_food_flyer_limit"}
            path = self._flyer_path(flyer)
            if path is None:
                self._flyer_memory[flyer["id"]] = bytes(data)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_name(f".{path.name}.tmp")
                temporary.write_bytes(data)
                os.replace(temporary, path)
            if index is None:
                flyers.append(flyer)
            else:
                # A new ID per version lets clients cache flyer images forever.
                self._delete_flyer_file(flyers[index])
                flyers[index] = flyer
            self._changed_locked()
        return {"ok": True, "message": "ok", "flyer": {"id": flyer["id"]}}

    def read_flyer(self, _client: PartyClient, flyer_id: str) -> tuple[bytes, str] | None:
        with self._lock:
            flyer = next((item for item in self._state["flyers"] if item["id"] == flyer_id), None)
            if flyer is None:
                return None
            if flyer["id"] in self._flyer_memory:
                return self._flyer_memory[flyer["id"]], flyer["type"]
            path = self._flyer_path(flyer)
        try:
            return path.read_bytes(), flyer["type"]  # type: ignore[union-attr]
        except OSError:
            return None

    def _flyer_move(self, client: PartyClient, payload: dict) -> dict:
        self._require_food_admin(client)
        direction = payload.get("direction")
        if direction not in (-1, 1):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            flyers = self._state["flyers"]
            index = next((i for i, item in enumerate(flyers) if item["id"] == payload.get("id")), None)
            if index is None:
                return {"ok": False, "message": "party_food_flyer_unknown"}
            target = index + direction
            if 0 <= target < len(flyers):
                flyers[index], flyers[target] = flyers[target], flyers[index]
                self._changed_locked()
        return {"ok": True, "message": "ok"}

    def _flyer_delete(self, client: PartyClient, payload: dict) -> dict:
        self._require_food_admin(client)
        with self._lock:
            flyer = next((item for item in self._state["flyers"] if item["id"] == payload.get("id")), None)
            if flyer is None:
                return {"ok": False, "message": "party_food_flyer_unknown"}
            self._state["flyers"].remove(flyer)
            self._delete_flyer_file(flyer)
            self._changed_locked()
        return {"ok": True, "message": "ok"}
