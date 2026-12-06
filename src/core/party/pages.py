"""LAN party info pages: admin-edited Markdown shown to everyone (LLNG-343).

The server stores and serves the Markdown source only. Rendering happens in the
frontend, which builds DOM nodes with text content and never parses HTML.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import tempfile
import threading
import time
import unicodedata
from pathlib import Path
from typing import Callable

from src.core.party.identity import PartyClient
from src.core.party.service import PartyService

MAX_PAGES = 30
TITLE_MAX_LENGTH = 60
CONTENT_MAX_LENGTH = 20_000
_PAGE_ID_PATTERN = re.compile(r"[a-f0-9]{16}")
# Direction overrides can make text read differently from what was typed.
_BIDI_CONTROLS = frozenset("‪‫‬‭‮⁦⁧⁨⁩")


def clean_title(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("party_pages_title_invalid")
    title = unicodedata.normalize("NFC", " ".join(value.split()))
    if not 1 <= len(title) <= TITLE_MAX_LENGTH or any(
        unicodedata.category(char) in {"Cc", "Cf", "Cs", "Co", "Cn"} for char in title
    ):
        raise ValueError("party_pages_title_invalid")
    return title


def clean_content(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("party_pages_content_invalid")
    text = unicodedata.normalize("NFC", value.replace("\r\n", "\n").replace("\r", "\n"))
    if len(text) > CONTENT_MAX_LENGTH:
        raise ValueError("party_pages_content_too_long")
    # Format characters such as the emoji joiner stay allowed, unlike controls.
    if any(
        char in _BIDI_CONTROLS or (char not in "\n\t" and unicodedata.category(char) in {"Cc", "Cs"})
        for char in text
    ):
        raise ValueError("party_pages_content_invalid")
    return text


class PartyPages:
    """Ordered info pages persisted on the server."""

    def __init__(
        self,
        service: PartyService,
        state_dir: Path | None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._service = service
        self._clock = clock
        self._storage = state_dir / "party-pages.json" if state_dir is not None else None
        self._lock = threading.RLock()
        self._revision = 0
        self._pages: list[dict] = []
        self._load()
        service.register_action("pages.state", self._get_state)
        for name, handler in (
            ("pages.save", self._save),
            ("pages.delete", self._delete),
            ("pages.move", self._move),
        ):
            service.register_action(name, handler, manager_only=True)

    def _load(self) -> None:
        if self._storage is None:
            return
        try:
            data = json.loads(self._storage.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        if type(data.get("revision")) is int:
            self._revision = data["revision"]
        pages = data.get("pages")
        for item in pages[:MAX_PAGES] if isinstance(pages, list) else []:
            try:
                if not _PAGE_ID_PATTERN.fullmatch(item["id"]):
                    continue
                self._pages.append(
                    {
                        "id": item["id"],
                        "title": clean_title(item["title"]),
                        "content": clean_content(item["content"]),
                        "revision": int(item["revision"]),
                        "updated": int(item["updated"]),
                        "editor": str(item["editor"])[:32],
                    }
                )
            except (KeyError, TypeError, ValueError):
                continue

    def _changed_locked(self, page_id: str) -> None:
        if self._storage is not None:
            self._storage.parent.mkdir(parents=True, exist_ok=True)
            fd, name = tempfile.mkstemp(prefix=".party-pages-", dir=self._storage.parent)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    json.dump({"revision": self._revision, "pages": self._pages}, handle, ensure_ascii=False)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(name, self._storage)
            finally:
                Path(name).unlink(missing_ok=True)
        # Only the ids travel with the event; readers fetch the pages themselves.
        self._service.bus.publish("pages.changed", {"revision": self._revision, "page_id": page_id})

    def _find_locked(self, page_id: object) -> dict:
        page = next((item for item in self._pages if item["id"] == page_id), None)
        if page is None:
            raise ValueError("party_pages_unknown")
        return page

    def _get_state(self, client: PartyClient, _payload: dict) -> dict:
        with self._lock:
            return {
                "ok": True,
                "message": "ok",
                "pages": [dict(page) for page in self._pages],
                "revision": self._revision,
                "can_edit": self._service.is_manager(client),
            }

    def _save(self, client: PartyClient, payload: dict) -> dict:
        """Create a page (no id) or update one, refusing to overwrite a newer version."""
        title = clean_title(payload.get("title"))
        content = clean_content(payload.get("content"))
        page_id = payload.get("id")
        with self._lock:
            if page_id:
                page = self._find_locked(page_id)
                if payload.get("base_revision") != page["revision"]:
                    return {"ok": False, "message": "party_pages_conflict"}
            else:
                if len(self._pages) >= MAX_PAGES:
                    return {"ok": False, "message": "party_pages_limit_reached"}
                page = {"id": secrets.token_hex(8)}
                self._pages.append(page)
            self._revision += 1
            page.update(
                title=title,
                content=content,
                revision=self._revision,
                updated=int(self._clock() * 1000),
                editor=client.nickname,
            )
            self._changed_locked(page["id"])
            return {"ok": True, "message": "ok", "page": dict(page)}

    def _delete(self, _client: PartyClient, payload: dict) -> dict:
        with self._lock:
            page = self._find_locked(payload.get("id"))
            self._pages.remove(page)
            self._revision += 1
            self._changed_locked(page["id"])
        return {"ok": True, "message": "ok"}

    def _move(self, _client: PartyClient, payload: dict) -> dict:
        step = payload.get("step")
        if step not in (-1, 1):
            return {"ok": False, "message": "party_action_invalid"}
        with self._lock:
            page = self._find_locked(payload.get("id"))
            index = self._pages.index(page)
            target = index + step
            if 0 <= target < len(self._pages):
                self._pages[index], self._pages[target] = self._pages[target], page
                self._revision += 1
                self._changed_locked(page["id"])
        return {"ok": True, "message": "ok"}
