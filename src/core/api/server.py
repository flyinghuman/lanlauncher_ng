"""HTTP API surface for launcher core."""

from __future__ import annotations

import json
import logging
import threading
import mimetypes
import socket
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from email.utils import formatdate
from urllib.parse import parse_qs, quote, urlparse

from src.core.api.http_server import ExclusiveThreadingHTTPServer
from src.core.catalog.repository import CatalogRepository, ListQuery
from src.core.party.events import GAME_RESYNC_EVENT, RESYNC_EVENT
from src.core.party.schedule import export_ics
from src.core.party.service import stream_events
from src.core.api.websocket import WebSocket, accept_key, valid_client_key
from src.core.party.game_socket import serve_game_socket
from src.core.version import APP_NAME, APP_VERSION, BUILD_DATE, GIT_COMMIT


# Covers sent as data URLs are the largest bodies of the local API.
MAX_JSON_BODY_BYTES = 32 * 1024 * 1024
UNLOAD_SHUTDOWN_GRACE_SECONDS = 5.0


def _to_int(raw: str | None, default: int, minimum: int = 1, maximum: int = 200) -> int:
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _is_loopback_address(raw: str | None) -> bool:
    if not raw:
        return False
    host = raw.strip().lower()
    return host in {"127.0.0.1", "::1", "localhost"}


def _is_loopback_host_header(raw: str) -> bool:
    """Accept only loopback names; a rebound DNS name would still send its own."""
    try:
        hostname = urlparse(f"//{raw}").hostname
    except ValueError:
        return False
    return _is_loopback_address(hostname)


def _is_client_disconnect_error(exc: OSError) -> bool:
    """Return True for expected socket write failures after client-side aborts."""
    if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
        return True
    win_error = getattr(exc, "winerror", None)
    return win_error in {10053, 10054}


class _BodyReader:
    """Read at most the declared request body and remember what is left."""

    def __init__(self, source, size: int) -> None:
        self._source = source
        self.remaining = size

    def read(self, size: int) -> bytes:
        chunk = self._source.read(min(size, self.remaining))
        self.remaining -= len(chunk)
        return chunk

    def drain(self) -> None:
        while self.remaining and self.read(256 * 1024):
            pass


def make_handler(
    started_ok: Callable[[], bool],
    repo_supplier: Callable[[], CatalogRepository | None],
    scan_run: Callable[[bool], dict],
    rescan_start: Callable[[bool], dict],
    rescan_status: Callable[[], dict],
    sync_status: Callable[[], dict],
    sync_metrics: Callable[[], dict],
    sync_start: Callable[[], dict],
    sync_stop: Callable[[], dict],
    platform_info: Callable[[], dict],
    available_storage_locations: Callable[[], list[dict]],
    winetricks_packages_read: Callable[[], dict],
    install_prerequisites_bundle: Callable[[], dict],
    install_wine_common_dependencies: Callable[[], dict],
    game_install_proton_common_dependencies: Callable[[str], dict],
    game_manage_prefix_wine_dependencies: Callable[[str, dict], dict],
    game_save_metadata: Callable[[str, dict], dict],
    game_local_settings_update: Callable[[dict], dict],
    set_resilio_network_mode: Callable[[dict], dict],
    set_local_network_private: Callable[[dict], dict],
    storage_validate: Callable[[str], dict],
    open_folder: Callable[[str], dict],
    install_script_info: Callable[[str], dict],
    game_action: Callable[[str, str, str], dict],
    game_launch_settings_read: Callable[[str], dict],
    game_launch_settings_update: Callable[[str, dict], dict],
    game_sync_status: Callable[[str], dict],
    game_sync_start: Callable[[str], dict],
    game_download_start: Callable[[str], dict],
    game_sync_stop: Callable[[str], dict],
    game_video_path: Callable[[str], str],
    game_image_path: Callable[[str], str],
    settings_read: Callable[[], dict],
    launcher_site_read: Callable[[], dict],
    disabled_game_ids_read: Callable[[], list[str]],
    is_game_disabled: Callable[[str], bool],
    settings_update: Callable[[dict], dict],
    extra_sync_items_read: Callable[[], dict],
    extra_sync_item_upsert: Callable[[dict], dict],
    extra_sync_item_toggle: Callable[[dict], dict],
    extra_sync_item_refresh_images: Callable[[dict], dict],
    extra_sync_item_delete: Callable[[dict], dict],
    extra_sync_item_delete_data: Callable[[dict], dict],
    extra_sync_item_wipe: Callable[[dict], dict],
    app_log_level_update: Callable[[dict], dict],
    logs_read: Callable[[int], dict],
    debug_logs_read: Callable[[int], dict],
    app_shutdown: Callable[[], dict],
    app_shutdown_prepare: Callable[[], dict],
    app_shutdown_apply: Callable[[str, str, bool], dict],
    app_shutdown_status: Callable[[str], dict],
    app_shutdown_finalize: Callable[[str], dict],
    app_update_check: Callable[[], dict],
    app_update_rollback: Callable[[], dict],
    app_feature_flags_read: Callable[[], dict],
    sync_metrics_for_game: Callable[[str], dict] | None = None,
    sync_providers_read: Callable[[], list[dict]] | None = None,
    sync_provider_action: Callable[[str, str], dict] | None = None,
    lan_game_inventory_read: Callable[..., dict] | None = None,
    lan_game_share_update: Callable[[dict], dict] | None = None,
    game_visibility_update: Callable[[str, bool], dict] | None = None,
    lan_server_game_inventory_read: Callable[[], dict] | None = None,
    lan_server_settings_update: Callable[[dict], dict] | None = None,
    lan_server_settings_read: Callable[[], dict] | None = None,
    lan_disabled_game_ids_read: Callable[[], list[str]] | None = None,
    share_channels_read: Callable[[], dict] | None = None,
    extra_sync_items_import_bootstrap: Callable[[dict], dict] | None = None,
    party_hub: Any | None = None,
    firewall_status: Callable[[], dict] | None = None,
    firewall_repair: Callable[[], dict] | None = None,
    ui_preferences_update: Callable[[dict], dict] | None = None,
    library_folder_create: Callable[[dict], dict] | None = None,
    distribution_pause_set: Callable[[str, bool], dict] | None = None,
    netboot_call: Callable[[str, str, dict], dict] | None = None,
    sync_remove_all: Callable[[], dict] | None = None,
) -> type[BaseHTTPRequestHandler]:
    """Create request handler bound to runtime callbacks."""
    # A page that is only reloading also reports that it is leaving. Wait for it to come back.
    unload_lock = threading.Lock()
    pending_unload: list[threading.Timer] = []

    def _replace_unload_timer(timer: threading.Timer | None) -> None:
        with unload_lock:
            while pending_unload:
                pending_unload.pop().cancel()
            if timer is not None:
                timer.daemon = True
                pending_unload.append(timer)
                timer.start()

    class ApiHandler(BaseHTTPRequestHandler):
        # The event streams write many small events: without this each one waits for
        # the browser's (delayed) ACK of the one before and they arrive in bursts.
        disable_nagle_algorithm = True

        def _reject_non_local_client(self) -> bool:
            # Defense-in-depth: only local clients may access launcher control APIs.
            client_host = self.client_address[0] if self.client_address else ""
            if _is_loopback_address(client_host):
                return self._reject_foreign_page()
            self._send_json(
                {"error": "forbidden", "message": "local_requests_only"},
                status=HTTPStatus.FORBIDDEN,
            )
            return True

        def _reject_foreign_page(self) -> bool:
            """Refuse requests another web page makes through the local browser.

            Loopback alone does not help there: the browser is local. Several GET
            routes change state (shutdown, sync, open folder), and those carry no
            Origin, so Sec-Fetch-Site is checked as well. Scripts and tests send
            neither header and stay allowed.
            """
            host = (self.headers.get("Host") or "").strip().lower()
            origin = (self.headers.get("Origin") or "").strip().lower()
            fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
            # Following a link to the UI itself is harmless; static files change nothing.
            static = self.command == "GET" and self._static_file_for_route(urlparse(self.path).path) is not None
            allowed = (
                (not host or _is_loopback_host_header(host))
                and (not origin or origin == f"http://{host}")
                and (static or fetch_site in {"", "same-origin", "none"})
            )
            if allowed:
                return False
            logging.getLogger(__name__).warning(
                "api_cross_origin_rejected method=%s path=%r origin=%r site=%r",
                self.command, urlparse(self.path).path[:120], origin[:120], fetch_site[:20],
            )
            self.close_connection = True
            self._send_json(
                {"error": "forbidden", "message": "cross_origin_request"},
                status=HTTPStatus.FORBIDDEN,
            )
            return True

        def _frontend_roots(self) -> list[Path]:
            cwd = Path.cwd()
            return [
                cwd / "app" / "src" / "frontend",
                cwd / "src" / "frontend",
            ]

        def _static_file_for_route(self, route: str) -> Path | None:
            normalized = route or "/"

            if normalized == "/":
                relative = Path("app/index.html")
            else:
                relative = Path(normalized.lstrip("/"))

            for root in self._frontend_roots():
                candidate = (root / relative).resolve(strict=False)
                try:
                    candidate.relative_to(root.resolve(strict=False))
                except ValueError:
                    continue
                if candidate.exists() and candidate.is_file():
                    return candidate
            return None

        def _send_file(self, file_path: Path, *, cacheable: bool = False) -> None:
            validators: dict[str, str] = {}
            if cacheable:
                # Tile images: the page asks for all of them again whenever it redraws, and while
                # a download keeps the library drive busy every read of them waited (LLNG-542).
                # A match of the validators is answered from the file's metadata alone.
                try:
                    info = file_path.stat()
                except OSError:
                    info = None
                if info is not None:
                    validators = {
                        "ETag": f'"{info.st_mtime_ns:x}-{info.st_size:x}"',
                        "Last-Modified": formatdate(info.st_mtime, usegmt=True),
                        "Cache-Control": f"private, max-age={MEDIA_MAX_AGE_SECONDS}",
                    }
                    if self.headers.get("If-None-Match") == validators["ETag"]:
                        self.send_response(HTTPStatus.NOT_MODIFIED)
                        for name, value in validators.items():
                            self.send_header(name, value)
                        self.end_headers()
                        return
            content = file_path.read_bytes()
            content_type = (
                mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
            )
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            for name, value in validators.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            try:
                self.wfile.write(content)
            except OSError as exc:
                if not _is_client_disconnect_error(exc):
                    raise

        def _send_json(self, payload: dict, status: int = HTTPStatus.OK) -> None:
            encoded = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", "no-store")  # state answers must never come from a cache
            self.end_headers()
            try:
                self.wfile.write(encoded)
            except OSError as exc:
                if not _is_client_disconnect_error(exc):
                    raise

        def _stream_party_events(self, *, games: bool = False) -> None:
            if party_hub is None:
                source = None
            elif games:
                game_source = party_hub.game_stream_source()
                source = (*game_source, lambda: None, lambda: None) if game_source else None
            else:
                source = party_hub.stream_source()
            if source is None:
                self._send_json(
                    {"ok": False, "message": "party_disabled"},
                    status=HTTPStatus.SERVICE_UNAVAILABLE,
                )
                return
            bus, client_id, on_open, on_close = source
            role = party_hub.role
            self.close_connection = True
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            # The browser must speak HTTP, so this hop cannot be masked like the LAN one
            # (LLNG-401): tell scanners and proxies not to cache, rewrite or buffer, and
            # start with a comment big enough to push the stream through small buffers.
            self.send_header("Cache-Control", "no-store, no-transform")
            self.send_header("Pragma", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            def write(data: bytes) -> None:
                self.wfile.write(data)
                self.wfile.flush()

            write(b":" + b" " * 2048 + b"\n\n")

            on_open()
            try:
                stream_events(
                    write,
                    bus,
                    client_id=client_id,
                    last_event_id=self.headers.get("Last-Event-ID"),
                    stop=party_hub.stop_event,
                    # A LAN role change switches buses; end the stream so the UI reconnects.
                    authorized=lambda: party_hub.role == role,
                    resync_event=GAME_RESYNC_EVENT if games else RESYNC_EVENT,
                )
            except OSError as exc:
                if not _is_client_disconnect_error(exc):
                    raise
            finally:
                on_close()

        def _party_socket(self, params: dict) -> None:
            """The window's minigame channel (LLNG-415): actions and game events on one WebSocket."""
            source = party_hub.game_stream_source() if party_hub is not None else None
            key = self.headers.get("Sec-WebSocket-Key")
            if source is None:
                self._send_json({"ok": False, "message": "party_disabled"}, status=HTTPStatus.SERVICE_UNAVAILABLE)
                return
            if (
                (self.headers.get("Upgrade") or "").strip().lower() != "websocket"
                or (self.headers.get("Sec-WebSocket-Version") or "").strip() != "13"
                or not valid_client_key(key)
            ):
                self._send_json({"ok": False, "message": "party_socket_invalid"}, status=HTTPStatus.BAD_REQUEST)
                return
            bus, client_id = source
            role = party_hub.role
            self.close_connection = True
            self.send_response(HTTPStatus.SWITCHING_PROTOCOLS)
            self.send_header("Upgrade", "websocket")
            self.send_header("Connection", "Upgrade")
            self.send_header("Sec-WebSocket-Accept", accept_key(key or ""))
            self.end_headers()
            connection = self.connection

            def shutdown() -> None:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            serve_game_socket(
                WebSocket(self.rfile, self.wfile),
                bus=bus,
                encode=lambda event: event.encoded if event.visible_to(client_id) else None,
                last_event_id=(params.get("last", [""])[0] or None),
                # The window acts as this launcher's own user; a token in its message means nothing here.
                perform=lambda message: party_hub.action({"type": message.get("type"), "payload": message.get("payload")}),
                stop=party_hub.stop_event,
                # A LAN role change switches buses; end the channel so the window reconnects.
                authorized=lambda: party_hub.role == role,
                shutdown=shutdown,
            )

        def _party_upload(self, kind: str, params: dict) -> None:
            if party_hub is None:
                self._send_json({"result": {"ok": False, "message": "party_disabled"}}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = -1
            # Same cap as the LAN listener; checked before reading the body.
            if length <= 0 or length > 8 * 1024 * 1024:
                self.close_connection = True
                self._send_json(
                    {"result": {"ok": False, "message": "party_food_flyer_too_large"}},
                    status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                )
                return
            data = self.rfile.read(length)
            result = party_hub.upload(kind, data, {key: values[0] for key, values in params.items()})
            self._send_json({"result": result}, status=HTTPStatus.OK if result.get("ok") else HTTPStatus.BAD_REQUEST)

        def _kids_allowed(self) -> frozenset[str] | None:
            """Kids mode (LLNG-475): the only games to show, or None without restriction."""
            kids = getattr(party_hub, "kids_mode", None)
            return kids.allowed() if kids is not None else None

        def _party_shared_upload(self, params: dict) -> None:
            # The custom header forces a CORS preflight, which this server never
            # answers, so other web pages cannot push files through the launcher.
            try:
                length = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                length = -1
            if party_hub is None or length < 0 or self.headers.get("X-LLNG-Upload") != "1":
                self.close_connection = True
                self._send_json(
                    {"result": {"ok": False, "message": "party_action_invalid"}},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            body = _BodyReader(self.rfile, length)
            result = party_hub.upload_shared(
                params.get("name", [""])[0], length, body, params.get("folder", [""])[0]
            )
            try:
                # Without this the browser sees a network error instead of the reason.
                body.drain()
                self._send_json({"result": result}, status=HTTPStatus.OK if result.get("ok") else HTTPStatus.BAD_REQUEST)
            except OSError as exc:
                if not _is_client_disconnect_error(exc):
                    raise

        def _party_schedule_ics(self) -> None:
            result = (
                party_hub.action({"type": "schedule.state", "payload": {}})
                if party_hub is not None
                else {"ok": False, "message": "party_disabled"}
            )
            if not result.get("ok"):
                self._send_json(result, status=HTTPStatus.SERVICE_UNAVAILABLE)
                return
            data = export_ics(result.get("entries", []), stamp_ms=int(result.get("now_ms", 0))).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/calendar; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Disposition", 'attachment; filename="lan-party-schedule.ics"')
            self.end_headers()
            try:
                self.wfile.write(data)
            except OSError as exc:
                if not _is_client_disconnect_error(exc):
                    raise

        def _party_shared_download(self, file_id: str) -> None:
            found = party_hub.open_shared(file_id) if party_hub is not None else None
            if found is None:
                self._send_json({"ok": False, "message": "party_not_found"}, status=HTTPStatus.NOT_FOUND)
                return
            reader, size, name = found
            fallback = "".join(char if 32 <= ord(char) < 127 and char not in '"\\' else "_" for char in name)
            try:
                # Always an attachment: a shared HTML file must never run in the UI's origin.
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(size))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header(
                    "Content-Disposition",
                    f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}",
                )
                self.end_headers()
                sent = 0
                while chunk := reader.read(256 * 1024):
                    self.wfile.write(chunk)
                    sent += len(chunk)
                # A short body must not look like a complete file to the browser.
                self.close_connection = self.close_connection or sent != size
            except OSError as exc:
                self.close_connection = True
                if not _is_client_disconnect_error(exc):
                    logging.getLogger(__name__).warning("party_files_download_failed error=%s", exc)
            finally:
                reader.close()

        def do_GET(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            parsed = urlparse(self.path)
            route = parsed.path
            params = parse_qs(parsed.query)

            static_file = self._static_file_for_route(route)
            if static_file is not None:
                self._send_file(static_file)
                return

            if route.startswith("/netboot/") and netboot_call is not None:
                self._send_json({"result": netboot_call("GET", route[len("/netboot/") :], {})})
                return

            if route == "/platform/firewall":
                self._send_json(
                    firewall_status()
                    if firewall_status is not None
                    else {"ok": True, "supported": False, "required": [], "missing": []}
                )
                return

            if route == "/party/status":
                self._send_json(
                    party_hub.status()
                    if party_hub is not None
                    else {"ok": False, "message": "party_disabled"}
                )
                return

            if route == "/party/events":
                self._stream_party_events()
                return

            if route == "/party/game-events":
                self._stream_party_events(games=True)
                return

            if route == "/party/ws":
                self._party_socket(params)
                return

            if route == "/party/schedule.ics":
                self._party_schedule_ics()
                return

            if route == "/kids-mode":
                allowed = self._kids_allowed()
                self._send_json({"kids_mode": {"active": allowed is not None, "games": sorted(allowed or [])}})
                return
            if route.startswith("/party/shared/"):
                # Shared files can be programs; a child's device does not fetch them.
                if self._kids_allowed() is not None:
                    self._send_json(
                        {"error": "forbidden", "message": "kids_mode_restricted"}, status=HTTPStatus.FORBIDDEN
                    )
                    return
                self._party_shared_download(route[len("/party/shared/") :])
                return

            if route.startswith("/party/files/") and party_hub is not None:
                kind, _, item_id = route[len("/party/files/") :].partition("/")
                found = party_hub.download(kind, item_id)
                if found is None:
                    self._send_json({"ok": False, "message": "party_not_found"}, status=HTTPStatus.NOT_FOUND)
                    return
                data, content_type = found
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Cache-Control", "private, max-age=86400, immutable")
                self.end_headers()
                try:
                    self.wfile.write(data)
                except OSError as exc:
                    if not _is_client_disconnect_error(exc):
                        raise
                return

            if route == "/health":
                self._send_json(
                    {
                        "status": "ok" if started_ok() else "degraded",
                        "service": APP_NAME,
                    }
                )
                return

            if route == "/version":
                self._send_json(
                    {
                        "service": APP_NAME,
                        "version": APP_VERSION,
                        "build_date": BUILD_DATE,
                        "git_commit": GIT_COMMIT,
                    }
                )
                return

            if route == "/catalog/rescan":
                force = params.get("force", ["false"])[0].lower() == "true"
                self._send_json(rescan_start(force))
                return

            if route == "/catalog/scan":
                force = params.get("force", ["false"])[0].lower() == "true"
                self._send_json({"scan": scan_run(force)})
                return

            if route == "/catalog/sync-remove-all" and sync_remove_all is not None:
                self._send_json({"result": sync_remove_all()})
                return

            if route == "/catalog/rescan-status":
                self._send_json({"resync": rescan_status()})
                return

            if route == "/sync/status":
                self._send_json({"sync": sync_status()})
                return

            if route == "/sync/speed":
                game_id = params.get("game_id", [""])[0]
                if game_id and sync_metrics_for_game is not None:
                    self._send_json({"speed": sync_metrics_for_game(game_id)})
                else:
                    self._send_json({"speed": sync_metrics()})
                return

            if route == "/sync/providers":
                providers = sync_providers_read() if sync_providers_read is not None else []
                self._send_json({"providers": providers})
                return

            if route == "/sync/providers/iroh/channels":
                if share_channels_read is None:
                    self._send_json({"available": False, "channels": []})
                    return
                self._send_json(share_channels_read())
                return

            if route.startswith("/sync/providers/"):
                route_tail = route.replace("/sync/providers/", "", 1)
                provider_type, separator, action = route_tail.partition("/")
                if separator and action in {"start", "stop", "restart"}:
                    if sync_provider_action is None:
                        self._send_json(
                            {
                                "error": "service_unavailable",
                                "message": "sync_provider_unavailable",
                            },
                            status=HTTPStatus.SERVICE_UNAVAILABLE,
                        )
                        return
                    self._send_json(
                        {
                            "sync": sync_provider_action(provider_type, action),
                        }
                    )
                    return
            if route == "/lan/games" and lan_game_inventory_read is not None:
                preview_server = params.get("role", [""])[0].strip().lower() == "server"
                inventory_read = (
                    lan_server_game_inventory_read
                    if preview_server and lan_server_game_inventory_read
                    else lan_game_inventory_read
                )
                self._send_json({"lan": inventory_read()})
                return

            if route == "/sync/start":
                self._send_json({"sync": sync_start()})
                return

            if route == "/sync/stop":
                self._send_json({"sync": sync_stop()})
                return

            if route == "/platform/info":
                self._send_json({"platform": platform_info()})
                return

            if route == "/platform/storage-locations":
                self._send_json({"storage_locations": available_storage_locations()})
                return
            if route == "/platform/winetricks-packages":
                self._send_json({"winetricks": winetricks_packages_read()})
                return

            if route == "/platform/install-prerequisites":
                self._send_json({"result": install_prerequisites_bundle()})
                return
            if route == "/platform/install-wine-common-deps":
                self._send_json({"result": install_wine_common_dependencies()})
                return

            if route == "/platform/validate-storage":
                target_path = params.get("path", [""])[0]
                self._send_json({"storage": storage_validate(target_path)})
                return

            if route == "/platform/open-folder":
                target_path = params.get("path", [""])[0]
                self._send_json({"action": open_folder(target_path)})
                return
            if route == "/settings":
                self._send_json({"settings": settings_read()})
                return
            if route == "/settings/lan-server":
                result = (
                    lan_server_settings_read()
                    if lan_server_settings_read is not None
                    else {"ok": False, "message": "lan_server_settings_unavailable"}
                )
                self._send_json({"result": result})
                return
            if route == "/launcher-site":
                self._send_json({"launcher_site": launcher_site_read()})
                return
            if route == "/settings/extra-sync-items":
                self._send_json(extra_sync_items_read())
                return
            if route == "/logs":
                limit = _to_int(params.get("limit", [None])[0], 200, 1, 2000)
                self._send_json({"logs": logs_read(limit)})
                return
            if route == "/debug/log":
                limit = _to_int(params.get("limit", [None])[0], 200, 1, 2000)
                self._send_json({"logs": debug_logs_read(limit)})
                return
            if route == "/app/shutdown":
                if params.get("reason", [""])[0] == "unload":
                    _replace_unload_timer(threading.Timer(UNLOAD_SHUTDOWN_GRACE_SECONDS, app_shutdown))
                    self._send_json({"shutdown": {"accepted": True, "delayed": True}})
                    return
                _replace_unload_timer(None)
                # "Quit" in the tray of the Windows window (LLNG-602).
                tray = params.get("reason", [""])[0] == "tray_quit"
                self._send_json({"shutdown": app_shutdown(True) if tray else app_shutdown()})
                return
            if route == "/app/ui-opened":
                _replace_unload_timer(None)
                self._send_json({"ok": True})
                return
            if route == "/app/shutdown/prepare":
                self._send_json({"shutdown": app_shutdown_prepare()})
                return
            if route == "/app/shutdown/apply":
                session_id = params.get("session_id", [""])[0]
                action = params.get("action", ["start"])[0]
                restart = params.get("restart", ["0"])[0] in {"1", "true"}
                self._send_json(
                    {"shutdown": app_shutdown_apply(session_id, action, restart)}
                )
                return
            if route == "/app/shutdown/status":
                session_id = params.get("session_id", [""])[0]
                self._send_json({"shutdown": app_shutdown_status(session_id)})
                return
            if route == "/app/shutdown/finalize":
                session_id = params.get("session_id", [""])[0]
                self._send_json({"shutdown": app_shutdown_finalize(session_id)})
                return
            if route == "/app/update/rollback":
                self._send_json({"result": app_update_rollback()})
                return
            if route == "/app/update/check":
                self._send_json({"update": app_update_check()})
                return
            if route == "/app/flags":
                self._send_json({"flags": app_feature_flags_read()})
                return

            if route.startswith("/media/video/"):
                game_id = route.replace("/media/video/", "", 1)
                path = Path(game_video_path(game_id))
                if path.exists() and path.is_file():
                    self._send_file(path)
                    return
                self._send_json(
                    {"error": "not_found", "message": "Video not found"},
                    status=HTTPStatus.NOT_FOUND,
                )
                return
            if route.startswith("/media/image/"):
                game_id = route.replace("/media/image/", "", 1)
                path = Path(game_image_path(game_id))
                if path.exists() and path.is_file():
                    self._send_file(path, cacheable=True)
                    return
                self._send_json(
                    {"error": "not_found", "message": "Image not found"},
                    status=HTTPStatus.NOT_FOUND,
                )
                return

            repo = repo_supplier()
            if repo is None:
                self._send_json(
                    {
                        "error": "service_unavailable",
                        "message": "Catalog repository unavailable",
                    },
                    status=HTTPStatus.SERVICE_UNAVAILABLE,
                )
                return

            if route == "/catalog/games":
                locale = params.get("locale", ["en"])[0].lower()
                q = params.get("q", [""])[0]
                genre_raw = params.get("genre_id", [None])[0]
                installed = params.get("installed", [None])[0]
                sort = params.get("sort", ["title"])[0]
                order = params.get("order", ["asc"])[0]
                page = _to_int(params.get("page", [None])[0], 1, 1, 100000)
                page_size_raw = params.get("page_size", [None])[0]
                page_size = (
                    0 if page_size_raw == "0" else _to_int(page_size_raw, 25, 1, 1000)
                )
                visibility = str(params.get("visibility", ["visible"])[0] or "visible").strip().lower()
                genre_id = (
                    None
                    if genre_raw in (None, "")
                    else _to_int(genre_raw, 0, 0, 100000)
                )

                payload = repo.list_games(
                    ListQuery(
                        locale=locale if locale in {"en", "de", "fr"} else "en",
                        q=q,
                        genre_id=genre_id,
                        installed=installed,
                        sort=sort,
                        order=order,
                        page=page,
                        page_size=page_size,
                        excluded_ids=tuple(disabled_game_ids_read()),
                        disabled_ids=tuple(
                            lan_disabled_game_ids_read()
                            if lan_disabled_game_ids_read is not None
                            else ()
                        ),
                        visibility=visibility if visibility == "hidden" else "visible",
                        kind="tool" if params.get("kind", ["game"])[0].lower() == "tool" else "game",
                        allowed_ids=None if (allowed := self._kids_allowed()) is None else tuple(allowed),
                    )
                )
                self._send_json(payload)
                return

            if route == "/catalog/genres":
                locale = params.get("locale", ["en"])[0].lower()
                payload = {
                    "items": repo.list_genres(
                        locale=locale if locale in {"en", "de"} else "en"
                    )
                }
                self._send_json(payload)
                return

            if route == "/catalog/games/sync-status":
                # One answer for many games: the list's progress poll used to send one
                # request per game.
                results: dict[str, dict] = {}
                for raw_id in params.get("ids", [""])[0].split(",")[:500]:
                    game_id = raw_id.strip()
                    if not game_id or game_id in results or is_game_disabled(game_id):
                        continue
                    try:
                        results[game_id] = game_sync_status(game_id)
                    except Exception:  # noqa: BLE001 one broken game must not fail the rest
                        continue
                    # The tile reloads its picture when this changes: a cover that arrives with
                    # the catalog sync or is replaced shows up without a restart (LLNG-543).
                    results[game_id]["image_version"] = _media_version(game_image_path, game_id)
                self._send_json({"results": results})
                return

            if route.startswith("/catalog/games/"):
                game_id = route.replace("/catalog/games/", "", 1)
                if game_id.endswith("/install-script"):
                    base_id = game_id.replace("/install-script", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"install_script": install_script_info(base_id)})
                    return
                if game_id.endswith("/status-local"):
                    base_id = game_id.replace("/status-local", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_action(base_id, "status", "")})
                    return
                if game_id.endswith("/install"):
                    base_id = game_id.replace("/install", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_action(base_id, "install", "")})
                    return
                if game_id.endswith("/update"):
                    base_id = game_id.replace("/update", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_action(base_id, "update", "")})
                    return
                if game_id.endswith("/uninstall"):
                    base_id = game_id.replace("/uninstall", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_action(base_id, "uninstall", "")})
                    return
                if game_id.endswith("/delete"):
                    base_id = game_id.replace("/delete", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_action(base_id, "delete", "")})
                    return
                if game_id.endswith("/start-server"):
                    base_id = game_id.replace("/start-server", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    locale = str(params.get("locale", [""])[0] or "").strip().lower()
                    self._send_json(
                        {"result": game_action(base_id, "start-server", locale)}
                    )
                    return
                if game_id.endswith("/launch-settings"):
                    base_id = game_id.replace("/launch-settings", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_launch_settings_read(base_id)})
                    return
                if game_id.endswith("/sync-status"):
                    base_id = game_id.replace("/sync-status", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    result = game_sync_status(base_id)
                    result["image_version"] = _media_version(game_image_path, base_id)
                    self._send_json({"result": result})
                    return
                if game_id.endswith("/sync-start"):
                    base_id = game_id.replace("/sync-start", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_sync_start(base_id)})
                    return
                if game_id.endswith("/download-start"):
                    base_id = game_id.removesuffix("/download-start")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_download_start(base_id)})
                    return
                if game_id.endswith("/sync-stop"):
                    base_id = game_id.replace("/sync-stop", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": game_sync_stop(base_id)})
                    return
                if distribution_pause_set and game_id.endswith(("/distribution-pause", "/distribution-resume")):
                    base_id, _, verb = game_id.rpartition("/")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json({"result": distribution_pause_set(base_id, verb == "distribution-pause")})
                    return
                if game_id.endswith("/sync-remove"):
                    base_id = game_id.replace("/sync-remove", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json(
                        {"result": game_action(base_id, "remove-sync-data", "")}
                    )
                    return
                if game_id.endswith("/install-proton-common-deps"):
                    base_id = game_id.replace("/install-proton-common-deps", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    self._send_json(
                        {"result": game_install_proton_common_dependencies(base_id)}
                    )
                    return
                if game_id.endswith("/start"):
                    base_id = game_id.replace("/start", "")
                    if is_game_disabled(base_id):
                        self._send_json(
                            {"error": "not_found", "message": "Game not found"},
                            status=HTTPStatus.NOT_FOUND,
                        )
                        return
                    locale = str(params.get("locale", [""])[0] or "").strip().lower()
                    self._send_json({"result": game_action(base_id, "start", locale)})
                    return
                if is_game_disabled(game_id):
                    self._send_json(
                        {"error": "not_found", "message": "Game not found"},
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                locale = params.get("locale", ["en"])[0].lower()
                payload = repo.get_game(
                    game_id, locale=locale if locale in {"en", "de", "fr"} else "en"
                )
                if payload is None:
                    self._send_json(
                        {"error": "not_found", "message": "Game not found"},
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                self._send_json(payload)
                return

            self._send_json(
                {"error": "not_found", "message": "Route not found"},
                status=HTTPStatus.NOT_FOUND,
            )

        def _netboot_post(self, action: str) -> None:
            if self._kids_allowed() is not None:
                self._send_json({"result": {"ok": False, "message": "kids_mode_restricted"}}, status=HTTPStatus.BAD_REQUEST)
                return
            try:
                length = max(0, int(self.headers.get("Content-Length", "0")))
                payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
            except (ValueError, json.JSONDecodeError):
                self._send_json({"error": "invalid_json", "message": "Malformed JSON body"}, status=HTTPStatus.BAD_REQUEST)
                return
            self._send_json({"result": netboot_call("POST", action, payload if isinstance(payload, dict) else {})})

        def do_POST(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            parsed = urlparse(self.path)
            route = parsed.path
            if route == "/party/shared":
                self._party_shared_upload(parse_qs(parsed.query))
                return
            if route.startswith("/party/upload/"):
                self._party_upload(route[len("/party/upload/") :], parse_qs(parsed.query))
                return
            if route.startswith("/netboot/") and netboot_call is not None:
                self._netboot_post(route[len("/netboot/") :])
                return
            valid_routes = {
                "/settings",
                "/settings/lan-server",
                "/settings/ui",
                "/settings/extra-sync-items",
                "/settings/extra-sync-items/import-bootstrap",
                "/settings/extra-sync-items/toggle-sync",
                "/settings/extra-sync-items/refresh-images",
                "/settings/extra-sync-items/delete-item",
                "/settings/extra-sync-items/delete-data",
                "/settings/extra-sync-items/wipe",
                "/catalog/games/local-settings",
                "/app/log-level",
                "/platform/resilio-network-mode",
                "/platform/iroh-network-mode",
                "/platform/set-local-network-private",
                "/lan/games",
                "/party/action",
                "/platform/firewall",
                "/platform/library-folder",
            }
            is_game_launch_settings_route = route.startswith(
                "/catalog/games/"
            ) and route.endswith("/launch-settings")
            is_game_prefix_deps_route = route.startswith(
                "/catalog/games/"
            ) and route.endswith("/prefix-wine-dependencies")
            is_game_metadata_save_route = route.startswith(
                "/catalog/games/"
            ) and route.endswith("/metadata")
            is_game_visibility_route = route.startswith(
                "/catalog/games/"
            ) and route.endswith("/visibility")
            is_local_game_settings_route = route == "/catalog/games/local-settings"
            if (
                route not in valid_routes
                and not is_game_launch_settings_route
                and not is_game_prefix_deps_route
                and not is_game_metadata_save_route
                and not is_game_visibility_route
                and not is_local_game_settings_route
            ):
                self._send_json(
                    {"error": "not_found", "message": "Route not found"},
                    status=HTTPStatus.NOT_FOUND,
                )
                return

            length_raw = self.headers.get("Content-Length", "0")
            try:
                length = max(0, int(length_raw))
            except ValueError:
                self._send_json(
                    {"error": "invalid_request", "message": "Invalid content length"},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return

            if length > MAX_JSON_BODY_BYTES:
                self.close_connection = True
                self._send_json(
                    {"error": "invalid_request", "message": "Request too large"},
                    status=HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                )
                return

            body = self.rfile.read(length).decode("utf-8") if length else "{}"
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                self._send_json(
                    {"error": "invalid_json", "message": "Malformed JSON body"},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return

            body = payload if isinstance(payload, dict) else {}
            # Own entries, launch scripts and providers could bring any program past the list.
            if (
                is_local_game_settings_route
                or is_game_metadata_save_route
                or route.startswith("/settings/extra-sync-items")
            ) and self._kids_allowed() is not None:
                self._send_json(
                    {"result": {"ok": False, "message": "kids_mode_restricted"}}, status=HTTPStatus.BAD_REQUEST
                )
                return
            if is_game_launch_settings_route:
                game_id = route.replace("/catalog/games/", "", 1).replace(
                    "/launch-settings", "", 1
                )
                if is_game_disabled(game_id):
                    self._send_json(
                        {"error": "not_found", "message": "Game not found"},
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                result = game_launch_settings_update(game_id, body)
            elif is_local_game_settings_route:
                result = game_local_settings_update(body)
            elif is_game_prefix_deps_route:
                game_id = route.replace("/catalog/games/", "", 1).replace(
                    "/prefix-wine-dependencies", "", 1
                )
                if is_game_disabled(game_id):
                    self._send_json(
                        {"error": "not_found", "message": "Game not found"},
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                result = game_manage_prefix_wine_dependencies(game_id, body)
            elif is_game_metadata_save_route:
                game_id = route.replace("/catalog/games/", "", 1).replace(
                    "/metadata", "", 1
                )
                if is_game_disabled(game_id):
                    self._send_json(
                        {"error": "not_found", "message": "Game not found"},
                        status=HTTPStatus.NOT_FOUND,
                    )
                    return
                result = game_save_metadata(game_id, body)
            elif is_game_visibility_route:
                game_id = route.replace("/catalog/games/", "", 1).replace(
                    "/visibility", "", 1
                )
                if game_visibility_update is None:
                    result = {"ok": False, "message": "visibility_unavailable"}
                else:
                    result = game_visibility_update(
                        game_id, bool(body.get("hidden", False))
                    )
            elif route == "/settings":
                result = settings_update(body)
            elif route == "/settings/lan-server":
                result = (
                    lan_server_settings_update(body)
                    if lan_server_settings_update is not None
                    else {"ok": False, "message": "lan_server_settings_unavailable"}
                )
            elif route == "/app/log-level":
                result = app_log_level_update(body)
            elif route == "/settings/ui":
                result = (
                    ui_preferences_update(body)
                    if ui_preferences_update is not None
                    else {"ok": False, "message": "settings_unavailable"}
                )
            elif route == "/settings/extra-sync-items":
                result = extra_sync_item_upsert(body)
            elif route == "/settings/extra-sync-items/import-bootstrap":
                result = (
                    extra_sync_items_import_bootstrap(body)
                    if extra_sync_items_import_bootstrap is not None
                    else {"ok": False, "message": "provider_import_unavailable"}
                )
            elif route == "/settings/extra-sync-items/toggle-sync":
                result = extra_sync_item_toggle(body)
            elif route == "/settings/extra-sync-items/refresh-images":
                result = extra_sync_item_refresh_images(body)
            elif route == "/settings/extra-sync-items/delete-item":
                result = extra_sync_item_delete(body)
            elif route == "/settings/extra-sync-items/delete-data":
                result = extra_sync_item_delete_data(body)
            elif route == "/platform/resilio-network-mode":
                result = set_resilio_network_mode(body)
            elif route == "/platform/iroh-network-mode":
                # Same handler and firewall rules as Resilio, scoped to llng-share.
                result = set_resilio_network_mode({**body, "provider": "iroh"})
            elif route == "/platform/set-local-network-private":
                result = set_local_network_private(body)
            elif route == "/platform/library-folder":
                result = (
                    library_folder_create(body)
                    if library_folder_create is not None
                    else {"ok": False, "message": "not_supported_on_platform"}
                )
            elif route == "/platform/firewall":
                if body.get("action") != "repair":
                    result = {"ok": False, "message": "firewall_action_invalid"}
                elif firewall_repair is None:
                    result = {"ok": False, "message": "firewall_unsupported"}
                else:
                    result = firewall_repair()
            elif route == "/party/action":
                result = (
                    party_hub.action(body)
                    if party_hub is not None
                    else {"ok": False, "message": "party_disabled"}
                )
            elif route == "/lan/games":
                if lan_game_share_update is None:
                    result = {
                        "ok": False,
                        "message": "lan_game_management_unavailable",
                    }
                else:
                    result = lan_game_share_update(body)
            else:
                result = extra_sync_item_wipe(body)
            status = (
                HTTPStatus.OK if result.get("ok", False) else HTTPStatus.BAD_REQUEST
            )
            self._send_json({"result": result}, status=status)

        def do_PUT(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            self._send_json(
                {"error": "method_not_allowed", "message": "Route not found"},
                status=HTTPStatus.METHOD_NOT_ALLOWED,
            )

        def do_DELETE(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            self._send_json(
                {"error": "method_not_allowed", "message": "Route not found"},
                status=HTTPStatus.METHOD_NOT_ALLOWED,
            )

        def do_PATCH(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            self._send_json(
                {"error": "method_not_allowed", "message": "Route not found"},
                status=HTTPStatus.METHOD_NOT_ALLOWED,
            )

        def do_HEAD(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            self._send_json(
                {"error": "method_not_allowed", "message": "Route not found"},
                status=HTTPStatus.METHOD_NOT_ALLOWED,
            )

        def do_OPTIONS(self) -> None:  # noqa: N802 - stdlib API signature
            if self._reject_non_local_client():
                return
            self.send_response(HTTPStatus.NO_CONTENT)
            self.send_header("Allow", "GET, POST, PUT, DELETE, PATCH, HEAD, OPTIONS")
            self.end_headers()

        def log_message(self, fmt: str, *args: object) -> None:
            # Suppress default per-request access logs; launcher logs focus on actionable events.
            return

    return ApiHandler


# How long the window may reuse a tile image without asking again.
MEDIA_MAX_AGE_SECONDS = 60


def _media_version(path_for: Callable[[str], str], game_id: str) -> int:
    """Modification time of a game's picture in nanoseconds, 0 while there is none."""
    try:
        path = Path(path_for(game_id))
        return path.stat().st_mtime_ns if path.is_file() else 0
    except (OSError, ValueError):
        return 0


class _ApiHttpServer(ExclusiveThreadingHTTPServer):
    # The UI opens one connection per request; a backlog of 5 refuses some of them
    # when a game sends several actions while the page polls.
    request_queue_size = 128


def create_server(
    host: str,
    port: int,
    started_ok: Callable[[], bool],
    repo_supplier: Callable[[], CatalogRepository | None],
    scan_run: Callable[[bool], dict],
    rescan_start: Callable[[bool], dict],
    rescan_status: Callable[[], dict],
    sync_status: Callable[[], dict],
    sync_metrics: Callable[[], dict],
    sync_start: Callable[[], dict],
    sync_stop: Callable[[], dict],
    platform_info: Callable[[], dict],
    available_storage_locations: Callable[[], list[dict]],
    winetricks_packages_read: Callable[[], dict],
    install_prerequisites_bundle: Callable[[], dict],
    install_wine_common_dependencies: Callable[[], dict],
    game_install_proton_common_dependencies: Callable[[str], dict],
    game_manage_prefix_wine_dependencies: Callable[[str, dict], dict],
    game_save_metadata: Callable[[str, dict], dict],
    game_local_settings_update: Callable[[dict], dict],
    set_resilio_network_mode: Callable[[dict], dict],
    set_local_network_private: Callable[[dict], dict],
    storage_validate: Callable[[str], dict],
    open_folder: Callable[[str], dict],
    install_script_info: Callable[[str], dict],
    game_action: Callable[[str, str, str], dict],
    game_launch_settings_read: Callable[[str], dict],
    game_launch_settings_update: Callable[[str, dict], dict],
    game_sync_status: Callable[[str], dict],
    game_sync_start: Callable[[str], dict],
    game_download_start: Callable[[str], dict],
    game_sync_stop: Callable[[str], dict],
    game_video_path: Callable[[str], str],
    game_image_path: Callable[[str], str],
    settings_read: Callable[[], dict],
    launcher_site_read: Callable[[], dict],
    disabled_game_ids_read: Callable[[], list[str]],
    is_game_disabled: Callable[[str], bool],
    settings_update: Callable[[dict], dict],
    extra_sync_items_read: Callable[[], dict],
    extra_sync_item_upsert: Callable[[dict], dict],
    extra_sync_item_toggle: Callable[[dict], dict],
    extra_sync_item_refresh_images: Callable[[dict], dict],
    extra_sync_item_delete: Callable[[dict], dict],
    extra_sync_item_delete_data: Callable[[dict], dict],
    extra_sync_item_wipe: Callable[[dict], dict],
    app_log_level_update: Callable[[dict], dict],
    logs_read: Callable[[int], dict],
    debug_logs_read: Callable[[int], dict],
    app_shutdown: Callable[[], dict],
    app_shutdown_prepare: Callable[[], dict],
    app_shutdown_apply: Callable[[str, str, bool], dict],
    app_shutdown_status: Callable[[str], dict],
    app_shutdown_finalize: Callable[[str], dict],
    app_update_check: Callable[[], dict],
    app_update_rollback: Callable[[], dict],
    app_feature_flags_read: Callable[[], dict],
    sync_metrics_for_game: Callable[[str], dict] | None = None,
    sync_providers_read: Callable[[], list[dict]] | None = None,
    sync_provider_action: Callable[[str, str], dict] | None = None,
    lan_game_inventory_read: Callable[..., dict] | None = None,
    lan_game_share_update: Callable[[dict], dict] | None = None,
    game_visibility_update: Callable[[str, bool], dict] | None = None,
    lan_server_game_inventory_read: Callable[[], dict] | None = None,
    lan_server_settings_update: Callable[[dict], dict] | None = None,
    lan_server_settings_read: Callable[[], dict] | None = None,
    lan_disabled_game_ids_read: Callable[[], list[str]] | None = None,
    share_channels_read: Callable[[], dict] | None = None,
    extra_sync_items_import_bootstrap: Callable[[dict], dict] | None = None,
    party_hub: Any | None = None,
    firewall_status: Callable[[], dict] | None = None,
    firewall_repair: Callable[[], dict] | None = None,
    ui_preferences_update: Callable[[dict], dict] | None = None,
    library_folder_create: Callable[[dict], dict] | None = None,
    distribution_pause_set: Callable[[str, bool], dict] | None = None,
    netboot_call: Callable[[str, str, dict], dict] | None = None,
    sync_remove_all: Callable[[], dict] | None = None,
) -> ThreadingHTTPServer:
    handler = make_handler(
        started_ok,
        repo_supplier,
        scan_run,
        rescan_start,
        rescan_status,
        sync_status,
        sync_metrics,
        sync_start,
        sync_stop,
        platform_info,
        available_storage_locations,
        winetricks_packages_read,
        install_prerequisites_bundle,
        install_wine_common_dependencies,
        game_install_proton_common_dependencies,
        game_manage_prefix_wine_dependencies,
        game_save_metadata,
        game_local_settings_update,
        set_resilio_network_mode,
        set_local_network_private,
        storage_validate,
        open_folder,
        install_script_info,
        game_action,
        game_launch_settings_read,
        game_launch_settings_update,
        game_sync_status,
        game_sync_start,
        game_download_start,
        game_sync_stop,
        game_video_path,
        game_image_path,
        settings_read,
        launcher_site_read,
        disabled_game_ids_read,
        is_game_disabled,
        settings_update,
        extra_sync_items_read,
        extra_sync_item_upsert,
        extra_sync_item_toggle,
        extra_sync_item_refresh_images,
        extra_sync_item_delete,
        extra_sync_item_delete_data,
        extra_sync_item_wipe,
        app_log_level_update,
        logs_read,
        debug_logs_read,
        app_shutdown,
        app_shutdown_prepare,
        app_shutdown_apply,
        app_shutdown_status,
        app_shutdown_finalize,
        app_update_check,
        app_update_rollback,
        app_feature_flags_read,
        sync_metrics_for_game,
        sync_providers_read,
        sync_provider_action,
        lan_game_inventory_read,
        lan_game_share_update,
        game_visibility_update,
        lan_server_game_inventory_read,
        lan_server_settings_update,
        lan_server_settings_read,
        lan_disabled_game_ids_read,
        share_channels_read,
        extra_sync_items_import_bootstrap,
        party_hub,
        firewall_status=firewall_status,
        firewall_repair=firewall_repair,
        ui_preferences_update=ui_preferences_update,
        library_folder_create=library_folder_create,
        distribution_pause_set=distribution_pause_set,
        netboot_call=netboot_call,
        sync_remove_all=sync_remove_all,
    )
    return _ApiHttpServer((host, port), handler)
