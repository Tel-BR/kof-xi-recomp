# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
# Additional terms under GPLv3 section 7 apply: see NOTICE.
"""The launcher window (tkinter + Pillow). Windows is the target platform.

Run from the repo root:  python -m tools.launcher   (or run_launcher.bat)

The window is one Canvas that shows a frame drawn with Pillow (tools/launcher/ui). The screens, the disc and the
motion are plain Python in that package; this file only connects them to tkinter: events, the clock, the file
picker and the worker thread of the ISO check.
"""

import argparse
import math
import queue
import sys
import threading
import time
from pathlib import Path
from typing import Optional

from . import controls
from .iso_check import IsoResult, IsoStatus, check_iso
from .runtime import locate_runtime
from .state import LauncherState

FRAME_MS = 15
DISC_TEXTURE = 512   # pixels across the disc texture; the plane transform scales it to the screen
SCROLL_STEP = 48


def parse_args(argv):
    parser = argparse.ArgumentParser(prog="launcher", description="KOF XI launcher: keyboard settings and start.")
    parser.add_argument("--runtime-dir", type=Path, help="folder with ps2EntryRunner.exe and its game.ini")
    parser.add_argument("--keep-open", action="store_true", help="do not close the launcher after starting the game")
    return parser.parse_args(argv)


def missing_dependency() -> str:
    """The launcher draws with Pillow (and its tkinter bridge). Returns what to tell the player when it is not there."""
    try:
        import PIL.Image  # noqa: F401
        import PIL.ImageTk  # noqa: F401
    except ImportError:
        return "The launcher needs the Pillow package. Install it with:  python -m pip install pillow"
    return ""


def reduced_motion() -> bool:
    """Windows 'Show animations in Windows' switched off means the player asked for less motion."""
    try:
        import ctypes
        enabled = ctypes.c_int(1)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)  # SPI_GETCLIENTAREAANIMATION
        return not enabled.value
    except Exception:
        return False


class LauncherApp:
    def __init__(self, root, state: LauncherState):
        import tkinter as tk
        from PIL import ImageTk

        from .music import launcher_loop
        from .ui.disc import DiscArt
        from .ui.motion import BootMotion, DiscMotion
        from .ui.scene import Scene
        from .ui.screens import UiView

        self.tk, self.ImageTk, self.BootMotion = tk, ImageTk, BootMotion
        self.root, self.state = root, state
        self.ui = UiView()
        self.scene = Scene(None, threaded=True)
        self.motion = DiscMotion(reduced=reduced_motion())
        self.reduced = self.motion.reduced
        self.boot_motion = None
        self.showing_settings = False
        self.pressed: Optional[str] = None
        self.last_view = state.view
        self.results: "queue.Queue" = queue.Queue()
        self.photo = None
        self.image = None  # the last frame as a Pillow image (for tests and screenshots)
        self.size = (0, 0)
        self.start = self.last = time.perf_counter()
        self.last_poll = 0.0

        self.canvas = tk.Canvas(root, highlightthickness=0, bg="#080808", cursor="arrow")
        self.canvas.pack(fill="both", expand=True)
        self.image_item = self.canvas.create_image(0, 0, anchor="nw")
        self.canvas.bind("<Configure>", self.on_configure)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<B1-Motion>", self.on_motion)
        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Leave>", lambda e: self.set_hover(None))
        self.canvas.bind("<MouseWheel>", self.on_wheel)
        root.bind("<KeyPress>", self.on_key)
        root.protocol("WM_DELETE_WINDOW", self.close)

        # the disc and the music are slow to build: do it while the window is already up
        def warm():
            art = DiscArt(px=DISC_TEXTURE)
            art.flat(0.0)
            self.scene.art = art
            launcher_loop()
        threading.Thread(target=warm, daemon=True).start()
        self.root.after(FRAME_MS, self.tick)

    # -- geometry ---------------------------------------------------------------------------

    def metrics(self):
        from .ui.layout import Metrics
        return Metrics(max(self.canvas.winfo_width(), 2), max(self.canvas.winfo_height(), 2))

    def hit_at(self, x, y):
        frame = self.scene.frame
        if frame is None:
            return None
        for hit in reversed(frame.hits):
            r = hit.rect
            if r[0] <= x < r[2] and r[1] <= y < r[3]:
                return hit
        return None

    # -- events ---------------------------------------------------------------------------------

    def on_configure(self, event):
        self.size = (event.width, event.height)

    def set_hover(self, id):
        self.ui.hover = id

    def on_motion(self, event):
        self.ui.pointer = (event.x, event.y)
        if self.motion.dragging:
            self.motion.drag_to(event.x, event.y)
            return
        hit = self.hit_at(event.x, event.y)
        self.set_hover(hit.id if hit else None)
        cursor = "hand2" if hit and hit.enabled else "arrow"
        if hit is None and self.state.view == "home" and self.scene.disc_hit(event.x, event.y):
            cursor = "fleur"
        self.canvas.config(cursor=cursor)

    def on_press(self, event):
        self.root.focus_set()
        hit = self.hit_at(event.x, event.y)
        self.pressed = hit.id if hit and hit.enabled else None
        if hit is None and self.state.view == "home" and self.scene.disc_hit(event.x, event.y):
            self.motion.begin_drag(event.x, event.y)

    def on_release(self, event):
        if self.motion.dragging:
            self.motion.end_drag()
        hit = self.hit_at(event.x, event.y)
        if hit is not None and hit.enabled and hit.id == self.pressed:
            self.ui.focus = None
            self.activate(hit.id)
        self.pressed = None

    def on_wheel(self, event):
        frame = self.scene.frame
        if frame is not None and frame.viewport is not None:
            self.ui.scroll = min(max(0.0, self.ui.scroll - (event.delta / 120.0) * SCROLL_STEP), frame.max_scroll)

    def on_key(self, event):
        state, ui = self.state, self.ui
        if state.capture is not None:
            if event.keysym == "Escape":
                state.cancel_capture()
            else:
                state.press(controls.glfw_from_windows_key(event.keycode, event.keysym))
            return "break"
        keysym = event.keysym
        if keysym in ("Tab", "ISO_Left_Tab"):
            self.move_focus(-1 if keysym == "ISO_Left_Tab" or (event.state & 0x1) else 1)
        elif keysym in ("Return", "KP_Enter", "space"):
            if ui.focus:
                self.activate(ui.focus)
        elif keysym == "Escape":
            if state.view in ("options", "controls"):
                self.activate("back" if state.view == "controls" else "exit")
        elif keysym == "BackSpace":
            if state.view == "controls" and ui.focus and ui.focus.startswith("key:") and ui.focus.endswith(":1"):
                state.clear_secondary(ui.focus.split(":")[1])
        return "break"

    def move_focus(self, step):
        frame = self.scene.frame
        if frame is None:
            return
        enabled = {h.id for h in frame.hits if h.enabled or h.rect == (0, 0, 0, 0) and h.id in frame.content_hits}
        order = [i for i in frame.order if i in enabled or i in frame.content_hits]
        if not order:
            return
        if self.ui.focus in order:
            index = (order.index(self.ui.focus) + step) % len(order)
        else:
            index = 0 if step > 0 else len(order) - 1
        self.ui.focus = order[index]
        self.reveal(self.ui.focus)

    def reveal(self, id):
        """Scroll so the focused control of a scrolling screen is visible."""
        frame = self.scene.frame
        if frame is None or frame.viewport is None or id not in frame.content_hits:
            return
        top, bottom = frame.content_hits[id][1], frame.content_hits[id][3]
        view = frame.viewport[3] - frame.viewport[1]
        if top < self.ui.scroll:
            self.ui.scroll = max(0.0, top - 12)
        elif bottom > self.ui.scroll + view:
            self.ui.scroll = bottom - view + 12

    # -- actions ----------------------------------------------------------------------------------

    def activate(self, id):
        state = self.state
        if id == "play":
            state.start_boot()
        elif id == "options":
            state.open_options()
        elif id == "controls_open":
            state.open_controls()
        elif id in ("exit", "back"):
            state.go_back()
        elif id == "save":
            state.save()
        elif id == "restore":
            state.restore_defaults()
        elif id == "show_logs":
            self.ui.show_logs = not self.ui.show_logs
        elif id == "iso":
            self.choose_iso()
        elif id == "music":
            state.music.set_enabled(not state.music.enabled)
            if state.music.error:
                state.say(state.music.error, True)
        elif id == "boot_button":
            if state.boot is not None and state.boot.state == "running":
                state.cancel_boot()
            else:
                state.leave_boot()
        elif id.startswith("key:"):
            _, key, slot = id.split(":")
            state.begin_capture(key, int(slot))
            self.root.focus_set()

    def choose_iso(self):
        from tkinter import filedialog
        chosen = filedialog.askopenfilename(title="Select the original game ISO",
                                            filetypes=[("PS2 disc image", "*.iso"), ("All files", "*.*")])
        if not chosen:
            return
        path = Path(chosen)
        serial = self.state.begin_iso_check(path)

        def work():
            try:
                result = check_iso(path, cancelled=lambda: serial != self.state.iso_serial)
            except Exception as exc:  # never leave the status stuck on CHECKING
                result = IsoResult(IsoStatus.INVALID, f"check failed: {exc}")
            self.results.put((serial, result))
        threading.Thread(target=work, daemon=True).start()

    def close(self):
        if self.state.boot is not None and self.state.boot.state == "running":
            self.state.boot.cancel()  # still starting: stop the runner; a ready game is left running
        self.scene.close()
        self.state.music.set_enabled(False)  # the game keeps running; only the launcher music stops
        self.root.destroy()

    # -- the frame loop ---------------------------------------------------------------------------

    def after_view_change(self):
        state, ui = self.state, self.ui
        if state.view != self.last_view:
            ui.scroll = 0.0
            ui.hover = None
            self.last_view = state.view
        if state.focus_request is not None:
            ui.focus = {"configure_controls": "controls_open", "options_button": "options", "play": "play"}.get(state.focus_request)
            state.focus_request = None
        want = state.view in ("options", "controls")
        if want != self.showing_settings:
            self.showing_settings = want
            self.motion.set_settings(want, time.perf_counter() - self.start)

    def tick(self):
        from tkinter import TclError
        try:
            self.frame_step()
        finally:
            try:
                if self.root.winfo_exists():
                    self.root.after(FRAME_MS, self.tick)
            except TclError:
                pass  # the window was closed during this frame

    def frame_step(self):
        state, ui = self.state, self.ui
        now = time.perf_counter()
        dt, self.last = min(now - self.last, 0.1), now
        clock = now - self.start
        while True:
            try:
                serial, result = self.results.get_nowait()
            except queue.Empty:
                break
            state.finish_iso_check(serial, result)
        self.after_view_change()
        if state.view == "boot":
            if now - self.last_poll > 0.1:
                self.last_poll = now
                state.poll_boot()
                if state.should_close:
                    self.close()
                    return
            session = state.boot
            if session is not None:
                percent = 100 if session.state == "ready" else session.progress.percent
                if self.boot_motion is not None:
                    self.boot_motion.set_progress(percent)
                ui.progress_shown += (percent - ui.progress_shown) * (1 - math.exp(-dt / 0.09))
        if state.view == "boot" and self.boot_motion is None and state.boot is not None:
            self.boot_motion = self.start_boot_motion()
        elif state.view != "boot":
            self.boot_motion = None
            ui.progress_shown = 0.0
        if self.boot_motion is not None:
            self.boot_motion.advance(dt)
        self.motion.advance(dt, clock)
        if self.root.state() == "iconic" or self.canvas.winfo_width() < 4:
            return
        m = self.metrics()
        image = self.scene.render_timed(m, state, ui, self.motion, self.boot_motion, clock)
        self.image = image
        self.photo = self.ImageTk.PhotoImage(image)
        self.canvas.itemconfig(self.image_item, image=self.photo)

    def start_boot_motion(self):
        """Continue the Home disc: the startup disc starts from its current position, width, tilt and spin."""
        from .ui.motion import FACE_SHARE
        m = self.metrics()
        sx, sy, sw, sh = m.stage
        fx, fy, fw, fh = m.field
        cx, cy, width = self.motion.scene_state()
        pitch, yaw, spin = self.motion.pose()
        initial = dict(x=(fx + cx * fw - sx) / sw, y=(fy + cy * fh - sy) / sh, width=FACE_SHARE * width * fw / sw,
                       pitch=pitch, yaw=yaw)
        return self.BootMotion(initial, start_angle=spin, reduced=self.reduced)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    problem = missing_dependency()
    if problem:
        print(problem, file=sys.stderr)
        return 2

    import tkinter as tk

    launcher_dir = Path(__file__).resolve().parent
    found = locate_runtime(launcher_dir, args.runtime_dir)
    state = LauncherState(found.layout, found.error, args.keep_open)

    root = tk.Tk()
    root.title("KOF XI - Launcher")
    from .ui.layout import MIN_HEIGHT, MIN_WIDTH
    root.minsize(MIN_WIDTH, MIN_HEIGHT)
    width = min(1280, root.winfo_screenwidth() - 60)
    height = min(840, root.winfo_screenheight() - 100)
    root.geometry(f"{max(width, MIN_WIDTH)}x{max(height, MIN_HEIGHT)}+{max(0, (root.winfo_screenwidth() - width) // 2)}+{max(0, (root.winfo_screenheight() - height) // 3)}")
    root.configure(bg="#080808")
    LauncherApp(root, state)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
