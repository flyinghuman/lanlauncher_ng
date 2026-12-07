"""In-memory LAN party event bus with bounded replay for Server-Sent Events."""

from __future__ import annotations

import json
import re
import secrets
import threading
from collections import deque
from dataclasses import dataclass

EVENT_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,3}$")
EVENT_TYPE_MAX_LENGTH = 64
EVENT_DATA_MAX_BYTES = 16 * 1024
DEFAULT_CAPACITY = 1000
RESYNC_EVENT = "party.resync"
# Minigames have their own channel (bus, stream and rate limit), so dozens of
# game updates per second never push chat or other party events out of the
# replay buffer or delay them. Game state is short-lived: a client that misses
# updates reloads the game state on "games.resync".
GAME_BUS_CAPACITY = 256
GAME_RESYNC_EVENT = "games.resync"
# On a relay stream (the party server reading a host's games, ADR-0005) an event
# for some players only carries their ids under this key; the reader removes it.
AUDIENCE_KEY = "_to"


@dataclass(frozen=True)
class PartyEvent:
    seq: int
    type: str
    data: dict
    encoded: str
    audience: frozenset[str] | None = None

    def visible_to(self, client_id: str) -> bool:
        return self.audience is None or client_id in self.audience


def format_sse(event_id: str, event_type: str, encoded_data: str) -> bytes:
    # json.dumps never emits raw newlines, so the payload is always one data line.
    return f"id: {event_id}\nevent: {event_type}\ndata: {encoded_data}\n\n".encode("utf-8")


class PartyEventBus:
    """Publish events with monotonically increasing IDs and replay recent ones.

    Event IDs are ``<epoch>:<seq>``. The epoch changes on every process start,
    so a client that reconnects with an ID from an earlier run (or one older
    than the ring buffer) is told to resync instead of silently missing events.
    """

    def __init__(self, capacity: int = DEFAULT_CAPACITY, *, epoch: str | None = None) -> None:
        self.epoch = epoch or secrets.token_hex(4)
        self._events: deque[PartyEvent] = deque(maxlen=max(1, int(capacity)))
        self._seq = 0
        self._closed = False
        self._condition = threading.Condition()

    @property
    def closed(self) -> bool:
        return self._closed

    @property
    def head(self) -> int:
        with self._condition:
            return self._seq

    def event_id(self, seq: int) -> str:
        return f"{self.epoch}:{seq}"

    def publish(
        self, event_type: str, data: dict | None = None, *, audience: set[str] | None = None
    ) -> PartyEvent:
        if (
            not isinstance(event_type, str)
            or len(event_type) > EVENT_TYPE_MAX_LENGTH
            or not EVENT_TYPE_PATTERN.fullmatch(event_type)
        ):
            raise ValueError("party_event_type_invalid")
        payload = dict(data or {})
        encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if len(encoded.encode("utf-8")) > EVENT_DATA_MAX_BYTES:
            raise ValueError("party_event_too_large")
        with self._condition:
            if self._closed:
                raise RuntimeError("party_event_bus_closed")
            self._seq += 1
            event = PartyEvent(
                seq=self._seq,
                type=event_type,
                data=payload,
                encoded=encoded,
                audience=frozenset(audience) if audience is not None else None,
            )
            self._events.append(event)
            self._condition.notify_all()
            return event

    def resume_point(self, last_event_id: str | None) -> tuple[int, bool]:
        """Return ``(seq to continue after, resync required)`` for a reconnect."""
        with self._condition:
            if not last_event_id:
                return self._seq, False
            epoch, _, raw_seq = str(last_event_id).partition(":")
            try:
                seq = int(raw_seq)
            except ValueError:
                return self._seq, True
            oldest = self._events[0].seq if self._events else self._seq + 1
            if epoch != self.epoch or seq > self._seq or seq < oldest - 1:
                return self._seq, True
            return seq, False

    def wait(self, after_seq: int, timeout: float) -> list[PartyEvent]:
        """Block until events newer than ``after_seq`` exist, the bus closes, or timeout."""
        with self._condition:
            if self._seq <= after_seq and not self._closed:
                self._condition.wait(timeout=max(0.0, timeout))
            # Newest first and stop at the first known event: streams wake for every
            # publish, so this must not walk the whole replay buffer each time.
            fresh: list[PartyEvent] = []
            for event in reversed(self._events):
                if event.seq <= after_seq:
                    break
                fresh.append(event)
            fresh.reverse()
            return fresh

    def wake(self) -> None:
        """Wake all waiters without publishing, e.g. so streams notice a stop flag."""
        with self._condition:
            self._condition.notify_all()

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()
