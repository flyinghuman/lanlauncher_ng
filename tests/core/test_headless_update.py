"""The manual updater of LLNG Headless (LLNG-586): checks, swap with the real wrapper, rollback."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from src.core.service import app as app_module
from src.core.service import headless_update as update

ROOT = Path(__file__).resolve().parents[2]


def _prime(bits: int, rng: random.Random) -> int:
    while True:
        number = rng.getrandbits(bits) | (1 << (bits - 1)) | 1
        if number % 65537 != 1 and all(pow(base, number - 1, number) == 1 for base in (2, 3, 5, 7, 11)):
            return number


def _key() -> tuple[int, int]:
    """A throwaway signing key: modulus and private exponent."""
    rng = random.Random(586)
    p, q = _prime(512, rng), _prime(512, rng)
    return p * q, pow(65537, -1, (p - 1) * (q - 1))


class HeadlessUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.modulus, self.private = _key()
        keys = mock.patch.dict(app_module.UPDATE_MANIFEST_PUBLIC_KEYS, {"test": (self.modulus, 65537)})
        keys.start()
        self.addCleanup(keys.stop)
        self.channel = self.root / "library" / "ng_provider" / "update"
        self.channel.mkdir(parents=True)

    def publish(self, version: str = "9.0.000", **changes) -> Path:
        package = io.BytesIO()
        with zipfile.ZipFile(package, "w") as archive:
            for name, text, mode in (("VERSION", version, 0o666), ("run.sh", "#!/bin/sh\n", 0o777)):
                entry = zipfile.ZipInfo(name)
                entry.external_attr = (0o100000 | mode) << 16
                archive.writestr(entry, text)
        (self.channel / "package.zip").write_bytes(package.getvalue())
        manifest = {
            "version": version,
            "payload": {"path": "package.zip", "sha256": hashlib.sha256(package.getvalue()).hexdigest()},
            "install": {"mode": "directory_swap", "target_path": ".", "preserve_paths": ["data", "../etc", "/etc"]},
        }
        manifest.update(changes)
        digest = app_module._SHA256_DIGEST_INFO_PREFIX + hashlib.sha256(
            app_module.Application.__new__(app_module.Application)._canonical_manifest_bytes(manifest)
        ).digest()
        size = (self.modulus.bit_length() + 7) // 8
        block = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
        signature = pow(int.from_bytes(block, "big"), self.private, self.modulus).to_bytes(size, "big")
        manifest["signature"] = {"key_id": "test", "value": base64.b64encode(signature).decode()}
        path = self.channel / "update-manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        return path

    def prepare(self, manifest: Path, current: str = "1.0.000"):
        return update.prepare(manifest, self.root / "incoming", current)

    def test_only_a_newer_signed_and_complete_package_is_offered(self) -> None:
        manifest = self.publish()
        offer = self.prepare(manifest)
        self.assertEqual(offer["version"], "9.0.000")
        self.assertEqual(offer["preserve"], ["data", ".venv-runtime-lin"])
        self.assertEqual(offer["payload"].parent, self.root / "incoming")  # checked copy, not the channel's file
        self.assertIsNone(self.prepare(manifest, "9.0.000"))
        self.assertIsNone(self.prepare(manifest, "10.0.000"))
        (self.channel / "package.zip").write_bytes(b"half")
        with self.assertRaisesRegex(update.UpdateError, "checksum"):
            self.prepare(manifest)
        (self.channel / "package.zip").unlink()
        with self.assertRaisesRegex(update.UpdateError, "not there"):
            self.prepare(manifest)
        data = json.loads(self.publish().read_text(encoding="utf-8"))
        data["version"] = "99.0.000"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(update.UpdateError, "signed"):
            self.prepare(manifest)
        with self.assertRaisesRegex(update.UpdateError, "next to it"):
            self.prepare(self.publish(payload={"path": "../package.zip", "sha256": "0" * 64}))

    def test_the_library_of_the_settings_wins_over_the_unit(self) -> None:
        prefix = self.root / "install"
        (prefix / "data").mkdir(parents=True)
        unit = update.read_unit('User=llng\nEnvironment="LLNG_HEADLESS_LIBRARY=/srv/lan"\n')
        self.assertEqual(unit, {"user": "llng", "library": "/srv/lan"})
        default = Path("ng_provider/update/update-manifest.json")
        self.assertEqual(update.find_manifest(prefix, "/srv/lan"), Path("/srv/lan") / default)
        (prefix / "data" / "settings.json").write_text(json.dumps({"linux_install_path": "/mnt/games"}))
        self.assertEqual(update.find_manifest(prefix, "/srv/lan"), Path("/mnt/games") / default)

    def test_a_version_counts_only_when_it_keeps_serving(self) -> None:
        def service(answers):
            replies = iter(answers)
            return mock.Mock(active=lambda: True, answers=lambda: next(replies, False))

        self.assertTrue(update.serves(service([False, True, True]), sleep=lambda _s: None))
        self.assertFalse(update.serves(service([True, False]), sleep=lambda _s: None))
        self.assertFalse(update.serves(service([]), timeout=3, sleep=lambda _s: None))


@unittest.skipUnless(os.name == "posix" and shutil.which("sh"), "needs a POSIX shell")
class HeadlessSwapTests(HeadlessUpdateTests):
    """The real wrapper on a throwaway installation; only the service is replaced."""

    def installation(self) -> Path:
        prefix = self.root / "opt" / "llng"
        wrapper = prefix / update.WRAPPER
        wrapper.parent.mkdir(parents=True)
        shutil.copyfile(ROOT / update.WRAPPER, wrapper)
        (prefix / "VERSION").write_text("1.0.000")
        (prefix / "run.sh").write_text("#!/bin/sh\n")
        (prefix / "data").mkdir()
        (prefix / "data" / "lanlauncher.db").write_text("old database")
        (prefix / "config").mkdir()
        (prefix / ".venv-runtime-lin" / "bin").mkdir(parents=True)
        (prefix / ".venv-runtime-lin" / "bin" / "python").symlink_to(sys.executable)
        return prefix

    def apply(self, prefix: Path, *, serving: bool):
        work = self.root / "opt" / ".work"
        work.mkdir()
        offer = update.prepare(self.publish(), work / "incoming", "1.0.000")
        calls: list[str] = []
        owned: list[str] = []
        service = mock.Mock(stop=lambda: calls.append("stop"), start=lambda: calls.append("start"))

        def wait(_service) -> bool:
            (prefix / "data" / "lanlauncher.db").write_text("migrated database")
            return serving

        with mock.patch.dict(os.environ, {"SUDO_UID": "4242", "SUDO_GID": "4242"}):
            update.apply(prefix, work, offer, "llng", service, current_version="1.0.000",
                         say=lambda _text: None, chown=owned.append, wait=wait)
        return calls, owned

    def test_the_new_version_replaces_the_old_and_keeps_data(self) -> None:
        prefix = self.installation()
        calls, owned = self.apply(prefix, serving=True)
        self.assertEqual(calls, ["stop", "start"])
        self.assertEqual((prefix / "VERSION").read_text(), "9.0.000")
        self.assertTrue(os.access(prefix / "run.sh", os.X_OK))
        self.assertTrue((prefix / ".venv-runtime-lin" / "bin" / "python").exists())
        # Only data and config go to the service user, never the Python that root runs.
        self.assertIn(str(prefix / "data" / "lanlauncher.db"), owned)
        self.assertTrue(all(Path(path).relative_to(prefix).parts[0] in ("data", "config") for path in owned))

    def test_a_version_that_does_not_serve_is_taken_back_with_its_data(self) -> None:
        prefix = self.installation()
        with self.assertRaisesRegex(update.UpdateError, "is back"):
            self.apply(prefix, serving=False)
        self.assertEqual((prefix / "VERSION").read_text(), "1.0.000")
        self.assertEqual((prefix / "data" / "lanlauncher.db").read_text(), "old database")

    def test_without_unzip_the_package_is_unpacked_with_python(self) -> None:
        bare = self.root / "bin"
        bare.mkdir()
        tools = "sh python3 date sha256sum awk mkdir cp rm mv find wc head sed tr tail ls id chmod dirname basename cat rmdir"
        for tool in tools.split():
            if shutil.which(tool):
                (bare / tool).symlink_to(shutil.which(tool))
        prefix = self.installation()
        with mock.patch.dict(os.environ, {"PATH": str(bare)}):
            self.apply(prefix, serving=True)
        self.assertEqual((prefix / "VERSION").read_text(), "9.0.000")
        self.assertTrue(os.access(prefix / "run.sh", os.X_OK))

    # Inherited checks already run in the base class.
    test_only_a_newer_signed_and_complete_package_is_offered = None
    test_the_library_of_the_settings_wins_over_the_unit = None
    test_a_version_counts_only_when_it_keeps_serving = None


class HeadlessScriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("bash"), "bash is needed")
    def test_scripts_parse_and_the_installer_brings_the_environment(self) -> None:
        for script in ("tools/scripts/update-headless.sh", "tools/scripts/install-headless.sh"):
            subprocess.run(["bash", "-n", script], check=True)
        installer = Path("tools/scripts/install-headless.sh").read_text(encoding="utf-8")
        self.assertIn('python3 -m venv --without-pip --copies "$PREFIX/.venv-runtime-lin"', installer)


if __name__ == "__main__":
    unittest.main()
