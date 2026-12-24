"""Keyboard keys from a game controller, for games without controller support (LLNG-523).

Linux only and off by default (setting ``gamepad_keys``). While a library game runs, the first joystick
(`/dev/input/js*`, the joydev interface of a standard pad) is read and turned into key presses of a virtual
keyboard (`/dev/uinput`). The controller is not grabbed, so a game that does read it keeps working; only turn the
setting on for games that do not. Needs write access to /dev/uinput (the ``input`` group or a udev rule).
"""

from __future__ import annotations

import fcntl
import glob
import logging
import os
import select
import struct
import threading
from collections.abc import Callable

# linux/joystick.h: struct js_event { u32 time; s16 value; u8 type; u8 number; }
JS_EVENT = struct.Struct("<IhBB")
JS_BUTTON, JS_AXIS, JS_INIT = 0x01, 0x02, 0x80
AXIS_THRESHOLD = 16000

# linux/input-event-codes.h
KEY = {"esc": 1, "tab": 15, "q": 16, "e": 18, "r": 19, "enter": 28, "f": 33, "space": 57,
       "up": 103, "left": 105, "right": 106, "down": 108}
# Standard pad as the xpad driver reports it: A B X Y LB RB Select Start.
BUTTON_KEYS = {0: "space", 1: "esc", 2: "e", 3: "f", 4: "q", 5: "r", 6: "tab", 7: "enter"}
# Left stick and d-pad (the d-pad is a hat on axes 6 and 7).
AXIS_KEYS = {0: ("left", "right"), 1: ("up", "down"), 6: ("left", "right"), 7: ("up", "down")}

EV_SYN, EV_KEY = 0, 1
BUS_USB = 3
# ioctl numbers of uinput (_IOW('U', n, size)).
UI_SET_EVBIT, UI_SET_KEYBIT = 0x40045564, 0x40045565
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502
INPUT_EVENT = struct.Struct("llHHi")
UINPUT_SETUP = struct.Struct("HHHH80sI")


class PadState:
    """The keys a pad holds; ``update`` takes one joystick event and returns the keys that changed."""

    def __init__(self) -> None:
        self._buttons: dict[int, bool] = {}
        self._axes: dict[int, tuple[bool, bool]] = {}

    def held(self) -> set[str]:
        keys = {BUTTON_KEYS[number] for number, down in self._buttons.items() if down and number in BUTTON_KEYS}
        for number, (low, high) in self._axes.items():
            names = AXIS_KEYS[number]
            if low:
                keys.add(names[0])
            if high:
                keys.add(names[1])
        return keys

    def update(self, event: bytes) -> tuple[set[str], set[str]]:
        before = self.held()
        _time, value, kind, number = JS_EVENT.unpack(event)
        kind &= ~JS_INIT
        if kind == JS_BUTTON:
            self._buttons[number] = bool(value)
        elif kind == JS_AXIS and number in AXIS_KEYS:
            self._axes[number] = (value < -AXIS_THRESHOLD, value > AXIS_THRESHOLD)
        after = self.held()
        return after - before, before - after


class VirtualKeyboard:
    """A uinput keyboard; ``press`` and ``release`` take key names of ``KEY``."""

    def __init__(self, path: str = "/dev/uinput") -> None:
        self._fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            fcntl.ioctl(self._fd, UI_SET_EVBIT, EV_KEY)
            for code in KEY.values():
                fcntl.ioctl(self._fd, UI_SET_KEYBIT, code)
            fcntl.ioctl(self._fd, UI_DEV_SETUP, UINPUT_SETUP.pack(BUS_USB, 0x1209, 0x4C4E, 1, b"LLNG gamepad keys", 0))
            fcntl.ioctl(self._fd, UI_DEV_CREATE)
        except OSError:
            os.close(self._fd)
            raise

    def _send(self, name: str, value: int) -> None:
        os.write(self._fd, INPUT_EVENT.pack(0, 0, EV_KEY, KEY[name], value) + INPUT_EVENT.pack(0, 0, EV_SYN, 0, 0))

    def press(self, name: str) -> None:
        self._send(name, 1)

    def release(self, name: str) -> None:
        self._send(name, 0)

    def close(self) -> None:
        try:
            fcntl.ioctl(self._fd, UI_DEV_DESTROY)
        finally:
            os.close(self._fd)


class PadKeys:
    """Runs the translation while the setting is on and a game runs; ``tick`` is called by the watchdog."""

    def __init__(
        self,
        *,
        enabled: Callable[[], bool],
        game_running: Callable[[], bool],
        device_paths: Callable[[], list[str]] = lambda: sorted(glob.glob("/dev/input/js*")),
        keyboard: Callable[[], VirtualKeyboard] = VirtualKeyboard,
    ) -> None:
        self._enabled, self._game_running = enabled, game_running
        self._device_paths, self._keyboard = device_paths, keyboard
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.failed = ""

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def tick(self) -> None:
        wanted = bool(self._enabled() and self._game_running())
        if wanted and not self.active and not self.failed:
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, daemon=True, name="pad-keys")
            self._thread.start()
        elif not wanted:
            self.failed = ""  # try again at the next game
            if self.active:
                self._stop.set()

    def close(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _run(self) -> None:
        logger = logging.getLogger(__name__)
        paths = self._device_paths()
        if not paths:
            self.failed = "no_pad"
            return
        try:
            # The controller first: a keyboard made before a failing open would stay behind.
            fd = os.open(paths[0], os.O_RDONLY | os.O_NONBLOCK)
            try:
                keyboard = self._keyboard()
            except OSError:
                os.close(fd)
                raise
        except OSError as exc:
            self.failed = "no_access"
            logger.warning("pad_keys_unavailable error=%s", exc)
            return
        state = PadState()
        held: set[str] = set()
        logger.info("pad_keys_started device=%s", paths[0])
        try:
            while not self._stop.is_set():
                if not select.select([fd], [], [], 0.25)[0]:
                    continue
                try:
                    data = os.read(fd, JS_EVENT.size * 16)
                except BlockingIOError:
                    continue
                except OSError:
                    break  # the pad was unplugged
                for offset in range(0, len(data) - JS_EVENT.size + 1, JS_EVENT.size):
                    pressed, released = state.update(data[offset:offset + JS_EVENT.size])
                    for name in sorted(pressed):
                        keyboard.press(name)
                        held.add(name)
                    for name in sorted(released):
                        keyboard.release(name)
                        held.discard(name)
        finally:
            for name in held:
                try:
                    keyboard.release(name)
                except OSError:
                    pass
            os.close(fd)
            keyboard.close()
            logger.info("pad_keys_stopped")
