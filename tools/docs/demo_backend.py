"""Demo backend for documentation screenshots.

Runs the real local API server (src.core.api.server) with a real catalog
database and a real LAN party hub in server role. Open-source game titles and
demo players fill the catalog and every party feature through the same actions
the launcher uses, so the screenshots follow code changes. Only the parts that
need a running sync provider or a real machine (provider status, traffic,
platform details) are fixed demo values.

Usage (manual look): python tools/docs/demo_backend.py --locale de --port 18990
"""

from __future__ import annotations

import argparse
import hashlib
import io
import tempfile
import threading
import time
import math
from pathlib import Path
from typing import Any, Callable

import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.core.api.server import create_server  # noqa: E402
from src.core.catalog.repository import CatalogRepository  # noqa: E402
from src.core.catalog.repository import ListQuery  # noqa: E402
from src.core.db.store import open_database  # noqa: E402
from src.core.party.beamer import BeamerServer  # noqa: E402
from src.core.party import colony, colony_rules  # noqa: E402
from src.core.party.hub import PartyHub  # noqa: E402
from src.core.service.settings_store import default_ui_preferences  # noqa: E402

HOST_ID = "-".join(["HOSTAAA"] * 8)
NETBOOT_TOOL = "llng-game-system"

# Open-source games only (titles, short descriptions in our own words).
GAMES = [
    # id, title, genre, size GB, players, year, install state, description EN, description DE
    ("0ad", "0 A.D.", 1, 3.4, "8", "2023", "installed",
     "Historical real-time strategy with economy, armies and naval battles.",
     "Historische Echtzeit-Strategie mit Wirtschaft, Armeen und Seeschlachten."),
    ("supertuxkart", "SuperTuxKart", 2, 1.1, "8", "2024", "installed",
     "Kart racing with items, battle arenas and online or LAN races.",
     "Kart-Rennen mit Extras, Kampfarenen und Rennen online oder im LAN."),
    ("xonotic", "Xonotic", 3, 1.0, "16", "2023", "installed",
     "Fast arena shooter with many weapons and game modes.",
     "Schneller Arena-Shooter mit vielen Waffen und Spielmodi."),
    ("openttd", "OpenTTD", 4, 0.2, "16", "2024", "installing",
     "Build a transport empire with trains, ships, buses and planes.",
     "Baue ein Transport-Imperium mit Zügen, Schiffen, Bussen und Flugzeugen."),
    ("teeworlds", "Teeworlds", 3, 0.1, "16", "2022", "downloading",
     "Cute 2D shooter with grappling hooks and capture the flag.",
     "Niedlicher 2D-Shooter mit Enterhaken und Capture the Flag."),
    ("warzone2100", "Warzone 2100", 1, 1.4, "10", "2024", "installed",
     "Post-apocalyptic strategy with unit design and base building.",
     "Postapokalyptische Strategie mit Einheitendesign und Basisbau."),
    ("redeclipse", "Red Eclipse", 3, 1.3, "16", "2023", "synced",
     "Parkour-heavy arena shooter with a built-in level editor.",
     "Arena-Shooter mit Parkour-Bewegung und eingebautem Level-Editor."),
    ("hedgewars", "Hedgewars", 5, 0.2, "8", "2023", "installed",
     "Turn-based artillery game with hedgehogs and silly weapons.",
     "Rundenbasiertes Artilleriespiel mit Igeln und schrägen Waffen."),
    ("wesnoth", "The Battle for Wesnoth", 5, 0.5, "9", "2024", "update",
     "Turn-based fantasy strategy with campaigns and multiplayer maps.",
     "Rundenbasierte Fantasy-Strategie mit Kampagnen und Mehrspielerkarten."),
    ("luanti", "Luanti", 6, 0.1, "32", "2024", "missing",
     "Voxel sandbox for building, survival and many community games.",
     "Voxel-Sandbox zum Bauen und Überleben mit vielen Community-Spielen."),
    ("unvanquished", "Unvanquished", 3, 1.6, "24", "2024", "missing",
     "Team shooter where humans fight alien builders.",
     "Team-Shooter: Menschen gegen außerirdische Baumeister."),
    ("mindustry", "Mindustry", 1, 0.2, "8", "2024", "queued",
     "Factory building and tower defence with co-op and PvP.",
     "Fabrikbau und Tower Defense mit Koop und PvP."),
]
GENRES = [
    (1, "Strategy", "Strategie"),
    (2, "Racing", "Rennspiel"),
    (3, "Shooter", "Shooter"),
    (4, "Simulation", "Simulation"),
    (5, "Turn-based", "Rundenbasiert"),
    (6, "Sandbox", "Sandbox"),
]
PLAYERS = [
    ("PIXELFX", "Pixelfox"), ("BYTEKNI", "Byteknight"), ("LUMENXX", "Lumen"),
    ("KESTREL", "Kestrel"), ("NOVASTR", "Nova"), ("QUILLXX", "Quill"),
]

TEXT = {
    "en": {
        "nickname": "Orbit",
        "chat": [
            ("Pixelfox", "Who is up for a round of Xonotic?"),
            ("Kestrel", "Me! Give me two minutes."),
            ("Lumen", "Pizza order closes at 20:00."),
            ("Byteknight", "Tournament bracket is up, check the Tournaments tab."),
        ],
        "announcement": "Welcome to the LAN! Wi-Fi details are on the Info tab.",
        "pages": [
            ("Welcome", "# Welcome\n\nNice to have you here! Please find your seat in the **seat plan**.\n\n"
                        "- Wi-Fi: `LAN-Party` / see the board at the entrance\n- Quiet hours: 03:00 to 09:00\n"
                        "- Trash and bottles go to the kitchen"),
            ("Schedule", "# Schedule\n\n- **Fri 18:00** arrival and setup\n- **Fri 20:00** pizza\n"
                         "- **Sat 14:00** SuperTuxKart cup\n- **Sat 20:00** Xonotic tournament\n- **Sun 12:00** tidy up"),
        ],
        "tournament": "Xonotic Cup",
        "schedule": [
            ("game", "0ad", "0 A.D.", -3, -1, "", None), ("food", "", "Pizza time", -1, 0, "Order closes at 20:00", None),
            ("game", "xonotic", "Xonotic Cup", 0, 2, "Bracket in the tournament tab", "cup"),
            ("game", "supertuxkart", "SuperTuxKart", 1, 3, "", None), ("game", "openttd", "OpenTTD", 3, 5, "", None),
            ("game", "minigame:glowtrail", "Glowtrail round", 0, 1, "", None),
            ("ceremony", "", "Awards", 5, 6, "", None), ("break", "", "Night break", 6, 10, "", None),
            ("game", "wesnoth", "Wesnoth", 20, 22, "", None),
        ],
        "tournament2": "SuperTuxKart Grand Prix",
        "folder": "Maps",
        "notice": "Order until 20:00, pickup at 20:45.",
        "songs": ["Neon Highway", "Pixel Rain", "Midnight Respawn", "Low Orbit"],
        "drinks": [("Cola", 150), ("Club-Mate", 200), ("Water", 100)],
        "orders": [
            ("Pixelfox", "12", 1, "32 cm", "extra cheese", 950),
            ("Kestrel", "23a", 2, "26 cm", "", 780),
            ("Lumen", "7", 1, "32 cm", "no onions", 890),
        ],
        "root_files": [("lan-checklist.txt", b"Bring: PC, screen, headset, power strip, network cable.\n")],
        "files": [("readme.txt", b"Map pack for the Xonotic tournament.\n"), ("rules.txt", b"Best of three, no camping.\n")],
    },
    "de": {
        "nickname": "Orbit",
        "chat": [
            ("Pixelfox", "Wer hat Lust auf eine Runde Xonotic?"),
            ("Kestrel", "Ich! Gebt mir zwei Minuten."),
            ("Lumen", "Die Pizzabestellung schließt um 20 Uhr."),
            ("Byteknight", "Der Turnierbaum steht, schaut in den Turniere-Tab."),
        ],
        "announcement": "Willkommen auf der LAN! Die WLAN-Daten stehen im Info-Tab.",
        "pages": [
            ("Willkommen", "# Willkommen\n\nSchön, dass ihr da seid! Sucht euch bitte einen Platz im **Sitzplan**.\n\n"
                           "- WLAN: `LAN-Party` / siehe Aushang am Eingang\n- Nachtruhe: 03:00 bis 09:00 Uhr\n"
                           "- Müll und Flaschen bitte in die Küche"),
            ("Ablauf", "# Ablauf\n\n- **Fr 18:00** Ankunft und Aufbau\n- **Fr 20:00** Pizza\n"
                       "- **Sa 14:00** SuperTuxKart-Cup\n- **Sa 20:00** Xonotic-Turnier\n- **So 12:00** Aufräumen"),
        ],
        "tournament": "Xonotic-Cup",
        "schedule": [
            ("game", "0ad", "0 A.D.", -3, -1, "", None), ("food", "", "Pizza-Zeit", -1, 0, "Bestellung bis 20 Uhr", None),
            ("game", "xonotic", "Xonotic-Cup", 0, 2, "Turnierbaum im Turniere-Tab", "cup"),
            ("game", "supertuxkart", "SuperTuxKart", 1, 3, "", None), ("game", "openttd", "OpenTTD", 3, 5, "", None),
            ("game", "minigame:glowtrail", "Glowtrail-Runde", 0, 1, "", None),
            ("ceremony", "", "Siegerehrung", 5, 6, "", None), ("break", "", "Nachtruhe", 6, 10, "", None),
            ("game", "wesnoth", "Wesnoth", 20, 22, "", None),
        ],
        "tournament2": "SuperTuxKart Grand Prix",
        "folder": "Karten",
        "notice": "Bestellung bis 20 Uhr, Abholung um 20:45 Uhr.",
        "songs": ["Neon Highway", "Pixel Rain", "Midnight Respawn", "Low Orbit"],
        "drinks": [("Cola", 150), ("Club-Mate", 200), ("Wasser", 100)],
        "orders": [
            ("Pixelfox", "12", 1, "32 cm", "extra Käse", 950),
            ("Kestrel", "23a", 2, "26 cm", "", 780),
            ("Lumen", "7", 1, "32 cm", "ohne Zwiebeln", 890),
        ],
        "root_files": [("lan-checkliste.txt", "Mitbringen: PC, Monitor, Headset, Mehrfachsteckdose, Netzwerkkabel.\n".encode())],
        "files": [("liesmich.txt", b"Kartenpaket fuer das Xonotic-Turnier.\n"), ("regeln.txt", b"Best of three, kein Campen.\n")],
    },
}


def _client_id(code: str) -> str:
    return "-".join([code] * 8)


def _cover_svg(game_id: str, title: str) -> str:
    """Abstract generated cover: colours from the id, no game artwork."""
    digest = hashlib.sha256(game_id.encode()).hexdigest()
    hue_a, hue_b = int(digest[:2], 16) * 360 // 256, int(digest[2:4], 16) * 360 // 256
    shapes = []
    for index in range(6):
        part = digest[8 + index * 6: 14 + index * 6]
        x, y, r = int(part[:2], 16) * 350 // 256, int(part[2:4], 16) * 250 // 256, 20 + int(part[4:6], 16) % 70
        shapes.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="hsla({(hue_a + index * 25) % 360},80%,70%,0.18)"/>')
    initials = "".join(word[0] for word in title.replace(".", " ").split()[:2]).upper()
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="350" height="250" viewBox="0 0 350 250">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="hsl({hue_a},65%,32%)"/>'
        f'<stop offset="1" stop-color="hsl({hue_b},70%,18%)"/></linearGradient></defs>'
        '<rect width="350" height="250" fill="url(#g)"/>' + "".join(shapes) +
        f'<text x="175" y="118" text-anchor="middle" font-family="sans-serif" font-size="64" font-weight="700" '
        f'fill="rgba(255,255,255,0.22)">{initials}</text></svg>'
    )


def _stub(result: Any = None) -> Callable[..., Any]:
    def call(*_args, **_kwargs):
        return {"ok": True, "message": "ok"} if result is None else result
    return call


class DemoBackend:
    def __init__(self, locale: str, port: int = 0) -> None:
        self.locale = locale if locale in TEXT else "en"
        self.text = TEXT[self.locale]
        self._temp = tempfile.TemporaryDirectory(prefix="llng-docs-")
        self.root = Path(self._temp.name)
        self._speed_tick = 0
        self._beamer = None
        self.repo = self._build_catalog()
        self.settings = self._settings()
        self.hub = PartyHub(
            self.root / "party", device_id=lambda: HOST_ID, nickname=lambda: self.settings["nickname"],
            host="127.0.0.1", port=0, probe_port=0,
            game_title=lambda game_id: next((g[1] for g in GAMES if g[0] == game_id), game_id),
            game_size=lambda game_id: next((g[3] for g in GAMES if g[0] == game_id), 0.0),
        )
        self.hub.refresh("server")
        self._seed_party()
        self.server = self._create_server(port)
        self.port = self.server.server_address[1]
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True, name="docs-demo-api")

    # -- catalog -------------------------------------------------------------
    def _build_catalog(self) -> CatalogRepository:
        db = open_database(str(self.root / "catalog.db"))
        conn = db.connection
        covers = self.root / "covers"
        covers.mkdir()
        with conn:
            conn.executemany("INSERT INTO genres(id, name_en, name_de) VALUES (?, ?, ?)", GENRES)
            for game_id, title, genre, size, players, year, _state, text_en, text_de in GAMES:
                conn.execute(
                    "INSERT INTO game_catalog(id, title_en, title_de, key, release_year, size_gb, readme_en, readme_de,"
                    " max_players, genre_id, version, game_provider_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (game_id, title, title, game_id.upper(), year, size, text_en, text_de, players, genre, "1.0", "iroh"),
                )
                (covers / f"{game_id}.svg").write_text(_cover_svg(game_id, title), encoding="utf-8")
            # A tool entry (kind "tool"): the netboot image is listed in the Tools section, never as a game tile.
            conn.execute(
                "INSERT INTO game_catalog(id, title_en, title_de, key, release_year, size_gb, readme_en, readme_de,"
                " max_players, genre_id, version, game_provider_type, kind, tool_type)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (NETBOOT_TOOL, "LLNG Game System (network boot)", "LLNG Spielsystem (Netzwerk-Boot)", "LLNGNETBOOT", "2026",
                 3.4, "", "", "", 1, "2026.12.22", "iroh", "tool", "netboot-image"),
            )
        repo = CatalogRepository(conn, metadata_root=self.root / "metadata")
        for game_id, *_rest in GAMES:
            state = _rest[5]
            if state in {"installed", "installing", "update", "downloading"}:
                repo.set_install_state(game_id, "installed" if state == "update" else state, "0.9" if state == "update" else "1.0")
        return repo

    def _settings(self) -> dict:
        prefs = {**default_ui_preferences(), "seasonal": False, "cursor_trail": False, "boot_sequence": False, "sounds": False}
        return {
            "nickname": self.text["nickname"], "theme": "dark", "log_level": "WARNING", "auto_start_sync": True,
            "sync_only_mode": False, "library_path_initialized": True, "windows_game_drive_letter": "D",
            "linux_install_path": "/srv/games", "linux_windows_runtime": "wine", "linux_proton_path": "",
            "linux_proton_ge_path": "", "lan_mode": "server", "platform": "linux",
            "effective_library_path": "/srv/games", "ui_preferences": prefs,
            "provider_interfaces": self._providers(),
        }

    def _netboot_call(self, method: str, action: str, body: dict) -> dict:
        """Fixed state of the network boot section: running beside the router's DHCP (proxyDHCP) with two computers booting."""
        now = time.time()
        if action == "events":
            # What the console shows: two computers asking for an address, a name and the image.
            rows = [
                ("system", "sys_started", "192.168.1.10"), ("dhcp", "PXE(eth0) 52:54:00:77:00:53 proxy", ""),
                ("tftp", "sent ipxe.efi to 192.168.1.41", "192.168.1.41"), ("http", "boot.ipxe", "192.168.1.41"),
                ("dns", "A llng-server.lan", "192.168.1.41"), ("http", "vmlinuz: download started", "192.168.1.41"),
                ("dns", "A ouisync.example.org", "192.168.1.57"), ("http", "rootfs.sfs: 60 %", "192.168.1.41"),
                ("dhcp", "PXE(eth0) 52:54:00:77:00:61 proxy", ""), ("http", "rootfs.sfs: download started", "192.168.1.57"),
            ]
            events = [{"seq": i + 1, "ts": now - 40 + i * 3, "kind": k, "text": text, "client": who} for i, (k, text, who) in enumerate(rows)]
            return {"ok": True, "seq": len(events), "events": [e for e in events if e["seq"] > int(body.get("since", 0) or 0)]}
        files = {"vmlinuz": {"sent": 17_723_904, "total": 17_723_904}, "rootfs.sfs": {"sent": 1_900_000_000, "total": 3_223_990_272}}
        state = {
            "supported": True, "enabled": True, "running": True,
            "settings": {"enabled": True, "image_id": NETBOOT_TOOL, "interface": "", "dhcp_mode": "proxy",
                         "dhcp_range_start": "", "dhcp_range_end": "", "dhcp_gateway": "", "dhcp_lease": "12h",
                         "dns_enabled": True, "dns_upstream": ["1.1.1.1", "9.9.9.9"], "dns_domain": "lan",
                         "dns_hostname": "llng-server", "http_port": 28390},
            "interfaces": [{"name": "eth0", "address": "192.168.1.10", "prefix": 24}],
            "image": None, "image_state": "ready",
            "tools": [{"id": NETBOOT_TOOL, "title": "LLNG Game System (network boot)" if self.locale == "en" else "LLNG Spielsystem (Netzwerk-Boot)",
                       "ready": True, "version": "2026.12.22"}],
            "privileges": {"available": True, "granted": True},
            "server": {"address": "192.168.1.10", "interface": "eth0", "http_port": 28390},
            "clients": [{"address": "192.168.1.41", "files": files, "last_seen": now},
                        {"address": "192.168.1.57", "files": {k: {"sent": v["total"], "total": v["total"]} for k, v in files.items()}, "last_seen": now}],
            "leases": [], "error": "", "warnings": [], "started_at": now - 600,
        }
        return {"ok": True, "state": state} if method == "GET" else {"ok": True, "state": state}

    @staticmethod
    def _providers() -> list[dict]:
        return [
            {"provider_type": "iroh", "title": "LLNG Share", "iframe_url": "", "open_url": "", "available": True,
             "running": True, "state": "running", "pid": 4242, "last_error": ""},
            {"provider_type": "resilio", "title": "Resilio", "iframe_url": "", "open_url": "", "available": False,
             "running": False, "state": "disabled", "pid": None, "last_error": ""},
        ]

    def _lan_server_settings(self) -> dict:
        """The server settings with the demo catalog as the list of available games (LLNG-539)."""
        items = self.repo.list_games(ListQuery(locale=self.locale, page_size=0)).get("items", [])
        return {
            "ok": True, "settings": {"lan_title": "LAN Demo", "disable_games": []},
            "assets": [{"game_id": item["id"], "title_en": item["title"], "title_de": item["title"]} for item in items],
        }

    def _speed(self, *_args) -> dict:
        # A calm, repeating traffic pattern for the top bar chart.
        self._speed_tick += 1
        wave = (self._speed_tick % 24) / 24
        shape = 0.55 + 0.45 * abs(1 - 2 * wave)
        return {"download_bps": int(14_000_000 * shape), "upload_bps": int(4_500_000 * (1.2 - shape)),
                "library_total_bytes": 1000 * 1024**3, "library_free_bytes": 318 * 1024**3,
                "disk_read_bps": 900_000, "disk_write_bps": int(9_000_000 * shape), "disk_total_bps": 900_000 + int(9_000_000 * shape), "sync_pid": 4242}

    def _game_sync_status(self, game_id: str) -> dict:
        if game_id == NETBOOT_TOOL:
            return {"active": True, "progress_percent": 100, "install_state": "missing", "sync_state": "idle",
                    "installed": False, "needs_update": False, "download_only": True, "down_speed": 0,
                    "upload_speed": 0, "down_eta": 0}
        state = next((g[6] for g in GAMES if g[0] == game_id), "missing")
        installing = state == "installing"
        if state in {"queued", "synced"}:
            # Complete downloads: next in line, and one that was only downloaded.
            return {"active": True, "progress_percent": 100, "install_state": "missing",
                    "sync_state": "ready_to_install", "installed": False, "needs_update": False,
                    "install_waiting": True, "install_queue_position": 1 if state == "queued" else None,
                    "download_only": state == "synced", "down_speed": 0, "upload_speed": 0, "down_eta": 0}
        if state == "downloading":
            return {"active": True, "progress_percent": 45, "install_state": state, "sync_state": state,
                    "installed": False, "needs_update": False, "down_speed": 6_100_000, "upload_speed": 0, "down_eta": 40}
        return {"install_phase": "extracting" if installing else "", "install_percent": 63 if installing else None,
                "distribution_paused": game_id == "xonotic",
                "active": state != "missing" and game_id not in {"xonotic", "hedgewars"}, "progress_percent": 63 if installing else (100 if state != "missing" else 0),
                "install_state": "installed" if state == "update" else state, "sync_state": "syncing" if installing else "idle",
                "installed": state in {"installed", "update"}, "needs_update": state == "update",
                "down_speed": 7_400_000 if installing else 0, "upload_speed": 0, "down_eta": 95 if installing else 0}

    def _share_channels(self) -> dict:
        def channel(name, size, done, peers, publishing=False):
            return {
                "name": name, "publishing": publishing, "paused": False, "error": "",
                "phase": "publishing" if publishing else ("complete" if done == size else "downloading"),
                "total_bytes": size, "done_bytes": done, "downloaded": done, "uploaded": size // 3,
                "peers": sum(1 for peer in demo_peers[:peers] if peer["connected"]), "peer_list": demo_peers[:peers],
                "path": name, "outside_library": False,
            }

        def peer(start, address, rtt, received, sent, publisher=False, local=False, direct=True):
            return {"id": start * 8, "connected": rtt is not None, "direct": direct, "address": address,
                    "rtt_ms": rtt, "received": received, "sent": sent, "publisher": publisher, "local": local}

        demo_peers = [
            peer("7c1e9a40b2", "203.0.113.20:4433", 31, 410_000_000, 0, publisher=True),
            peer("a94f03d781", "192.168.10.23:4433", 1, 960_000_000, 220_000_000, local=True),
            peer("3be27c5510", "192.168.10.41:4433", 2, 540_000_000, 310_000_000, local=True),
            peer("e0d8146f9a", "https://relay.example.org/", None, 0, 120_000_000, direct=False),
        ]

        return {
            "available": True,
            "channels": [
                channel("ng_provider", 2_400_000_000, 2_400_000_000, 3),
                channel("SuperTuxKart", 1_500_000_000, 630_000_000, 4),
                channel("0 A.D.", 3_960_000_000, 3_960_000_000, 2),
            ],
        }

    def _act(self, client, action: str, payload: dict | None = None) -> dict:
        result = self.hub.service.perform(client, action, payload or {})
        if not result.get("ok"):
            raise RuntimeError(f"demo seed {action} failed: {result}")
        return result

    def _seed_party(self) -> None:
        text = self.text
        registry, service = self.hub.registry, self.hub.service
        host = self.hub.admin_identity()
        players = {}
        for code, name in PLAYERS:
            client_id = _client_id(code)
            registry.issue(client_id)
            registry.set_nickname(client_id, name)
            client = registry.get(client_id)
            service.stream_opened(client)
            players[name] = client
        # Who plays what and who has what.
        self._act(players["Pixelfox"], "activity.set", {"game_id": "xonotic", "title": "Xonotic"})
        self._act(players["Kestrel"], "activity.set", {"game_id": "xonotic", "title": "Xonotic"})
        self._act(players["Nova"], "activity.set", {"game_id": "supertuxkart", "title": "SuperTuxKart"})
        libraries = {
            "Pixelfox": (["xonotic", "0ad", "supertuxkart", "hedgewars"], [], {}),
            "Byteknight": (["xonotic", "0ad", "warzone2100"], ["wesnoth"], {"supertuxkart": 72}),
            "Lumen": (["supertuxkart", "hedgewars", "mindustry"], [], {"xonotic": 35}),
            "Kestrel": (["xonotic", "supertuxkart", "0ad"], [], {}),
            "Nova": (["supertuxkart", "xonotic", "wesnoth"], [], {"openttd": 88}),
            "Quill": (["0ad", "warzone2100", "mindustry"], [], {}),
        }
        for name, (installed, update, downloading) in libraries.items():
            self._act(players[name], "downloads.report", {"installed": installed, "update": update, "downloading": downloading})
        self.hub.report_downloads(["0ad", "supertuxkart", "xonotic", "warzone2100", "hedgewars", "mindustry"], ["wesnoth"], {"openttd": 63})
        # Chat and an announcement.
        for name, message in text["chat"]:
            self._act(players[name], "chat.send", {"text": message})
        self._act(host, "announcement.send", {"text": text["announcement"]})
        # Info pages.
        for title, content in text["pages"]:
            self._act(host, "pages.save", {"title": title, "content": content})
        # Seat plan: two tables of four, most seats taken.
        seats = [[x, y] for y in (0, 2) for x in range(4)]
        self._act(host, "seats.layout", {"columns": 4, "rows": 3, "seats": seats})
        self._act(host, "seats.claim", {"x": 0, "y": 0})
        for (name, client), (x, y) in zip(players.items(), [(1, 0), (2, 0), (3, 0), (0, 2), (1, 2), (3, 2)]):
            self._act(client, "seats.claim", {"x": x, "y": y})
        # Tournaments: one running bracket with first results, one open for sign-up.
        cup = self._act(host, "tournament.create", {"title": text["tournament"], "format": "single", "team_size": 1, "game_id": "xonotic"})
        cup_id = cup.get("id") or cup.get("tournament", {}).get("id")
        for client in players.values():
            self._act(client, "tournament.join", {"id": cup_id})
        self._act(host, "tournament.join", {"id": cup_id})
        self._act(host, "tournament.add_entrant", {"id": cup_id, "name": "Guest Mira" if self.locale == "en" else "Gast Mira"})
        self._act(host, "tournament.start", {"id": cup_id})
        state = self._act(host, "tournament.state")
        matches = next(t for t in state["tournaments"] if t["id"] == cup_id)["matches"]
        for match in [m for m in matches if m.get("a") and m.get("b")][:3]:
            self._act(host, "tournament.set_result", {"id": cup_id, "match": match["id"], "score_a": 3, "score_b": 1})
        gp = self._act(host, "tournament.create", {"title": text["tournament2"], "format": "round_robin", "team_size": 1, "game_id": "supertuxkart"})
        gp_id = gp.get("id") or gp.get("tournament", {}).get("id")
        for name in ("Nova", "Lumen", "Quill"):
            self._act(players[name], "tournament.join", {"id": gp_id})
        # Schedule: a plan around "now" over two days, with a game running, one in parallel and a tournament link.
        hour = 3600 * 1000
        base = int(time.time() * 1000) // hour * hour
        self._act(host, "schedule.settings", {"start_ms": base - 3 * hour, "end_ms": base + 27 * hour, "grid_minutes": 30, "remind_minutes": 10})
        for kind, game_id, title, begin, end, note, link in text["schedule"]:
            entry = {"kind": kind, "title": title, "note": note, "start_ms": base + begin * hour, "end_ms": base + end * hour,
                     "tournament_id": cup_id if link else ""}
            if game_id.startswith("minigame:"):
                entry["minigame"] = game_id.removeprefix("minigame:")
            elif game_id:
                entry["game_id"] = game_id
            self._act(host, "schedule.add", entry)
        # Food order and drinks tally.
        self._act(host, "food.open")
        self._act(host, "food.set_notice", {"text": text["notice"]})
        for name, number, quantity, size, wishes, price in text["orders"]:
            self._act(players[name], "food.order_add", {"name": name, "number": number, "quantity": quantity, "size": size,
                                                         "wishes": wishes, "price_cents": price})
        self._act(host, "food.order_add", {"name": text["nickname"], "number": "4", "quantity": 1, "size": "32 cm",
                                            "wishes": "", "price_cents": 820})
        items = [self._act(host, "tally.item_save", {"name": name, "price_cents": price})["item"] for name, price in text["drinks"]]
        for name, item, quantity in (("Pixelfox", 1, 3), ("Kestrel", 0, 2), ("Lumen", 2, 1), ("Byteknight", 1, 2)):
            self._act(host, "tally.add", {"name": name, "item_id": items[item]["id"], "quantity": quantity})
        # LAN expenses, the fee per person and somebody without a launcher.
        german = self.locale == "de"
        for title, amount in (("Raummiete" if german else "Room rent", 45000), ("Strom" if german else "Power", 9000)):
            self._act(host, "tally.expense_save", {"title": title, "amount_cents": amount, "note": ""})
        self._act(host, "tally.fee_save", {"price_cents": 3000, "participants": 18})
        self._act(host, "tally.person_save", {"name": "Robin"})
        self._act(host, "tally.add", {"name": "Robin", "client_id": "", "item_id": "lanfee", "quantity": 1})
        # Jukebox: something playing, a queue with votes.
        self._act(host, "files.folder_create", {"name": "Musik" if self.locale == "de" else "Music"})
        music = self._act(host, "files.state")["files"]["folders"][-1]["id"]
        for client, song in zip(list(players.values()), text["songs"]):
            data = b"ID3" + bytes(2048)
            self.hub.files.receive(client, f"{song}.mp3", len(data), io.BytesIO(data), music)
            stored = next(f for f in self._act(host, "files.state")["files"]["files"] if f["name"] == f"{song}.mp3")
            self._act(client, "jukebox.add", {"file_id": stored["id"]})
        queue = self._act(host, "jukebox.state")
        self._act(host, "jukebox.next")
        for client in list(players.values())[:3]:
            entry = self._act(host, "jukebox.state").get("queue", [])
            if entry:
                self._act(client, "jukebox.vote", {"id": entry[-1]["id"]})
        del queue
        # Shared files in a folder.
        self._act(host, "files.folder_create", {"name": text["folder"]})
        folder = next(f["id"] for f in self._act(host, "files.state")["files"].get("folders", []) if f["name"] == text["folder"])
        for (name, data), uploader in zip(text["files"], ("Byteknight", "Lumen")):
            self.hub.files.receive(players[uploader], name, len(data), io.BytesIO(data), folder)
        for name, data in text["root_files"]:
            self.hub.files.receive(players["Quill"], name, len(data), io.BytesIO(data))
        # Open minigames of other players, so the game lists have entries (LLNG-392).
        race = self._act(players["Pixelfox"], "skidfire.create")["room"]
        race_id = self._act(players["Pixelfox"], "skidfire.state", {"room": race})["round"]["id"]
        self._act(players["Pixelfox"], "skidfire.add_bot", {"room": race, "round": race_id})
        self._act(players["Byteknight"], "skidfire.join", {"room": race, "round": race_id})
        duel = self._act(players["Nova"], "arcfall.create")["room"]
        duel_id = self._act(players["Nova"], "arcfall.state", {"room": duel})["round"]["id"]
        self._act(players["Kestrel"], "arcfall.join", {"room": duel, "round": duel_id})
        self._act(players["Quill"], "cards.create", {"game": "skat"})
        for game in ("metrolink",):
            room = self._act(players["Nova"], game + ".create")["room"]
            rid = self._act(players["Nova"], game + ".state", {"room": room})["round"]["id"]
            self._act(host, game + ".join", {"room": room, "round": rid})
        # A Swarm Watch waiting for players; its team plays by itself once somebody starts it (LLNG-498).
        watch = self._act(players["Kestrel"], "swarmwatch.create")["room"]
        watch_id = self._act(players["Kestrel"], "swarmwatch.state", {"room": watch})["round"]["id"]
        for name in ("Nova", "Byteknight"):
            self._act(players[name], "swarmwatch.join", {"room": watch, "round": watch_id})
        team = [players[name] for name in ("Kestrel", "Nova", "Byteknight")] + [host]
        threading.Thread(target=self._play_swarm, args=(watch, team), daemon=True, name="demo-swarmwatch").start()
        self._seed_colony(host)
        # Lumen's race runs on Lumen's own computer (ADR-0005), registered the normal way.
        self._host_on_player(players["Lumen"], "skidfire")
        # A child's device and the list of games for children (LLNG-475).
        self.hub.service.perform(host, "kids.set_games", {"games": ["supertuxkart", "hedgewars", "mindustry", "openttd"]})
        self.hub.service.perform(host, "kids.set_child", {"client_id": players["Quill"].client_id, "child": True})
        # A game vote with a few ballots.
        vote = self._act(players["Lumen"], "vote.start", {"options": [{"game_id": g, "title": t} for g, t in (
            ("xonotic", "Xonotic"), ("supertuxkart", "SuperTuxKart"), ("0ad", "0 A.D."))], "duration_seconds": 300})
        for client, index in zip(list(players.values()), (0, 0, 1, 0, 2)):
            self._act(client, "vote.cast", {"poll_id": vote["poll"]["id"], "game_id": ("xonotic", "supertuxkart", "0ad")[index]})

    def _seed_colony(self, host) -> None:
        """A grown colony of the host, so Space Engineer opens with buildings (LLNG-610)."""
        town = colony_rules.new_colony(7)
        for index, kind in enumerate(("habitat", "solar", "icewell", "farm", "oxygen", "canteen", "wind", "shield", "forest", "mine", "smelter", "habitat",
                                      "warehouse", "lab", "alloyworks", "refinery", "factory", "hydrogen", "geothermal",
                                      "geothermal", "geothermal", "shipyard")):
            level = 1 + index % 3
            parts = colony_rules.blueprint(kind, index + 3)
            for step in range(2, level + 1):
                parts = colony_rules.extension(parts, kind, step, index)
            for part in parts:
                part["done"] = True
            town["buildings"].append({"id": index + 1, "kind": kind, "level": level, "plot": index, "damaged": False, "project": "", "parts": parts})
        town["next_id"] = len(town["buildings"]) + 1
        town["buildings"][-1]["level"] = 2  # two stages of the ship stand
        town["population"] = 2400
        town["stock"].update(alloy=90, fuel=140, machines=45, research=520)
        del town["tubes"]  # loading connects what already stands
        colony.shared().save(host.client_id, town)

    def _play_swarm(self, room: str, team: list) -> None:
        """Keeps the demo team of Swarm Watch moving and firing while its game runs."""
        while not self.hub.service.game_bus.closed:
            time.sleep(0.1)
            if room not in self.hub.swarmwatch.room_ids():
                return
            engine = self.hub.swarmwatch.engine(room)
            orders = []
            # The engine's own lock: its loop walks the same dicts.
            with engine._lock:
                game = engine._round
                if game is None or game["status"] != "running":
                    continue
                if game["phase"] == "prepare" and not game["wave"]:
                    # Start with the wave of the first queen and a team that has something to show.
                    game["wave"] = 4
                    for player in game["players"].values():
                        player.update(upgrades={"multi": 2, "damage": 2, "orbit": 2, "vigor": 8}, hp=300.0)
                if game["phase"] != "wave":
                    continue
                if game["tick"] > 360:
                    # Enough for the picture of the fight: the wave ends and the upgrades are offered.
                    game["queue"].clear()
                    game["enemies"].clear()
                    continue
                for index, client in enumerate(team):
                    player = game["players"].get(client.client_id)
                    enemies = list(game["enemies"].values())
                    if player is None or not enemies:
                        continue
                    near = min(enemies, key=lambda e: math.hypot(e["x"] - player["x"], e["y"] - player["y"]))
                    # Around a spot of their own, so the team stays spread out.
                    home = math.tau * index / len(team) + game["tick"] / 90
                    dx, dy = 480 + 170 * math.cos(home) - player["x"], 320 + 120 * math.sin(home) - player["y"]
                    length = max(40.0, math.hypot(dx, dy))
                    orders.append((client, {
                        "room": room, "round": game["id"], "x": dx / length, "y": dy / length, "fire": True,
                        "aim": math.atan2(near["y"] - player["y"], near["x"] - player["x"]),
                    }))
            # Sent without the lock: the way in takes the room list's lock first.
            for client, payload in orders:
                try:
                    self._act(client, "swarmwatch.input", payload)
                except RuntimeError:
                    return

    def _host_on_player(self, player, game: str) -> None:
        from src.core.party.events import PartyEventBus
        from src.core.party.hosting import GameHosting
        from src.core.party.hub import GAME_SPECS

        self.hub.service.note_address(player.client_id, "127.0.0.1")
        hosting = GameHosting(
            identity=lambda: player, specs=GAME_SPECS, local_bus=PartyEventBus(), host="127.0.0.1", port=0,
            server_action=lambda name, payload: self.hub.service.perform(player, name, payload),
        )
        hosting.set_active(True)
        self._player_hosting = hosting
        room = hosting.handle(f"{game}.create", {})["room"]
        race_id = hosting.handle(f"{game}.state", {"room": room})["round"]["id"]
        hosting.handle(f"{game}.add_bot", {"room": room, "round": race_id})
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline and not self.hub.game_hosts.rooms(game):
            time.sleep(0.05)

    # -- api -----------------------------------------------------------------
    def _create_server(self, port: int):
        covers = self.root / "covers"
        s = _stub
        return create_server(
            "127.0.0.1", port,
            started_ok=lambda: True, repo_supplier=lambda: self.repo,
            scan_run=s(), rescan_start=s(), rescan_status=s({"running": False}),
            sync_status=lambda: {"provider": "iroh", "running": True, "state": "running", "pid": 4242, "last_error": ""},
            sync_metrics=self._speed, sync_start=s(), sync_stop=s(),
            platform_info=s({"platform": "linux"}), available_storage_locations=s([]),
            winetricks_packages_read=s({"packages": []}), install_prerequisites_bundle=s(),
            install_wine_common_dependencies=s(), game_install_proton_common_dependencies=s(),
            game_manage_prefix_wine_dependencies=s(), game_save_metadata=s(), game_local_settings_update=s(),
            set_resilio_network_mode=s(), set_local_network_private=s(), storage_validate=s({"ok": True}),
            open_folder=s(), install_script_info=s({}), game_action=s(),
            game_launch_settings_read=s({}), game_launch_settings_update=s(),
            game_sync_status=self._game_sync_status, game_sync_start=s(), game_download_start=s(), game_sync_stop=s(),
            game_video_path=lambda _game_id: "", game_image_path=lambda game_id: str(covers / f"{game_id}.svg"),
            settings_read=lambda: self.settings, launcher_site_read=s({}),
            disabled_game_ids_read=lambda: [], is_game_disabled=lambda _game_id: False,
            settings_update=lambda payload: {"ok": True, "message": "saved", "settings": self.settings},
            extra_sync_items_read=s({"items": []}), extra_sync_item_upsert=s(), extra_sync_item_toggle=s(),
            extra_sync_item_refresh_images=s(), extra_sync_item_delete=s(), extra_sync_item_delete_data=s(),
            extra_sync_item_wipe=s(), app_log_level_update=s(), logs_read=lambda _limit: [],
            debug_logs_read=lambda _limit: [], app_shutdown=s(), app_shutdown_prepare=s(),
            app_shutdown_apply=s(), app_shutdown_status=s(), app_shutdown_finalize=s(),
            app_update_check=s({"available": False}), app_update_rollback=s(),
            app_feature_flags_read=lambda: {"lan_party": True},
            sync_metrics_for_game=lambda _game_id: self._speed(),
            share_channels_read=self._share_channels,
            sync_providers_read=self._providers, sync_provider_action=s(),
            lan_game_inventory_read=lambda *args, **kwargs: {"root_path": "/srv/games", "folders": [], "message": ""},
            lan_server_settings_read=self._lan_server_settings, lan_server_settings_update=s({"ok": True, "message": "saved"}),
            party_hub=self.hub,
            netboot_call=self._netboot_call,
            firewall_status=s({"ok": True, "state": "ok"}),
            ui_preferences_update=lambda payload: {"ok": True, "message": "saved", "settings": self.settings},
        )

    def beamer(self):
        """The big screen view of this demo party, started on first use."""
        if self._beamer is None:
            self._beamer = BeamerServer(
                self.hub.service, displays=self.hub.displays, frontend_dir=REPO_ROOT / "src" / "frontend",
                player=lambda: self.hub.jukebox.player, ended=self.hub.jukebox.display_ended, host="127.0.0.1", port=0,
            )
            self._beamer.start()
        return self._beamer

    def start(self) -> "DemoBackend":
        self._thread.start()
        return self

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        if self._beamer is not None:
            self._beamer.close()
        self.hub.close()
        self._temp.cleanup()


def main() -> int:
    parser = argparse.ArgumentParser(description="Serve the documentation demo backend")
    parser.add_argument("--locale", default="en", choices=sorted(TEXT))
    parser.add_argument("--port", type=int, default=18990)
    args = parser.parse_args()
    backend = DemoBackend(args.locale, args.port).start()
    print(f"demo backend on http://127.0.0.1:{backend.port}/ (Ctrl+C to stop)")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        backend.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
