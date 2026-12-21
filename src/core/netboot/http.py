"""HTTP server of the netboot service: boot script, kernel, initramfs and the squashfs (ADR-0008).

Only the three files of the chosen image and the menu script are served, nothing else of the server's disk.
The squashfs is several GB, so ranges are supported (the client resumes an interrupted download).
"""

from __future__ import annotations

import logging
import re
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable

from src.core.netboot.config import NetbootSettings, ipxe_script
from src.core.netboot.events import NetbootEvents
from src.core.netboot.image import IMAGE_FILES, NetbootImage

_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
_CHUNK = 1 << 20


class ClientActivity:
    """Which computers fetched what, for the status view."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._clients: dict[str, dict] = {}

    def note(self, address: str, name: str, sent: int, total: int) -> None:
        with self._lock:
            entry = self._clients.setdefault(address, {"address": address, "files": {}})
            entry["last_seen"] = time.time()
            entry["files"][name] = {"sent": sent, "total": total}

    def snapshot(self) -> list[dict]:
        with self._lock:
            return sorted((dict(entry) for entry in self._clients.values()), key=lambda e: -e.get("last_seen", 0))


class NetbootHttpServer:
    def __init__(
        self,
        host: str,
        settings: NetbootSettings,
        image_supplier: Callable[[], NetbootImage | None],
        events: NetbootEvents | None = None,
    ) -> None:
        self.activity = ClientActivity()
        self.events = events or NetbootEvents()
        events_of = self.events
        progress: dict[tuple[str, str], int] = {}
        self._image_supplier = image_supplier
        self._settings = settings
        activity = self.activity
        image_of = image_supplier

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def log_message(self, fmt: str, *args) -> None:  # noqa: A003 - stdlib signature
                logging.getLogger(__name__).debug("netboot_http " + fmt, *args)

            def _send(self, status: HTTPStatus, body: bytes = b"", content_type: str = "text/plain", extra=None) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                for key, value in (extra or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def do_HEAD(self) -> None:  # noqa: N802
                self.do_GET()

            def do_GET(self) -> None:  # noqa: N802
                path = self.path.split("?", 1)[0]
                image = image_of()
                if path == "/netboot/health":
                    self._send(HTTPStatus.OK, b"ok")
                    return
                if image is None:
                    self._send(HTTPStatus.SERVICE_UNAVAILABLE, b"no image")
                    return
                if path == "/netboot/boot.ipxe":
                    host_header = self.headers.get("Host") or ""
                    host_name = host_header if re.fullmatch(r"[0-9A-Za-z.\-:\[\]]{1,80}", host_header) else ""
                    if not host_name:
                        self._send(HTTPStatus.BAD_REQUEST, b"host missing")
                        return
                    script = ipxe_script(
                        settings_of_server(),
                        host=host_name,
                        image_version=image.version,
                        sha256=image.sha256["rootfs.sfs"],
                    )
                    activity.note(self.client_address[0], "boot.ipxe", 1, 1)
                    events_of.add("http", "boot.ipxe", self.client_address[0])
                    self._send(HTTPStatus.OK, script.encode("utf-8"), "text/plain; charset=utf-8")
                    return
                match = re.fullmatch(r"/netboot/image/([A-Za-z0-9._-]{1,64})/([a-z.]+)", path)
                if not match or match.group(1) != image.version or match.group(2) not in IMAGE_FILES:
                    self._send(HTTPStatus.NOT_FOUND, b"not found")
                    return
                self._send_file(image, match.group(2))

            def _send_file(self, image: NetbootImage, name: str) -> None:
                file_path = image.path(name)
                total = image.sizes[name]
                start, end = 0, total - 1
                status = HTTPStatus.OK
                header = self.headers.get("Range")
                if header:
                    parsed = _RANGE_RE.match(header.strip())
                    if not parsed or (not parsed.group(1) and not parsed.group(2)):
                        self._send(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, b"", extra={"Content-Range": f"bytes */{total}"})
                        return
                    if parsed.group(1):
                        start = int(parsed.group(1))
                        end = int(parsed.group(2)) if parsed.group(2) else total - 1
                    else:
                        start = max(0, total - int(parsed.group(2)))
                    end = min(end, total - 1)
                    if start > end or start >= total:
                        self._send(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, b"", extra={"Content-Range": f"bytes */{total}"})
                        return
                    status = HTTPStatus.PARTIAL_CONTENT
                length = end - start + 1
                if self.command != "HEAD":
                    resume = f" (from {start * 100 // total} %)" if start else ""
                    events_of.add("http", f"{name}: download started{resume}", self.client_address[0])
                    progress[(self.client_address[0], name)] = start * 10 // total
                self.send_response(status)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(length))
                if status == HTTPStatus.PARTIAL_CONTENT:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{total}")
                self.end_headers()
                if self.command == "HEAD":
                    return
                sent = 0
                try:
                    with file_path.open("rb") as handle:
                        handle.seek(start)
                        while sent < length:
                            chunk = handle.read(min(_CHUNK, length - sent))
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                            sent += len(chunk)
                            activity.note(self.client_address[0], name, start + sent, total)
                            step = (start + sent) * 10 // total
                            key = (self.client_address[0], name)
                            if step > progress.get(key, 0) and start + sent < total:
                                progress[key] = step
                                events_of.add("http", f"{name}: {step * 10} %", self.client_address[0])
                    if start + sent >= total:
                        events_of.add("http", f"{name}: complete", self.client_address[0])
                except (BrokenPipeError, ConnectionResetError):
                    return

        def settings_of_server() -> NetbootSettings:
            return self._settings

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            request_queue_size = 64

        self._server = Server((host, settings.http_port), Handler)
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    def start(self) -> None:
        self._thread = threading.Thread(target=self._server.serve_forever, name="netboot-http", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        if self._thread is not None:
            self._thread.join(timeout=5)
