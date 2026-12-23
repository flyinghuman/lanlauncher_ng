"""CLI entrypoint for lanlauncher-core."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
from pathlib import Path
from threading import Event, Thread

from src.core.config.loader import load_config
from src.core.db.migrations import SCHEMA_VERSION
from src.core.db.rollback import (
    create_db_backup,
    latest_db_backup,
    list_db_backups,
    restore_db_backup,
)
from src.core.db.store import open_database
from src.core.service.app import Application
from src.core.service.logging_setup import configure_logging
from src.core.version import APP_VERSION


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="LANLauncherNG core service")
    parser.add_argument("--config", default=None, help="Path to config JSON file")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--migrate-db",
        action="store_true",
        help="Apply pending SQLite migrations and exit without starting the service.",
    )
    mode_group.add_argument(
        "--rollback-db",
        action="store_true",
        help="Restore SQLite DB from latest backup and exit without starting the service.",
    )
    mode_group.add_argument(
        "--list-db-backups",
        action="store_true",
        help="List discovered DB backup snapshots and exit.",
    )
    parser.add_argument(
        "--db-path",
        default=None,
        help="Optional DB path override for --migrate-db/--rollback-db (default: config db_path).",
    )
    parser.add_argument(
        "--rollback-source",
        default=None,
        help="Optional backup file path for --rollback-db (default: latest backup).",
    )
    parser.add_argument(
        "--target-schema-version",
        default=None,
        type=int,
        help="Optional schema version target for automatic backup selection in --rollback-db.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="LLNG Headless: run the server services without a window (also LLNG_HEADLESS=1).",
    )
    parser.add_argument(
        "--library",
        default=None,
        help="Headless: the library folder (the LAN folder); kept in the settings.",
    )
    parser.add_argument(
        "--nickname",
        default=None,
        help="Headless: the name of this server in the LAN party (default: LLNG <host name>).",
    )
    return parser


def _follow_window_process(environ, request_shutdown, wait_for_exit=None) -> bool:
    """Windows: started by llng-window.exe (ADR-0006), which shows the UI itself.

    Opens no browser then and shuts down once that window program has ended (the
    user chose Quit). Returns False when the launcher was started some other way.
    """
    raw = str(environ.get("LLNG_WINDOW_PID", "")).strip()
    if not raw.isdigit() or int(raw) <= 0:
        return False
    if wait_for_exit is None:
        if sys.platform != "win32":
            return False
        from src.core.platform.windows.adapter import wait_for_process_exit as wait_for_exit
    pid = int(raw)

    def _watch() -> None:
        wait_for_exit(pid)
        request_shutdown("ui_window_closed")

    Thread(target=_watch, name="llng-window-watch", daemon=True).start()
    return True


def _offer_webview2_install(
    environ, request_shutdown, library=lambda: None, platform=None, root=None, offer=None, relaunch=None
) -> bool:
    """Windows: the browser fallback runs because the WebView2 runtime is missing (LLNG-421).

    Asks once whether to install it; after a successful install the launcher restarts
    into the native window. Does nothing without the bundled window program, when the
    window program already started this backend, or on other systems.
    """
    if (platform or sys.platform) != "win32" or str(environ.get("LLNG_WINDOW_PID", "")).strip():
        return False
    base = Path(root) if root is not None else Path.cwd()
    window_exe = base / "vendor" / "bin" / "windows-amd64" / "llng-window.exe"
    if not window_exe.is_file():
        return False
    if offer is None or relaunch is None:
        from src.core.platform.windows import webview2

        offer = offer or webview2.offer_installation
        relaunch = relaunch or webview2.relaunch_into_window

    def _run() -> None:
        try:
            # The offer starts the restart itself (before it says "restarting"), then this
            # backend ends; the helper waits for that and starts the window.
            result = offer(base, library, relaunch=lambda: relaunch(window_exe, base))
            if result == "installed":
                request_shutdown("webview2_installed")
        except Exception:  # the question must never take the launcher down
            logging.getLogger(__name__).exception("webview2_offer_failed")

    Thread(target=_run, name="llng-webview2-offer", daemon=True).start()
    return True


def main() -> int:
    args = build_parser().parse_args()
    config = load_config(args.config)
    configure_logging(config.log_level, log_path=config.log_path)

    if bool(getattr(args, "migrate_db", False)):
        target_db_path = str(getattr(args, "db_path", "") or config.db_path).strip()
        try:
            backup_path = create_db_backup(target_db_path, app_version=APP_VERSION)
            db = open_database(target_db_path)
            row = db.connection.execute(
                "SELECT COALESCE(MAX(version), 0) FROM schema_migrations"
            ).fetchone()
            db.connection.close()
            version = int(row[0]) if row else 0
            logging.getLogger(__name__).info(
                "db_migration_complete path=%s version=%s", target_db_path, version
            )
            if backup_path is not None:
                logging.getLogger(__name__).info(
                    "db_migration_backup_created path=%s backup=%s",
                    target_db_path,
                    backup_path,
                )
            print(f"DB migration complete: {target_db_path} (schema_version={version})")
            if backup_path is not None:
                print(f"DB backup created: {backup_path}")
            return 0
        except OSError as exc:
            logging.getLogger(__name__).error(
                "db_migration_failed path=%s error=%s", target_db_path, exc
            )
            print(f"DB migration failed: {target_db_path} ({exc})", file=sys.stderr)
            return 1

    if bool(getattr(args, "list_db_backups", False)):
        target_db_path = str(getattr(args, "db_path", "") or config.db_path).strip()
        backups = list_db_backups(target_db_path)
        if not backups:
            print(f"No DB backups found for {target_db_path}")
            return 0
        print(f"DB backups for {target_db_path}:")
        for item in backups:
            print(
                "- "
                f"path={item.get('backup_path', '')} "
                f"schema_version={item.get('schema_version', 0)} "
                f"app_version={item.get('app_version', '')} "
                f"created_at_utc={item.get('created_at_utc', '')}"
            )
        return 0

    if bool(getattr(args, "rollback_db", False)):
        target_db_path = str(getattr(args, "db_path", "") or config.db_path).strip()
        source = str(getattr(args, "rollback_source", "") or "").strip()
        target_schema_version_raw = getattr(args, "target_schema_version", None)
        target_schema_version = (
            int(target_schema_version_raw)
            if target_schema_version_raw is not None
            else SCHEMA_VERSION
        )
        source_path = source or ""
        if not source_path:
            latest = latest_db_backup(
                target_db_path, target_schema_version=target_schema_version
            )
            if latest is None:
                print(
                    "DB rollback failed: no backup found for "
                    f"{target_db_path} (target_schema_version={target_schema_version})",
                    file=sys.stderr,
                )
                return 1
            source_path = str(latest)
        try:
            restore_db_backup(target_db_path, source_path)
            logging.getLogger(__name__).info(
                "db_rollback_complete path=%s source=%s", target_db_path, source_path
            )
            print(f"DB rollback complete: {target_db_path} (source={source_path})")
            return 0
        except OSError as exc:
            logging.getLogger(__name__).error(
                "db_rollback_failed path=%s source=%s error=%s",
                target_db_path,
                source_path,
                exc,
            )
            print(
                f"DB rollback failed: {target_db_path} (source={source_path}) ({exc})",
                file=sys.stderr,
            )
            return 1

    import os

    from src.core.service import headless as headless_mode

    headless = headless_mode.wanted(bool(getattr(args, "headless", False)))
    # The systemd unit passes these as environment values (no quoting of names with spaces).
    if headless:
        for key in ("library", "nickname"):
            if not getattr(args, key, None):
                value = os.environ.get(f"LLNG_HEADLESS_{key.upper()}", "")
                setattr(args, key, headless_mode.first_value(config.settings_path, key, value))
        seeded = headless_mode.seed_settings(
            config.settings_path,
            headless_mode.default_user_settings(config),
            library=str(getattr(args, "library", "") or "").strip(),
            nickname=str(getattr(args, "nickname", "") or "").strip(),
        )
        logging.getLogger(__name__).info(
            "headless_start nickname=%s library=%s", seeded.nickname, seeded.linux_install_path
        )
    app = Application(config, headless=headless)
    shutdown_started = Event()

    def _request_shutdown(reason: str) -> None:
        if shutdown_started.is_set():
            return
        shutdown_started.set()
        logging.getLogger(__name__).info("shutdown_requested reason=%s", reason)
        # Avoid stopping the HTTP server directly from signal-handler context.
        Thread(target=app.stop, daemon=True).start()

    def _signal_handler(_sig: int, _frame: object) -> None:
        _request_shutdown("signal")

    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    try:
        # Start serving immediately so static frontend assets are reachable while
        # backend bootstrap (catalog import/scan/sync prep) is still warming up.
        run_thread = Thread(target=app.run, daemon=True)
        run_thread.start()

        if not headless and not _follow_window_process(os.environ, _request_shutdown) and (
            os.environ.get("LLNG_NO_BROWSER", "0") != "1"
        ):
            from src.core.platform.browser import launch_ui_async

            host = (
                config.bind_host
                if config.bind_host not in ("0.0.0.0", "::")
                else "127.0.0.1"
            )
            url = f"http://{host}:{config.bind_port}/"
            launch_ui_async(
                url,
                delay=0.15,
                on_closed=lambda: _request_shutdown("ui_window_closed"),
            )
            _offer_webview2_install(
                os.environ,
                _request_shutdown,
                library=lambda: Path(app._effective_library_path()),  # noqa: SLF001
            )

        app.bootstrap()
        run_thread.join()
    except OSError as exc:
        logging.getLogger(__name__).error("startup_failed: %s", exc)
        app.stop()
        return 1
    except Exception:
        app.stop()
        raise
    except KeyboardInterrupt:
        app.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
