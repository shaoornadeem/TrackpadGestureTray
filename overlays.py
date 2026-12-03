"""
overlays.py - Click-through Visual Feedback Overlays for TrackpadGestureTray.
Provides:
1. Footprint Preview: Semi-transparent layered rectangle previewing snap bounds.
2. Cursor Snap Tooltip: Compact badge at pointer indicating target snap zone.
3. Action HUD Toast: Non-activating floating confirmation banner when actions trigger.
"""

import os
import sys
import time
import threading
import queue
import ctypes
from typing import Optional, Tuple

import tkinter as tk
from tkinter import ttk

user32 = ctypes.windll.user32
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_NOACTIVATE = 0x08000000
WS_EX_TOOLWINDOW = 0x00000080


def make_window_clickthrough(hwnd: int):
    """Applies Win32 extended styles for click-through and non-activating window."""
    if not hwnd:
        return
    targets = [hwnd]
    root = user32.GetAncestor(hwnd, 2)  # GA_ROOT
    if root and root not in targets:
        targets.append(root)

    for h in targets:
        try:
            if user32.IsWindow(h):
                ex_style = user32.GetWindowLongW(h, GWL_EXSTYLE)
                user32.SetWindowLongW(
                    h,
                    GWL_EXSTYLE,
                    ex_style | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW
                )
        except Exception as e:
            print(f"[Overlays] Error making window click-through: {e}")


class OverlayManager:
    """
    Manages all UI visual overlays in a dedicated background UI thread.
    Thread-safe commands can be dispatched from any thread.
    """

    def __init__(self, config_manager=None, root=None):
        self.config = config_manager
        self._cmd_queue: queue.Queue = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._running = False

        # GUI elements
        self._root: Optional[tk.Tk] = root
        self._footprint_win: Optional[tk.Toplevel] = None
        self._tooltip_win: Optional[tk.Toplevel] = None
        self._tooltip_label: Optional[tk.Label] = None
        self._toast_win: Optional[tk.Toplevel] = None
        self._toast_label: Optional[tk.Label] = None
        self._toast_timer_id = None

        self.start()

    def start(self):
        """Starts overlay system."""
        if self._running:
            return
        self._running = True
        if self._root:
            self._create_footprint_window()
            self._create_tooltip_window()
            self._create_toast_window()
            self._root.after(16, self._poll_queue)
        else:
            self._thread = threading.Thread(target=self._run_ui_loop, name="OverlayUIThread", daemon=True)
            self._thread.start()

    def stop(self):
        """Stops overlay system."""
        self._running = False
        self._cmd_queue.put(("quit", None))
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.5)

    # --- Thread-Safe Public API ---

    def show_footprint(self, x: int, y: int, w: int, h: int, zone_name: Optional[str] = None):
        """Displays translucent snap footprint and cursor tooltip."""
        if self._running:
            self._cmd_queue.put(("show_footprint", (x, y, w, h, zone_name)))

    def hide_footprint(self):
        """Hides snap footprint and cursor tooltip."""
        if self._running:
            self._cmd_queue.put(("hide_footprint", None))

    def show_toast(self, message: str, duration_ms: Optional[int] = None):
        """Displays action HUD toast banner."""
        if self._running:
            dur = duration_ms
            if dur is None and self.config:
                dur = self.config.get("toast_duration_ms", 1400)
            self._cmd_queue.put(("show_toast", (message, dur or 1400)))

    # --- Internal UI Loop (Runs on dedicated OverlayUIThread) ---

    def _run_ui_loop(self):
        try:
            self._root = tk.Tk()
            self._root.withdraw()  # Root remains hidden

            self._create_footprint_window()
            self._create_tooltip_window()
            self._create_toast_window()

            # Schedule periodic queue polling
            self._root.after(16, self._poll_queue)
            self._root.mainloop()
        except Exception as e:
            print(f"[Overlays] UI loop terminated: {e}")

    def _create_footprint_window(self):
        self._footprint_win = tk.Toplevel(self._root)
        self._footprint_win.overrideredirect(True)
        self._footprint_win.wm_attributes("-topmost", True)
        self._footprint_win.wm_attributes("-alpha", 0.42)
        self._footprint_win.config(bg="#38bdf8")
        self._footprint_win.withdraw()

        # Canvas with rounded look / internal border
        self._footprint_canvas = tk.Canvas(
            self._footprint_win,
            bg="#38bdf8",
            highlightthickness=2,
            highlightbackground="#0284c7"
        )
        self._footprint_canvas.pack(fill="both", expand=True)

        self._footprint_win.update_idletasks()
        hwnd = self._footprint_win.winfo_id()
        parent_hwnd = user32.GetParent(hwnd) or hwnd
        make_window_clickthrough(parent_hwnd)

    def _create_tooltip_window(self):
        self._tooltip_win = tk.Toplevel(self._root)
        self._tooltip_win.overrideredirect(True)
        self._tooltip_win.wm_attributes("-topmost", True)
        self._tooltip_win.wm_attributes("-alpha", 0.90)
        self._tooltip_win.config(bg="#0f172a")
        self._tooltip_win.withdraw()

        frame = tk.Frame(self._tooltip_win, bg="#0f172a", highlightthickness=1, highlightbackground="#38bdf8")
        frame.pack(fill="both", expand=True)

        self._tooltip_label = tk.Label(
            frame,
            text="",
            font=("Segoe UI", 10, "bold"),
            fg="#f8fafc",
            bg="#0f172a",
            padx=8,
            pady=4
        )
        self._tooltip_label.pack()

        self._tooltip_win.update_idletasks()
        hwnd = self._tooltip_win.winfo_id()
        parent_hwnd = user32.GetParent(hwnd) or hwnd
        make_window_clickthrough(parent_hwnd)

    def _create_toast_window(self):
        self._toast_win = tk.Toplevel(self._root)
        self._toast_win.overrideredirect(True)
        self._toast_win.wm_attributes("-topmost", True)
        self._toast_win.wm_attributes("-alpha", 0.94)
        self._toast_win.config(bg="#0f172a")
        self._toast_win.withdraw()

        self._toast_frame = tk.Frame(
            self._toast_win,
            bg="#0f172a",
            highlightthickness=1,
            highlightbackground="#3b82f6"
        )
        self._toast_frame.pack(fill="both", expand=True)

        self._toast_label = tk.Label(
            self._toast_frame,
            text="",
            font=("Segoe UI", 12, "bold"),
            fg="#f1f5f9",
            bg="#0f172a",
            padx=16,
            pady=8
        )
        self._toast_label.pack()

        self._toast_win.update_idletasks()
        hwnd = self._toast_win.winfo_id()
        parent_hwnd = user32.GetParent(hwnd) or hwnd
        make_window_clickthrough(parent_hwnd)

    def _poll_queue(self):
        """Processes dispatched overlay commands from main thread."""
        try:
            while not self._cmd_queue.empty():
                cmd, args = self._cmd_queue.get_nowait()
                if cmd == "quit":
                    if self._thread and self._root:
                        self._root.quit()
                    return
                elif cmd == "show_footprint":
                    x, y, w, h, zone_name = args
                    self._on_show_footprint(x, y, w, h, zone_name)
                elif cmd == "hide_footprint":
                    self._on_hide_footprint()
                elif cmd == "show_toast":
                    msg, duration = args
                    self._on_show_toast(msg, duration)
        except Exception as e:
            print(f"[Overlays] Error polling queue: {e}")

        if self._running and self._root:
            self._root.after(16, self._poll_queue)

    def _on_show_footprint(self, x: int, y: int, w: int, h: int, zone_name: Optional[str]):
        color = "#38bdf8"
        opacity = 0.45
        if self.config:
            color = self.config.get("footprint_color", "#38bdf8")
            opacity = float(self.config.get("footprint_opacity", 0.45))

        # Position footprint
        if self._footprint_win:
            self._footprint_win.wm_attributes("-alpha", opacity)
            self._footprint_win.geometry(f"{max(10, w)}x{max(10, h)}+{x}+{y}")
            self._footprint_win.config(bg=color)
            self._footprint_canvas.config(bg=color, highlightbackground=color)
            self._footprint_win.deiconify()
            self._footprint_win.lift()
            make_window_clickthrough(self._footprint_win.winfo_id())

        # Position cursor tooltip
        if zone_name and self._tooltip_win and self._tooltip_label:
            show_tt = self.config.get("show_cursor_tooltip", True) if self.config else True
            if show_tt:
                self._tooltip_label.config(text=f"📐 {zone_name}")
                self._tooltip_win.update_idletasks()
                tw = self._tooltip_win.winfo_reqwidth()
                th = self._tooltip_win.winfo_reqheight()

                # Get cursor position
                from window_engine import WindowEngine
                cx, cy = WindowEngine.get_cursor_pos()
                tx = cx + 18
                ty = cy + 18
                self._tooltip_win.geometry(f"{tw}x{th}+{tx}+{ty}")
                self._tooltip_win.deiconify()
                self._tooltip_win.lift()
                make_window_clickthrough(self._tooltip_win.winfo_id())
            else:
                self._tooltip_win.withdraw()
        elif self._tooltip_win:
            self._tooltip_win.withdraw()

    def _on_hide_footprint(self):
        if self._footprint_win:
            self._footprint_win.withdraw()
        if self._tooltip_win:
            self._tooltip_win.withdraw()

    def _on_show_toast(self, message: str, duration_ms: int):
        show_toast_cfg = self.config.get("show_hud_toast", True) if self.config else True
        if not show_toast_cfg or not self._toast_win or not self._toast_label:
            return

        self._toast_label.config(text=f"⚡ {message}")
        self._toast_win.update_idletasks()

        tw = self._toast_win.winfo_reqwidth()
        th = self._toast_win.winfo_reqheight()

        # Center toast horizontally at top-center of primary screen
        from window_engine import WindowEngine
        monitors = WindowEngine.get_all_monitors()
        pri_mon = monitors[0] if monitors else None

        if pri_mon:
            tx = pri_mon.work_x + (pri_mon.work_w - tw) // 2
            ty = pri_mon.work_y + 45  # 45px below top
        else:
            sw = self._root.winfo_screenwidth()
            tx = (sw - tw) // 2
            ty = 50

        self._toast_win.geometry(f"{tw}x{th}+{tx}+{ty}")
        self._toast_win.deiconify()
        self._toast_win.lift()

        # Cancel any active fade timer
        if self._toast_timer_id:
            try:
                self._root.after_cancel(self._toast_timer_id)
            except Exception:
                pass
            self._toast_timer_id = None

        self._toast_timer_id = self._root.after(duration_ms, self._on_hide_toast)

    def _on_hide_toast(self):
        self._toast_timer_id = None
        if self._toast_win:
            self._toast_win.withdraw()

