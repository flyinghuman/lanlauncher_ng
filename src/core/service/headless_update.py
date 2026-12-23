"""Manual updater for LLNG Headless (LLNG-586), started as root through ``tools/scripts/update-headless.sh``.

The server applies updates only when somebody stops it from its window, and a headless server has
none. This takes the signed package from the library's update channel, swaps the installation with
the same wrapper the desktop uses, and goes back to the old version when the new one does not serve.

It runs as root and reads from folders the service user can write, so it trusts nothing there:
manifest and package are first copied to a root-only folder and only the copies are checked and used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

# Imported up front: the installation these come from is moved away during the update.
from src.core.service.app import Application
from src.core.version import APP_VERSION

SERVICE = "llng-headless.service"
UNIT_PATH = Path("/etc/systemd/system") / SERVICE
DEFAULT_MANIFEST = "ng_provider/update/update-manifest.json"
WRAPPER = "scripts/wrappers/linux/llng-updater.sh"
ALWAYS_PRESERVED = ("data", ".venv-runtime-lin")
START_TIMEOUT_SECONDS = 90
STABLE_SECONDS = 5


class UpdateError(Exception):
    """A reason, in plain words, why nothing (more) was changed."""


def read_unit(text: str) -> dict:
    """User and library folder of the installed service."""
    user = re.search(r"^User=(.+)$", text, re.MULTILINE)
    library = re.search(r'^Environment="LLNG_HEADLESS_LIBRARY=(.*)"$', text, re.MULTILINE)
    return {
        "user": user.group(1).strip() if user else "llng",
        "library": library.group(1) if library else "",
    }


def _json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def find_manifest(prefix: Path, unit_library: str) -> Path:
    """The channel's manifest in the library the server uses now (it can be changed by an admin)."""
    config = _json(prefix / "config" / "core.json")
    configured = Path(str(config.get("update_manifest_path") or DEFAULT_MANIFEST))
    if configured.is_absolute():
        return configured
    settings = _json(prefix / str(config.get("settings_path") or "data/settings.json"))
    library = str(settings.get("linux_install_path") or unit_library)
    if not library:
        raise UpdateError("No library folder is known; give the manifest with --manifest.")
    return Path(library) / configured


def prepare(manifest: Path, incoming: Path, current_version: str) -> dict | None:
    """Copy and check the offered update. None when it is not newer than the installation."""
    # The signature and version rules of the application itself; they need no running instance.
    rules = Application.__new__(Application)
    shutil.rmtree(incoming, ignore_errors=True)
    incoming.mkdir(parents=True, mode=0o700)
    local_manifest = incoming / "update-manifest.json"
    try:
        shutil.copyfile(manifest, local_manifest)
    except OSError as error:
        raise UpdateError(f"No update manifest at {manifest}: {error.strerror}") from error
    data = _json(local_manifest)
    valid, reason = rules._verify_update_manifest_signature(data)
    if not valid:
        raise UpdateError(f"The manifest is not signed correctly ({reason}).")
    version = str(data.get("version", "")).strip()
    if rules._version_rank(version) <= rules._version_rank(current_version):
        return None
    payload = data.get("payload") or {}
    name = str(payload.get("path", ""))
    install = data.get("install") or {}
    if not name or Path(name).name != name or install.get("mode") != "directory_swap":
        raise UpdateError("The manifest does not describe a package next to it that replaces the installation.")
    local_payload = incoming / name
    try:
        shutil.copyfile(manifest.parent / name, local_payload)
    except OSError as error:
        raise UpdateError(f"The package {name} is not there (yet): {error.strerror}") from error
    digest = hashlib.sha256()
    with local_payload.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != str(payload.get("sha256", "")).lower():
        raise UpdateError(f"The package {name} does not match its checksum (still arriving?).")
    preserved = [str(item) for item in install.get("preserve_paths") or []]
    preserved = [item for item in preserved if item and not item.startswith("/") and ".." not in item]
    return {
        "version": version,
        "manifest": local_manifest,
        "payload": local_payload,
        "sha256": digest.hexdigest(),
        "preserve": list(dict.fromkeys([*ALWAYS_PRESERVED, *preserved])),
    }


class Systemd:
    """The service, as the updater needs it."""

    def __init__(self, port: int):
        self.url = f"http://127.0.0.1:{port}/"

    def stop(self) -> None:
        subprocess.run(["systemctl", "stop", SERVICE], check=True)

    def start(self) -> None:
        subprocess.run(["systemctl", "reset-failed", SERVICE], check=False, capture_output=True)
        subprocess.run(["systemctl", "start", SERVICE], check=False)

    def active(self) -> bool:
        return subprocess.run(["systemctl", "is-active", "--quiet", SERVICE], check=False).returncode == 0

    def answers(self) -> bool:
        try:
            with urllib.request.urlopen(self.url, timeout=3) as response:  # noqa: S310 - loopback only
                return response.status == 200
        except OSError:
            return False


def serves(service, timeout: float = START_TIMEOUT_SECONDS, stable: float = STABLE_SECONDS, sleep=time.sleep) -> bool:
    """Active and answering, and still so a moment later: a crash loop must not count."""
    waited = 0.0
    while waited <= timeout:
        if service.active() and service.answers():
            sleep(stable)
            return service.active() and service.answers()
        sleep(1)
        waited += 1
    return False


def give_to(path: Path, user: str, chown=None) -> None:
    """Hand a folder back to the service user, never following a link out of it."""
    if chown is None:
        import pwd  # noqa: PLC0415 - Linux only

        entry = pwd.getpwnam(user)

        def chown(target: str) -> None:
            os.lchown(target, entry.pw_uid, entry.pw_gid)

    if not path.is_dir() or path.is_symlink():
        return
    chown(str(path))
    for root, folders, files in os.walk(path, followlinks=False):
        for name in (*folders, *files):
            chown(os.path.join(root, name))


def say_now(text: str) -> None:
    """Unbuffered, so that the lines stay in order with the wrapper's own output."""
    print(text, flush=True)


def apply(prefix: Path, work: Path, offer: dict, user: str, service, *, current_version: str, say=say_now, chown=None, wait=serves) -> None:
    session = f"headless-{int(time.time())}"
    wrapper = work / "llng-updater.sh"  # a copy: the installed one moves with the installation
    shutil.copyfile(prefix / WRAPPER, wrapper)
    # Without these the wrapper would give data, config and the Python that root runs to whoever called sudo.
    env = {key: value for key, value in os.environ.items() if key not in ("SUDO_UID", "SUDO_GID") and not key.startswith("LLNG_UPDATER_")}
    command = [
        "sh", str(wrapper),
        "--manifest-path", str(offer["manifest"]),
        "--current-version", current_version,
        "--target-version", offer["version"],
        "--session-id", session,
        "--payload-path", str(offer["payload"]),
        "--payload-sha256", offer["sha256"],
        "--install-mode", "directory_swap",
        "--install-target-path", str(prefix),
        "--preserve-paths-csv", ",".join(offer["preserve"]),
        "--health-check-type", "none",
        "--repo-root", str(work),
    ]

    def own() -> None:
        for name in ("data", "config"):
            give_to(prefix / name, user, chown)

    say("Stopping the service ...")
    service.stop()
    started = False
    try:
        code = subprocess.run(command, env=env, cwd="/", check=False).returncode
        if code != 0:
            # The wrapper has already put the old installation back.
            raise UpdateError(f"The update could not be installed (updater exit {code}); the old version stays.")
        own()
        say(f"Starting version {offer['version']} ...")
        service.start()
        started = True
        if wait(service):
            return
        backup = work / "data" / "update" / "backup" / session / "current"
        if not backup.is_dir():
            raise UpdateError("The new version does not serve and there is no backup to return to. See the journal.")
        say("The new version does not serve; returning to the old one ...")
        service.stop()
        started = False
        failed = work / f"failed-{session}"
        prefix.rename(failed)
        backup.rename(prefix)
        shutil.rmtree(failed, ignore_errors=True)
        raise UpdateError(f"Version {offer['version']} did not start; version {current_version} is back, with its data.")
    finally:
        # Whatever happened, do not leave the server switched off.
        if not started and (prefix / "run.sh").exists():
            service.start()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="update-headless.sh", description="Update an installed LLNG Headless server.")
    parser.add_argument("--check", action="store_true", help="only say whether an update is there")
    parser.add_argument("--manifest", type=Path, help="update-manifest.json to use instead of the one in the library")
    parser.add_argument("--prefix", type=Path, default=Path.cwd(), help="the installation (default: the one this belongs to)")
    args = parser.parse_args(argv)
    prefix = args.prefix.resolve()
    manifest = args.manifest.resolve() if args.manifest else None
    if os.geteuid() != 0:
        print("Run as root (sudo).", file=sys.stderr)
        return 1
    os.chdir("/")
    import fcntl  # noqa: PLC0415 - Linux only

    # Next to the installation: same file system for the swap, and nobody but root gets in.
    work = prefix.parent / ".llng-headless-update"
    work.mkdir(mode=0o700, exist_ok=True)
    info = work.lstat()
    if work.is_symlink() or info.st_uid != 0:
        print(f"{work} does not belong to root; remove it and try again.", file=sys.stderr)
        return 1
    with (work / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Another update is running.", file=sys.stderr)
            return 1
        try:
            unit = read_unit(UNIT_PATH.read_text(encoding="utf-8")) if UNIT_PATH.exists() else None
            if unit is None:
                raise UpdateError(f"{SERVICE} is not installed; run install-headless.sh first.")
            offer = prepare(manifest or find_manifest(prefix, unit["library"]), work / "incoming", APP_VERSION)
            if offer is None:
                print(f"Version {APP_VERSION} is up to date.")
                return 0
            say_now(f"Version {offer['version']} is available (installed: {APP_VERSION}).")
            if args.check:
                return 0
            port = int(_json(prefix / "config" / "core.json").get("bind_port") or 18080)
            apply(prefix, work, offer, unit["user"], Systemd(port), current_version=APP_VERSION)
            print(f"LLNG Headless runs version {offer['version']}.")
            return 0
        except (UpdateError, subprocess.CalledProcessError) as error:
            print(str(error), file=sys.stderr)
            return 1
        finally:
            shutil.rmtree(work / "incoming", ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
