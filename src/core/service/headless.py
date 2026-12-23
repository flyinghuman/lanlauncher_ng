"""LLNG Headless (LLNG-510, LLNG-511): the server services without a window.

A headless server runs on a machine without a screen (a small server, a virtual machine). It has no
player and no wizard, so everything the wizard would ask comes from the command line, and what a
player would see on screen goes to the journal and to small files in the state folder:

* ``headless/server-code.txt``: the current approval code for pairing clients,
* ``headless/admin-password.txt``: the start password of the LAN party admin (created once, mode 0600).
  Players log in with it from a client and can change it there. The journal names the file, never the password.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import socket
import tempfile
import threading
from dataclasses import replace
from pathlib import Path
from typing import Callable

from src.core.service.settings_store import SettingsStore, UserSettings

HEADLESS_ENV = "LLNG_HEADLESS"
STATE_SUBDIR = "headless"
CODE_FILE = "server-code.txt"
PASSWORD_FILE = "admin-password.txt"
CODE_CHECK_SECONDS = 300.0
# No look-alike characters; the password is typed once by a person.
_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"

logger = logging.getLogger(__name__)


def wanted(args_headless: bool, environ: dict | None = None) -> bool:
    env = os.environ if environ is None else environ
    return bool(args_headless) or str(env.get(HEADLESS_ENV, "")).strip().lower() in {"1", "true", "yes"}


def default_nickname() -> str:
    host = socket.gethostname().split(".", 1)[0].strip() or "server"
    return f"LLNG {host}"[:32]


def default_user_settings(config) -> UserSettings:
    """What the first start of the normal application would use before anything is stored."""
    from src.core.service.app import default_linux_install_path  # noqa: PLC0415 - app imports much, only needed here

    return UserSettings(
        nickname="",
        theme="dark",
        log_level="WARNING",
        auto_start_sync=True,
        library_path_initialized=False,
        windows_game_drive_letter=config.windows_game_drive_letter,
        linux_install_path=default_linux_install_path("linux", config.library_path),
        lan_mode="server",
    )


def seed_settings(settings_path: str, defaults: UserSettings, *, library: str = "", nickname: str = "") -> UserSettings:
    """Server mode, the library folder and a nickname, without a wizard; keeps what is already set."""
    store = SettingsStore(settings_path)
    current = store.load(defaults)
    payload: dict = {"lan_mode": "server"}
    if library:
        payload["linux_install_path"] = library
    if nickname or not current.nickname.strip():
        payload["nickname"] = nickname or default_nickname()
    merged = store.merge_and_validate(current, payload)
    merged = replace(merged, library_path_initialized=True)
    store.save(merged)
    return merged


def first_value(settings_path: str, key: str, value: str) -> str:
    """A value from the unit file counts when it is new; later changes from a client stay (LLNG-587)."""
    if not value:
        return ""
    path = Path(settings_path).parent / "lan" / STATE_SUBDIR / "seeded.json"
    try:
        seeded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        seeded = {}
    if not isinstance(seeded, dict):
        seeded = {}
    if seeded.get(key) == value:
        return ""
    _write_private(path, json.dumps({**seeded, key: value}))
    return value


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".headless-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        try:
            os.chmod(name, 0o600)
        except OSError:
            pass
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def start_password(state_dir: Path, *, generate: Callable[[], str] | None = None) -> tuple[str, bool]:
    """The start password of the admin: read from its file, or made once. Returns (password, created)."""
    path = Path(state_dir) / STATE_SUBDIR / PASSWORD_FILE
    try:
        existing = path.read_text(encoding="utf-8").strip()
        if existing:
            return existing, False
    except OSError:
        pass
    password = (generate or (lambda: "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(14))))()
    _write_private(path, password + "\n")
    return password, True


class HeadlessAnnouncer:
    """Keeps the admin password and the approval code ready and visible while the server runs."""

    def __init__(self, state_dir: Path, *, admin, pairing, interval: float = CODE_CHECK_SECONDS) -> None:
        self._dir = Path(state_dir) / STATE_SUBDIR
        self._admin = admin
        self._pairing = pairing
        self._interval = interval
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_code = ""

    def announce_once(self) -> None:
        password, created = start_password(self._dir.parent)
        # An admin password that already exists (set by an admin from a client) stays.
        if self._admin.bootstrap_password(password) and created:
            logger.info("headless_admin_password_created file=%s", self._dir / PASSWORD_FILE)
        code = self._pairing.begin()
        if code != self._last_code:
            self._last_code = code
            seconds = self._pairing.remaining()
            _write_private(self._dir / CODE_FILE, f"{code}\n")
            # The code is meant to be read from the journal: it only lets a client ask to join.
            logger.warning("headless_server_code code=%s valid_hours=%d file=%s", code, seconds // 3600, self._dir / CODE_FILE)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="headless-announce", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.announce_once()
            except Exception:  # noqa: BLE001 - the server must keep running
                logger.exception("headless_announce_failed")
            self._stop.wait(self._interval)

    def stop(self) -> None:
        self._stop.set()
