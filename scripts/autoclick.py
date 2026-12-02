#!/usr/bin/env python3
"""Autoclicker — clicks only while a key combination is held.

Watches a keyboard device (default: kanata's virtual output) without
grabbing it, so typing is unaffected. While every key in the trigger
combo is down, a virtual mouse on /dev/uinput presses the chosen button
at a fixed rate. Releasing any trigger key stops it immediately.

Note: the trigger is read from the kanata output, so keys kanata remaps
(e.g. ralt -> symbol layer) never appear and cannot be used.

Works on X11 and Wayland. Needs read access to /dev/input (input group)
and write access to /dev/uinput.

Usage:
    python3 autoclick.py                         # leftctrl+leftalt, 20 cps
    python3 autoclick.py --trigger f9 --cps 50
    python3 autoclick.py --trigger leftmeta+leftshift --button right
    python3 autoclick.py --device /dev/input/eventN
    python3 autoclick.py --list                  # list input devices
"""

from __future__ import annotations

import argparse
import select
import sys
import time
from typing import Optional, Sequence

from evdev import InputDevice, UInput, ecodes, list_devices

BUTTONS = {
    "left": ecodes.BTN_LEFT,
    "right": ecodes.BTN_RIGHT,
    "middle": ecodes.BTN_MIDDLE,
}


def iter_devices():
    for path in list_devices():
        try:
            yield InputDevice(path)
        except (FileNotFoundError, PermissionError, OSError):
            continue


def find_device(hint: str) -> Optional[InputDevice]:
    if hint.startswith("/"):
        try:
            return InputDevice(hint)
        except (FileNotFoundError, PermissionError, OSError):
            return None
    for dev in iter_devices():
        name = dev.name.lower()
        if "autoclick" in name:
            continue
        if hint.lower() in name:
            return dev
    return None


def wait_for_device(hint: str) -> InputDevice:
    warned = False
    while True:
        dev = find_device(hint)
        if dev is not None:
            return dev
        if not warned:
            print(f"autoclick: waiting for device matching {hint!r}...", flush=True)
            warned = True
        time.sleep(1.0)


def parse_trigger(spec: str) -> frozenset[int]:
    codes = set()
    for part in spec.split("+"):
        name = part.strip().upper()
        if not name:
            continue
        if not name.startswith("KEY_"):
            name = "KEY_" + name
        code = getattr(ecodes, name, None)
        if not isinstance(code, int):
            raise SystemExit(f"autoclick: unknown key {part!r} in trigger {spec!r}")
        codes.add(code)
    if not codes:
        raise SystemExit("autoclick: empty trigger")
    return frozenset(codes)


def make_mouse(button: int) -> UInput:
    # REL_X/REL_Y make libinput classify this as a pointer device.
    caps: dict[int, Sequence[int]] = {
        ecodes.EV_KEY: [button],
        ecodes.EV_REL: [ecodes.REL_X, ecodes.REL_Y],
    }
    return UInput(caps, name="autoclick-virt-mouse")


def run(dev: InputDevice, trigger: frozenset[int], mouse: UInput,
        button: int, interval: float, verbose: bool) -> None:
    held: set[int] = set(dev.active_keys()) & trigger
    active = trigger <= held
    next_click = 0.0
    button_down = False
    half = interval / 2

    def set_button(down: bool) -> None:
        nonlocal button_down
        mouse.write(ecodes.EV_KEY, button, 1 if down else 0)
        mouse.syn()
        button_down = down

    try:
        while True:
            if active:
                now = time.monotonic()
                if now >= next_click:
                    set_button(True)
                    time.sleep(min(half, 0.005))
                    set_button(False)
                    next_click = now + interval
                timeout = max(0.0, next_click - time.monotonic())
            else:
                timeout = None

            ready, _, _ = select.select([dev.fd], [], [], timeout)
            if not ready:
                continue

            for event in dev.read():
                if event.type != ecodes.EV_KEY or event.code not in trigger:
                    continue
                if event.value == 1:
                    held.add(event.code)
                elif event.value == 0:
                    held.discard(event.code)
                now_active = trigger <= held
                if now_active and not active:
                    next_click = 0.0
                    if verbose:
                        print("autoclick: start", flush=True)
                elif active and not now_active and verbose:
                    print("autoclick: stop", flush=True)
                active = now_active
    finally:
        if button_down:
            set_button(False)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trigger", default="leftctrl+leftalt",
                    help="'+'-joined evdev key names, KEY_ prefix optional "
                         "(default: leftctrl+leftalt)")
    ap.add_argument("--cps", type=float, default=20.0,
                    help="clicks per second (default: 20)")
    ap.add_argument("--button", choices=BUTTONS, default="left")
    ap.add_argument("--device", default="kanata",
                    help="input device path or name substring (default: kanata)")
    ap.add_argument("--list", action="store_true", help="list input devices and exit")
    ap.add_argument("--verbose", "-v", action="store_true")
    args = ap.parse_args()

    if args.list:
        for dev in iter_devices():
            print(f"{dev.path:<20} {dev.name}")
        return

    if args.cps <= 0:
        raise SystemExit("autoclick: --cps must be positive")

    trigger = parse_trigger(args.trigger)
    button = BUTTONS[args.button]
    interval = 1.0 / args.cps
    mouse = make_mouse(button)

    try:
        while True:
            dev = wait_for_device(args.device)
            print(f"autoclick: {args.trigger} -> {args.button} click @ {args.cps:g} cps "
                  f"(device {dev.path}, {dev.name})", flush=True)
            try:
                run(dev, trigger, mouse, button, interval, args.verbose)
            except OSError as e:
                # Device vanished (e.g. kanata restarted); wait for it to return.
                print(f"autoclick: device lost ({e}); retrying", flush=True)
                time.sleep(1.0)
            finally:
                dev.close()
    except KeyboardInterrupt:
        pass
    finally:
        mouse.close()


if __name__ == "__main__":
    sys.exit(main())
