import json
import tempfile
import threading
import unittest
from pathlib import Path

from src.core import main as core_main
from src.core.platform.windows import webview2


def _locales(root: Path) -> None:
    for locale, offer in (("en", "Install now?"), ("de", "Jetzt installieren?")):
        folder = root / "src" / "frontend" / "app" / "locales" / locale
        folder.mkdir(parents=True)
        (folder / "ui.json").write_text(
            json.dumps(
                {
                    "window.webview2_title": "T-" + locale,
                    "window.webview2_offer": offer,
                    "window.webview2_done": "done-" + locale,
                    "window.webview2_failed": "failed-" + locale,
                    "window.webview2_cancelled": "cancelled-" + locale,
                    "window.webview2_done_manual": "manual-" + locale,
                }
            ),
            encoding="utf-8",
        )


class OfferTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        _locales(self.root)
        self.shown: list[str] = []
        self.installed_after = True

    def _offer(self, *, answer: bool = True, install=None, download=None, german: bool = False, present: bool = False, relaunch=lambda: True):
        calls = {"asked": 0}

        def ask(title: str, text: str) -> bool:
            calls["asked"] += 1
            self.shown.append(f"{title}|{text}")
            return answer

        result = webview2.offer_installation(
            self.root,
            lambda: self.root / "library",
            installed=lambda: present or (self.installed_after and getattr(self, "_ran", False)),
            ask=ask,
            inform=lambda title, text: self.shown.append(f"{title}|{text}"),
            install=install or self._install_ok,
            download=download or (lambda folder: folder / "boot.exe"),
            german=german,
            relaunch=relaunch,
        )
        return result, calls["asked"]

    def _install_ok(self, installer: Path) -> int:
        self._ran = True
        self.installed_path = installer
        return 0

    def test_nothing_happens_when_the_runtime_is_there(self) -> None:
        self.assertEqual(self._offer(present=True), ("present", 0))

    def test_yes_installs_from_the_offline_installer_first(self) -> None:
        offline = self.root / "vendor" / "installers"
        offline.mkdir(parents=True)
        (offline / "MicrosoftEdgeWebView2RuntimeInstallerX64.exe").write_bytes(b"MZ")
        result, _ = self._offer()
        self.assertEqual(result, "installed")
        self.assertEqual(self.installed_path.parent, offline)
        self.assertEqual(self.shown[-1], "T-en|done-en")

    def test_the_notice_only_promises_a_restart_that_was_started(self) -> None:
        order: list[str] = []

        def relaunch() -> bool:
            order.append("relaunch")
            return False

        self.assertEqual(self._offer(relaunch=relaunch)[0], "installed")
        self.assertEqual(self.shown[-1], "T-en|manual-en")
        self.assertEqual(order, ["relaunch"])

    def test_library_tools_folder_is_searched_for_offline_parties(self) -> None:
        tools = self.root / "library" / "ng_provider" / "tools" / "webview2"
        tools.mkdir(parents=True)
        (tools / "MicrosoftEdgeWebView2RuntimeInstallerX64.exe").write_bytes(b"MZ")
        self.assertEqual(self._offer()[0], "installed")
        self.assertEqual(self.installed_path.parent, tools)

    def test_without_an_offline_installer_the_bootstrapper_is_downloaded(self) -> None:
        downloaded: list[Path] = []

        def download(folder: Path) -> Path:
            downloaded.append(folder)
            return folder / "boot.exe"

        self.assertEqual(self._offer(download=download)[0], "installed")
        self.assertEqual(len(downloaded), 1)
        self.assertEqual(self.installed_path.name, "boot.exe")

    def test_no_answer_is_remembered_and_not_asked_again(self) -> None:
        self.assertEqual(self._offer(answer=False), ("declined", 1))
        self.assertTrue((self.root / webview2.DECLINED_MARKER).exists())
        self.assertEqual(self._offer(answer=True), ("declined", 0))

    def test_german_windows_gets_german_texts(self) -> None:
        self._offer(german=True)
        self.assertEqual(self.shown[0], "T-de|Jetzt installieren?")

    def test_cancelled_uac_prompt(self) -> None:
        def install(_path: Path) -> int:
            raise OSError(1223, "cancelled")

        self.assertEqual(self._offer(install=install)[0], "cancelled")
        self.assertEqual(self.shown[-1], "T-en|cancelled-en")

    def test_offline_download_failure_names_the_offline_installer(self) -> None:
        def download(_folder: Path) -> Path:
            raise OSError("webview2_download_failed:URLError")

        self.assertEqual(self._offer(download=download)[0], "failed")
        self.assertEqual(self.shown[-1], "T-en|failed-en")

    def test_installer_exit_code_failure(self) -> None:
        self.assertEqual(self._offer(install=lambda _p: 5)[0], "failed")

    def test_texts_fall_back_to_english_and_to_the_key(self) -> None:
        self.assertEqual(webview2.load_texts(self.root, ["window.webview2_offer", "missing.key"], german=False), ["Install now?", "missing.key"])
        self.assertEqual(webview2.load_texts(self.root, ["window.webview2_offer"], german=True), ["Jetzt installieren?"])


class DownloadTests(unittest.TestCase):
    def test_rejects_something_that_is_not_an_executable(self) -> None:
        class Response:
            def __init__(self, data: bytes) -> None:
                self._data = data

            def __enter__(self):
                return self

            def __exit__(self, *_args) -> None:
                return None

            def read(self, _n: int) -> bytes:
                return self._data

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                webview2.download_bootstrapper(Path(tmp), opener=lambda *a, **k: Response(b"<html>"))
            path = webview2.download_bootstrapper(Path(tmp), opener=lambda *a, **k: Response(b"MZ\x90"))
            self.assertEqual(path.read_bytes(), b"MZ\x90")


class RelaunchTests(unittest.TestCase):
    def test_helper_waits_for_this_backend_and_uses_valid_process_flags(self) -> None:
        import subprocess
        from unittest.mock import patch

        flags = {"CREATE_NO_WINDOW": 0x08000000, "CREATE_NEW_PROCESS_GROUP": 0x200, "DETACHED_PROCESS": 0x8}
        with patch.multiple(subprocess, create=True, **flags), patch.object(subprocess, "Popen") as popen:
            self.assertTrue(webview2.relaunch_into_window(Path("C:/App/llng-window.exe"), Path("C:/App"), backend_pid=4242))
        command = popen.call_args.args[0]
        self.assertIn("Wait-Process -Id 4242", command[-1])
        self.assertIn("llng-window.exe", command[-1])
        # CreateProcess rejects CREATE_NO_WINDOW together with DETACHED_PROCESS.
        self.assertEqual(popen.call_args.kwargs["creationflags"] & flags["DETACHED_PROCESS"], 0)
        self.assertTrue(popen.call_args.kwargs["creationflags"] & flags["CREATE_NO_WINDOW"])

    def test_a_failed_start_is_reported(self) -> None:
        import subprocess
        from unittest.mock import patch

        with patch.object(subprocess, "Popen", side_effect=OSError("boom")):
            self.assertFalse(webview2.relaunch_into_window(Path("x.exe"), Path("."), backend_pid=1))


class WindowProgramTests(unittest.TestCase):
    def test_smartscreen_reputation_check_is_off_in_the_window(self) -> None:
        source = (Path(__file__).resolve().parents[2] / "native" / "llng-window" / "src" / "main.rs").read_text(encoding="utf-8")
        self.assertIn("SetIsReputationCheckingRequired(false)", source)

    def test_the_update_notice_is_a_focus_free_toast_at_the_bottom_right(self) -> None:
        source = (Path(__file__).resolve().parents[2] / "native" / "llng-window" / "src" / "updater.rs").read_text(encoding="utf-8")
        for needle in ("WS_EX_TOPMOST", "WS_EX_NOACTIVATE", "SPI_GETWORKAREA", "SW_SHOWNOACTIVATE", "work.right - width - margin", "work.bottom - height - margin"):
            self.assertIn(needle, source)

    def test_a_second_start_asks_the_running_window_to_show_itself(self) -> None:
        # Showing the hidden window from another process left the WebView2 controller hidden
        # (white window on Windows 10); the owner must make it visible again.
        source = (Path(__file__).resolve().parents[2] / "native" / "llng-window" / "src" / "main.rs").read_text(encoding="utf-8")
        self.assertIn("WM_LLNG_SHOW", source)
        self.assertIn("PostMessageW(Some(existing), WM_LLNG_SHOW", source)
        self.assertNotIn("show_window(existing)", source)


class StartupHookTests(unittest.TestCase):
    def _root(self, with_exe: bool) -> tuple[tempfile.TemporaryDirectory, Path]:
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        if with_exe:
            exe = root / "vendor" / "bin" / "windows-amd64" / "llng-window.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"MZ")
        return tmp, root

    def test_skipped_off_windows_when_started_by_the_window_or_without_the_program(self) -> None:
        tmp, root = self._root(True)
        self.addCleanup(tmp.cleanup)
        fail = lambda *a: self.fail("must not be offered")  # noqa: E731
        self.assertFalse(core_main._offer_webview2_install({}, fail, platform="linux", root=root, offer=fail, relaunch=fail))  # noqa: SLF001
        self.assertFalse(core_main._offer_webview2_install({"LLNG_WINDOW_PID": "42"}, fail, platform="win32", root=root, offer=fail, relaunch=fail))  # noqa: SLF001
        tmp2, root2 = self._root(False)
        self.addCleanup(tmp2.cleanup)
        self.assertFalse(core_main._offer_webview2_install({}, fail, platform="win32", root=root2, offer=fail, relaunch=fail))  # noqa: SLF001

    def test_install_restarts_into_the_window_and_stops_this_backend(self) -> None:
        tmp, root = self._root(True)
        self.addCleanup(tmp.cleanup)
        done = threading.Event()
        events: list = []

        def relaunch(exe: Path, base: Path) -> bool:
            events.append(("relaunch", exe.name, base))
            return True

        def shutdown(reason: str) -> None:
            events.append(("shutdown", reason))
            done.set()

        started = core_main._offer_webview2_install(  # noqa: SLF001
            {}, shutdown, platform="win32", root=root, offer=lambda base, library, relaunch: "installed" if relaunch() else "failed", relaunch=relaunch
        )
        self.assertTrue(started)
        self.assertTrue(done.wait(5))
        self.assertEqual(events, [("relaunch", "llng-window.exe", root), ("shutdown", "webview2_installed")])

    def test_the_hook_calls_the_real_offer_with_a_valid_signature(self) -> None:
        # The fakes above accept anything; the real function must accept the hook's call.
        import inspect

        tmp, root = self._root(True)
        self.addCleanup(tmp.cleanup)
        bound: list = []
        done = threading.Event()

        def spy(*args, **kwargs):  # noqa: ANN002,ANN003
            inspect.signature(webview2.offer_installation).bind(*args, **kwargs)
            bound.append(True)
            done.set()
            return "declined"

        core_main._offer_webview2_install(  # noqa: SLF001
            {}, lambda r: None, platform="win32", root=root, offer=spy, relaunch=lambda *a: True
        )
        self.assertTrue(done.wait(5))
        self.assertEqual(bound, [True])

    def test_declined_keeps_running(self) -> None:
        tmp, root = self._root(True)
        self.addCleanup(tmp.cleanup)
        finished = threading.Event()

        def offer(base, library, relaunch):  # noqa: ANN001
            finished.set()
            return "declined"

        core_main._offer_webview2_install(  # noqa: SLF001
            {}, lambda r: self.fail("no shutdown"), platform="win32", root=root, offer=offer, relaunch=lambda *a: self.fail("no relaunch")
        )
        self.assertTrue(finished.wait(5))


if __name__ == "__main__":
    unittest.main()
