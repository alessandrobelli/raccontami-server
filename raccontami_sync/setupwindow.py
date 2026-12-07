"""The installer's setup window as a real window: the same steps, "Now" box, honest bar and status bar as
the console one (console95.py), drawn with tkinter in Windows' own frame, with no console behind it.

It is a console95.Screen: the steps tell it what happens in the same way (begin, feed, end) and it reads
their output with the same rules, so the two windows never disagree. What changes:
  - Stop (or the window's ×) asks, then ends the running step and everything it started;
  - a failure stays in the window, with the step's last lines and the log, until it is closed;
  - the steps start without a console of their own (CREATE_NO_WINDOW), so no black window flashes.

The window runs on a thread of its own and only reads the state, under its lock, eight times a second.
When tkinter cannot open a window (no desktop), it says so in .ui_error and the steps run on, plain.

  python -m raccontami_sync.setupwindow --demo [--fail]   (fake steps, nothing is installed)
"""

from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

from . import console95, tk95
from .console95 import STOPPED, failure_text, lit_blocks, progress_text, status_pieces, step_lines, step_view

TICK = 125          # ms between redraws
BLOCK, GAP = 8, 2   # progress blocks, in pixels at 100 %
ROWS = 10           # step lines at most: with every language a fresh install has 27 steps
LABEL = 64          # characters of a step's name before it is cut


def cut(text: str, width: int = LABEL) -> str:
    return text if len(text) <= width else text[:width - 1].rstrip() + "…"
# what the window keeps of tkinter: let go on the window's own thread (tk95.release)
WIDGETS = ("root", "look", "rows", "now", "detail", "bar", "left", "right", "text", "stop", "close_button",
           "log_button", "panels", "under")


class Window(console95.Screen):
    def __init__(self, info, labels, log_path, out=None, linger: float = 3.0):
        super().__init__(info, labels, log_path, fancy=False, out=out)
        self.child_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        self.echo = False  # the window shows them; the log keeps them
        self.linger = linger
        self.phase = "run"      # run, done, fail, stopped: what the window shows at its foot
        self.message = ""       # the failure, in words
        self.thread_ui: threading.Thread | None = None
        self.ready = threading.Event()
        self.closed = threading.Event()  # the window is gone (closed by the reader, or by close())
        self.quit = threading.Event()
        self.ui_error: Exception | None = None
        self.asking = False

    # ---- the steps' side (main thread)
    def __enter__(self) -> Window:
        super().__enter__()
        self.thread_ui = threading.Thread(target=self._ui, name="setup-window", daemon=True)
        self.thread_ui.start()
        self.ready.wait(15)
        return self

    @property
    def shown(self) -> bool:
        return self.ready.is_set() and self.ui_error is None and not self.closed.is_set()

    def failed(self, label: str) -> None:
        text = failure_text(label, self.last_lines(), self.state.log_path)
        with self.lock:  # the window has little room: the step's name cut, its last lines whole
            self.phase, self.message = "fail", failure_text(cut(label), self.last_lines(), self.state.log_path)
        if self.shown:
            self.closed.wait()  # until the reader has read it and closes the window
        self.close()
        self._say("\n" + text)

    def stopped(self) -> None:
        with self.lock:
            if 0 <= self.state.current < len(self.state.status) and self.state.status[self.state.current] == "run":
                self.state.status[self.state.current] = "stop"
            self.phase = "stopped"
        self._log("-- stopped")
        self.close()
        self._say("\n" + STOPPED)

    def finish(self, linger: float | None = None) -> None:
        super().finish(linger=0)
        with self.lock:
            self.phase = "done"
        if self.shown:
            self.closed.wait(self.linger if linger is None else linger)

    def close(self) -> None:
        self.quit.set()
        if self.thread_ui is not None and self.thread_ui is not threading.current_thread():
            self.thread_ui.join(timeout=5)
        super().close()

    # ---- the window's side (its own thread)
    def _ui(self) -> None:
        try:
            import tkinter as tk

            tk95.sharp()
            root = tk.Tk()
        except Exception as e:  # noqa: BLE001  no desktop, no tkinter: the steps go on without a window
            self.ui_error = e
            self.ready.set()
            self.closed.set()
            return
        try:
            self._build(root)
            self.ready.set()
            root.after(0, self._tick)
            root.mainloop()
        except Exception as e:  # noqa: BLE001  a broken window must not stop the install
            self.ui_error = e
            self._log(f"(the setup window failed: {type(e).__name__}: {e})")
        finally:
            tk95.release(root, self, WIDGETS)
            del root
            self.ready.set()
            self.closed.set()

    def _build(self, root) -> None:
        import tkinter as tk

        self.root = root
        look = self.look = tk95.Look(root)
        c, px = tk95.C, look.px
        root.title(console95.TITLE)
        root.configure(bg=c["face"])
        root.resizable(False, False)
        tk95.icon(root)
        root.protocol("WM_DELETE_WINDOW", self._ask_stop)
        root.bind("<Escape>", lambda e: self._ask_stop())

        body = tk.Frame(root, bg=c["face"], padx=px(14), pady=px(12))
        body.pack(fill="both", expand=True)
        for line in self.state.info:
            tk95.label(body, look, line, fg=c["ink"]).pack(anchor="w")
        tk.Frame(body, bg=c["face"], height=px(8)).pack()

        steps = tk.Frame(body, bg=c["face"])
        steps.pack(fill="x")
        steps.columnconfigure(1, weight=1)
        self.rows = []
        for i in range(min(len(self.state.steps), ROWS)):
            mark = tk95.label(steps, look, " ", bold=True, width=2)
            name = tk95.label(steps, look, "")
            right = tk95.label(steps, look, "", fg=c["muted"], anchor="e")
            mark.grid(row=i, column=0, sticky="w")
            name.grid(row=i, column=1, sticky="w", padx=(px(2), px(12)))
            right.grid(row=i, column=2, sticky="e")
            self.rows.append((mark, name, right, {}))

        tk.Frame(body, bg=c["face"], height=px(10)).pack()
        self.now = tk95.group(body, look, "Now")
        self.now.pack(fill="x")
        self.detail = tk95.label(self.now, look, "Starting", width=72)
        self.detail.pack(anchor="w", fill="x")
        width = px(560)
        self.bar = tk.Canvas(self.now, height=px(20), width=width, bg=c["face"], relief="sunken", bd=2,
                             highlightthickness=0)
        self.bar.pack(fill="x", pady=(px(6), px(4)))
        under = self.under = tk.Frame(self.now, bg=c["face"])
        under.pack(fill="x")
        self.left = tk95.label(under, look, "")
        self.left.pack(side="left")
        self.right = tk95.label(under, look, "", anchor="e")
        self.right.pack(side="right")
        # a failure: the step's last lines, selectable and copyable
        self.text = tk.Text(self.now, height=8, width=72, font=look.font, wrap="word", relief="sunken", bd=2,
                            bg=c["light"], fg=c["ink"], selectbackground=c["navy"], selectforeground=c["light"],
                            highlightthickness=0)

        buttons = tk.Frame(body, bg=c["face"])
        buttons.pack(fill="x", pady=(px(10), 0))
        self.stop = tk95.button(buttons, look, "Stop", self._ask_stop)
        self.stop.pack(side="right")
        self.close_button = tk95.button(buttons, look, "Close", self._close_window)
        self.log_button = tk95.button(buttons, look, "Open the log", self._open_log, width=14)

        foot = tk.Frame(root, bg=c["face"], padx=px(2), pady=px(2))
        foot.pack(fill="x", side="bottom")
        self.panels = [tk95.status_panel(foot, look) for _ in range(3)]
        for i, p in enumerate(self.panels):
            p.pack(side="left", fill="x", expand=i == 2, padx=(0, px(2)))
        self.shown_phase = None
        tk95.centre(root)
        tk95.to_front(root)

    def _tick(self) -> None:
        if self.quit.is_set():
            self.root.destroy()
            return
        try:
            self._refresh(time.monotonic())
        finally:
            self.root.after(TICK, self._tick)

    def _refresh(self, now: float) -> None:
        c = tk95.C
        with self.lock:
            s = self.state
            views = []
            for kind, i in step_lines(len(s.steps), s.current, len(self.rows)):
                if kind == "step":
                    views.append((cut(s.steps[i]), *step_view(s, i, now)))
                else:
                    views.append((f"… {i} {kind}", "", "more", ""))
            detail, left, right = s.detail or "Starting", *progress_text(s, now)
            pieces = status_pieces(s, now)
            phase, message = self.phase, self.message
            units = max(1, (self.bar.winfo_width() - 4) // (self.look.px(BLOCK) + self.look.px(GAP)))
            lit = lit_blocks(s, units, now)
        for (mark, name, side, last), view in zip(self.rows, views):
            if last.get("v") == view:
                continue
            last["v"] = view
            label, glyph, how, text = view
            fg = {"done": c["ink"], "run": c["ink"], "fail": c["red"], "stop": c["red"]}.get(how, c["muted"])
            bold = how in ("run", "fail", "stop")
            mark.configure(text=glyph, fg=fg)
            name.configure(text=label, fg=fg, font=self.look.bold if bold else self.look.font)
            side.configure(text=text, fg=c["ink"] if how == "run" else c["muted"])
        self.detail.configure(text=detail)
        if phase != "fail":  # after a failure the clock under the bar stops
            self.left.configure(text=left)
            self.right.configure(text=right)
        for p, text in zip(self.panels, pieces):
            if p.cget("text") != text and phase != "fail":
                p.configure(text=text)
        self._draw_bar(units, lit)
        if phase != self.shown_phase:
            self._show_phase(phase, message)

    def _draw_bar(self, units: int, lit: set[int]) -> None:
        b, px = self.bar, self.look.px
        key = (units, frozenset(lit))
        if getattr(self, "_bar_key", None) == key:
            return
        self._bar_key = key
        b.delete("all")
        h = b.winfo_height()
        step = px(BLOCK) + px(GAP)
        for u in sorted(lit):
            x = 3 + px(GAP) + u * step
            b.create_rectangle(x, 4, x + px(BLOCK) - 1, h - 5, fill=tk95.C["navy"], width=0)

    def _show_phase(self, phase: str, message: str) -> None:
        self.shown_phase = phase
        if phase == "done":
            self.now.configure(text=" Setup is complete ")
            self.stop.pack_forget()
            self.close_button.pack(side="right")
            self.close_button.focus_set()
        elif phase == "fail":
            self.now.configure(text=" Setup stopped: a step failed ", fg=tk95.C["red"])
            self.stop.pack_forget()
            self.close_button.pack(side="right")
            self.log_button.pack(side="right", padx=(0, self.look.px(8)))
            self.bar.pack_forget()  # the step has ended: nothing moves any more
            self.under.pack_forget()
            self.text.configure(state="normal")
            self.text.delete("1.0", "end")
            self.text.insert("1.0", message)
            self.text.configure(state="disabled")  # still selectable, and Ctrl+C copies
            self.text.pack(fill="x", pady=(self.look.px(8), 0))
            self.close_button.focus_set()
            self.root.bell()
            tk95.to_front(self.root)

    def _ask_stop(self) -> None:
        if self.phase != "run":
            self._close_window()
            return
        if self.asking or self.cancelled.is_set():
            return
        from tkinter import messagebox

        self.asking = True
        try:
            sure = messagebox.askyesno(
                "Stop the setup?", "The step running now stops, with everything it started.\n\n"
                                   "What is done is kept: run the installer again to continue.",
                icon="warning", default="no", parent=self.root)
        finally:
            self.asking = False
        if sure and self.phase == "run":
            self.stop.configure(text="Stopping…", state="disabled")
            threading.Thread(target=self.cancel, daemon=True).start()  # taskkill can take a moment

    def _close_window(self) -> None:
        self.quit.set()
        self.root.destroy()

    def _open_log(self) -> None:
        try:
            os.startfile(self.state.log_path)  # noqa: S606  the reader's own log, in their text editor
        except (OSError, AttributeError):
            pass

    def _say(self, text: str) -> None:
        out = self.out
        if out is not None:
            try:
                print(text, file=out, flush=True)
            except (OSError, ValueError):
                pass


def tell(text: str) -> None:
    """A message box, for what happens before or outside the window (the console is hidden)."""
    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, console95.TITLE, 0x10)  # an error box with OK
    except Exception:  # noqa: BLE001  no desktop: the log has it
        pass


def demo(fail: bool) -> int:
    return console95.demo(fail, make=Window)


if __name__ == "__main__":
    if "--demo" in sys.argv:
        sys.exit(demo("--fail" in sys.argv))
    print(__doc__)
