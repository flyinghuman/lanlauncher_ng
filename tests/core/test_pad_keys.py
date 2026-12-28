"""LLNG-523: keys from a game controller (Linux)."""

from __future__ import annotations

import os
import tempfile
import time
import unittest

from src.core.platform.linux import pad_keys as P


def event(kind: int, number: int, value: int) -> bytes:
    return P.JS_EVENT.pack(0, value, kind, number)


class PadStateTests(unittest.TestCase):
    def test_buttons_stick_and_hat_become_keys(self) -> None:
        state = P.PadState()
        self.assertEqual(state.update(event(P.JS_BUTTON, 0, 1)), ({"space"}, set()))
        self.assertEqual(state.update(event(P.JS_AXIS, 0, -30000)), ({"left"}, set()))
        self.assertEqual(state.update(event(P.JS_AXIS, 0, -20000)), (set(), set()), "still left")
        self.assertEqual(state.update(event(P.JS_AXIS, 0, 5000)), (set(), {"left"}), "inside the dead zone")
        self.assertEqual(state.update(event(P.JS_AXIS, 7, 32767)), ({"down"}, set()))
        self.assertEqual(state.held(), {"space", "down"})
        self.assertEqual(state.update(event(P.JS_BUTTON, 0, 0)), (set(), {"space"}))
        # The initial state events of the device count like real ones; unknown buttons and axes are ignored.
        self.assertEqual(state.update(event(P.JS_BUTTON | P.JS_INIT, 1, 1)), ({"esc"}, set()))
        self.assertEqual(state.update(event(P.JS_BUTTON, 40, 1)), (set(), set()))
        self.assertEqual(state.update(event(P.JS_AXIS, 3, 30000)), (set(), set()))

    def test_all_mapped_keys_exist_and_the_structs_have_the_kernel_sizes(self) -> None:
        names = set(P.BUTTON_KEYS.values()) | {name for pair in P.AXIS_KEYS.values() for name in pair}
        self.assertLessEqual(names, set(P.KEY))
        self.assertEqual(P.JS_EVENT.size, 8)
        self.assertEqual(P.UINPUT_SETUP.size, 92)  # struct uinput_setup
        self.assertEqual(P.INPUT_EVENT.size, 24)  # struct input_event on 64-bit Linux


class FakeKeyboard:
    def __init__(self) -> None:
        self.log: list[tuple[str, str]] = []
        self.closed = False

    def press(self, name: str) -> None:
        self.log.append(("down", name))

    def release(self, name: str) -> None:
        self.log.append(("up", name))

    def close(self) -> None:
        self.closed = True


class PadKeysTests(unittest.TestCase):
    def wait(self, condition) -> None:
        end = time.monotonic() + 3
        while time.monotonic() < end and not condition():
            time.sleep(0.02)
        self.assertTrue(condition())

    def test_runs_only_while_enabled_and_a_game_runs_and_releases_the_keys_at_the_end(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "js0")
            os.mkfifo(path)
            keyboard = FakeKeyboard()
            flags = {"on": True, "game": False}
            keys = P.PadKeys(enabled=lambda: flags["on"], game_running=lambda: flags["game"],
                             device_paths=lambda: [path], keyboard=lambda: keyboard)
            keys.tick()
            self.assertFalse(keys.active, "no game, no keys")
            flags["game"] = True
            writer_fd = [None]

            def start():
                keys.tick()
                self.wait(lambda: keys.active)
            # The reader opens the pipe non-blocking; a writer must exist for the events to arrive.
            writer_fd[0] = os.open(path, os.O_RDWR)
            start()
            os.write(writer_fd[0], event(P.JS_BUTTON, 0, 1) + event(P.JS_AXIS, 0, 30000))
            self.wait(lambda: len(keyboard.log) == 2)
            self.assertEqual(keyboard.log, [("down", "space"), ("down", "right")])
            flags["on"] = False  # switched off: stop and let go of what is held
            keys.tick()
            self.wait(lambda: not keys.active)
            self.assertEqual(sorted(keyboard.log[2:]), [("up", "right"), ("up", "space")])
            self.assertTrue(keyboard.closed)
            os.close(writer_fd[0])

    def test_without_a_pad_or_without_access_it_gives_up_until_the_next_game(self) -> None:
        flags = {"game": True}
        keys = P.PadKeys(enabled=lambda: True, game_running=lambda: flags["game"], device_paths=lambda: [])
        keys.tick()
        self.wait(lambda: keys.failed == "no_pad" and not keys.active)
        keys.tick()
        self.assertFalse(keys.active, "no retry loop while the same game runs")
        flags["game"] = False
        keys.tick()
        self.assertEqual(keys.failed, "")

        def denied():
            raise PermissionError("uinput")
        keys = P.PadKeys(enabled=lambda: True, game_running=lambda: True, device_paths=lambda: ["/dev/null"], keyboard=denied)
        keys.tick()
        self.wait(lambda: keys.failed == "no_access")


if __name__ == "__main__":
    unittest.main()
