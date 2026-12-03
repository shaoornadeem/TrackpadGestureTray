"""
window_engine.py - High-Performance Win32 Window Manager and Grid Snapping Engine.
Implements:
- Per-Monitor DPI awareness (PerMonitorV2).
- Grid snapping: Halves, Quarters, Thirds, Two-Thirds, Ninths, and Center float.
- Repeating snap cycle (e.g. Left 1/2 -> Left 1/3 -> Left 2/3 -> Left 1/2).
- Multi-monitor window movement (Next Monitor, Previous Monitor).
- Throw window to mouse pointer position.
- Stash window off screen edge and restore.
- Toggle Always-on-Top.
- Save and restore named window layouts as JSON.
- Last active user application window tracking (so clicking tray menus or settings snaps real windows).
"""

import os
import sys
import time
import json
import threading
import ctypes
from ctypes import wintypes
from typing import Optional, Dict, List, Tuple, Any

# --- Win32 API Definitions & Setup ---
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
dwmapi = ctypes.windll.dwmapi

# Set process per-monitor DPI awareness V2
try:
    DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = ctypes.c_void_p(-4)
    user32.SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2)
except Exception:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        user32.SetProcessDPIAware()

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_MAXIMIZE = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9

HWND_TOP = ctypes.c_void_p(0)
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOREDRAW = 0x0008
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040

GWL_EXSTYLE = -20
GWL_STYLE = -16
WS_EX_TOPMOST = 0x00000008
WS_EX_TOOLWINDOW = 0x00000080
WS_MINIMIZE = 0x20000000
WS_MAXIMIZE = 0x01000000

GA_PARENT = 1
GA_ROOT = 2
GA_ROOTOWNER = 3
MONITOR_DEFAULTTONEAREST = 2
DWMWA_EXTENDED_FRAME_BOUNDS = 9


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


class POINT(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", RECT),
        ("rcWork", RECT),
        ("dwFlags", wintypes.DWORD),
    ]


# Configure explicit 64-bit ctypes prototypes
user32.GetForegroundWindow.restype = wintypes.HWND

user32.WindowFromPoint.argtypes = [POINT]
user32.WindowFromPoint.restype = wintypes.HWND

user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND

user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(RECT)]
user32.GetWindowRect.restype = wintypes.BOOL

user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    wintypes.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_uint
]
user32.SetWindowPos.restype = wintypes.BOOL

user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.ShowWindow.restype = wintypes.BOOL

user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL

user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsWindowVisible.restype = wintypes.BOOL

user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowLongW.restype = wintypes.LONG

user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
user32.SetWindowLongW.restype = wintypes.LONG

user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]

user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]

dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


def attach_thread_to_input_desktop():
    """Attaches current thread to Windows interactive input desktop."""
    try:
        desk = user32.OpenInputDesktop(0, False, 0x01FF)
        if desk:
            user32.SetThreadDesktop(desk)
            user32.CloseDesktop(desk)
    except Exception:
        pass


IGNORED_WINDOW_CLASSES = {
    "progman",
    "workerw",
    "shell_traywnd",
    "shell_secondarytraywnd",
    "notifyiconoverflowwindow",
    "windows.ui.core.corewindow",
    "pystray",
    "#32768",      # Win32 popup menu
    "tk",
    "toplevel",
    "tkchild",
}


class MonitorData:
    def __init__(self, hmonitor: int, bounds: RECT, work_area: RECT, is_primary: bool):
        self.handle = hmonitor
        self.x = bounds.left
        self.y = bounds.top
        self.w = bounds.width
        self.h = bounds.height
        self.work_x = work_area.left
        self.work_y = work_area.top
        self.work_w = work_area.width
        self.work_h = work_area.height
        self.is_primary = is_primary

    def __repr__(self):
        return f"<Monitor ({self.work_x},{self.work_y} {self.work_w}x{self.work_h}) Primary={self.is_primary}>"


class WindowEngine:
    """
    Core window manipulation engine for trackpad gesture shortcuts,
    hotkeys, and drag-to-edge snapping.
    """

    def __init__(self, config_manager=None):
        self.config = config_manager
        self._stashed_windows: Dict[int, Tuple[int, int, int, int]] = {}

        # Snap cycle tracking: (action, hwnd) -> (cycle_step, timestamp)
        self._last_snap_action: Optional[str] = None
        self._last_snap_hwnd: Optional[int] = None
        self._last_snap_time: float = 0.0
        self._cycle_index: int = 0

        # Last active user application window tracking
        self._last_active_user_hwnd: Optional[int] = None
        self._our_pid = os.getpid()

        # Start background window tracker
        self._tracker_running = True
        self._tracker_thread = threading.Thread(target=self._track_foreground_window, daemon=True, name="WindowTracker")
        self._tracker_thread.start()

    def _track_foreground_window(self):
        """Continuously updates last active user application window."""
        attach_thread_to_input_desktop()
        while self._tracker_running:
            try:
                fg = user32.GetForegroundWindow()
                if fg and self.is_valid_user_window(fg):
                    self._last_active_user_hwnd = fg
            except Exception:
                pass
            time.sleep(0.12)

    def is_valid_user_window(self, hwnd: int) -> bool:
        """Validates if hwnd belongs to a genuine user application."""
        if not hwnd or not user32.IsWindow(hwnd) or not user32.IsWindowVisible(hwnd):
            return False

        # Exclude our own process
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == self._our_pid:
            return False

        # Check window class name
        cls_name = self.get_window_class_name(hwnd).lower()
        if cls_name in IGNORED_WINDOW_CLASSES:
            return False

        # Must have a non-empty title or standard window style
        length = user32.GetWindowTextLengthW(hwnd)
        if length == 0:
            return False

        # Exclude toolwindows
        ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if ex_style & WS_EX_TOOLWINDOW:
            return False

        # Exclude 0-sized windows
        wx, wy, ww, wh = self.get_window_rect(hwnd)
        if ww < 50 or wh < 50:
            return False

        return True

    def find_top_user_window(self) -> Optional[int]:
        """Finds the most recent top-level user application window."""
        candidates = []

        def enum_cb(h, lparam):
            if self.is_valid_user_window(h):
                candidates.append(h)
                return False  # Topmost found, stop enumeration
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        return candidates[0] if candidates else None

    # --- Window & Monitor Detection ---

    @staticmethod
    def get_cursor_pos() -> Tuple[int, int]:
        pt = POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    @staticmethod
    def get_active_window() -> Optional[int]:
        """Returns the current foreground active window HWND."""
        hwnd = user32.GetForegroundWindow()
        if not hwnd or not user32.IsWindow(hwnd):
            return None
        return hwnd

    @classmethod
    def get_window_under_cursor(cls) -> Optional[int]:
        """Returns the top-level application window under the mouse cursor."""
        x, y = cls.get_cursor_pos()
        pt = POINT(x, y)
        hwnd = user32.WindowFromPoint(pt)
        if not hwnd:
            return cls.get_active_window()

        root = user32.GetAncestor(hwnd, GA_ROOT)
        if root and user32.IsWindow(root):
            hwnd = root

        class_name = cls.get_window_class_name(hwnd).lower()
        if class_name in IGNORED_WINDOW_CLASSES:
            return None

        return hwnd

    def get_target_window(self) -> Optional[int]:
        """
        Selects target window based on user mode.
        If current foreground is taskbar, tray menu, or settings, smoothly
        falls back to the last active user application window.
        """
        mode = "active"
        if self.config:
            mode = self.config.get("target_window_mode", "active")

        if mode == "under_cursor":
            hwnd = self.get_window_under_cursor()
            if hwnd and self.is_valid_user_window(hwnd):
                return hwnd

        # Active window check
        fg = self.get_active_window()
        if fg and self.is_valid_user_window(fg):
            self._last_active_user_hwnd = fg
            return fg

        # Fallback to last active application window
        if self._last_active_user_hwnd and self.is_valid_user_window(self._last_active_user_hwnd):
            user32.SetForegroundWindow(self._last_active_user_hwnd)
            return self._last_active_user_hwnd

        # Fallback to top user application window on desktop
        top = self.find_top_user_window()
        if top:
            self._last_active_user_hwnd = top
            user32.SetForegroundWindow(top)
            return top

        return None

    @staticmethod
    def get_window_title(hwnd: int) -> str:
        length = user32.GetWindowTextLengthW(hwnd)
        if length > 0:
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            return buff.value
        return ""

    @staticmethod
    def get_window_class_name(hwnd: int) -> str:
        buff = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buff, 256)
        return buff.value

    @staticmethod
    def get_window_rect(hwnd: int) -> Tuple[int, int, int, int]:
        """Returns (x, y, w, h) of window using DWM extended frame bounds when possible."""
        rect = RECT()
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd,
            DWMWA_EXTENDED_FRAME_BOUNDS,
            ctypes.byref(rect),
            ctypes.sizeof(rect)
        )
        if hr != 0:
            user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return rect.left, rect.top, rect.width, rect.height

    @staticmethod
    def get_window_frame_margins(hwnd: int) -> Tuple[int, int, int, int]:
        """Calculates (left, top, right, bottom) invisible drop shadow margins."""
        win_rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(win_rect))
        frame_rect = RECT()
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd,
            DWMWA_EXTENDED_FRAME_BOUNDS,
            ctypes.byref(frame_rect),
            ctypes.sizeof(frame_rect)
        )
        if hr == 0:
            diff_l = frame_rect.left - win_rect.left
            diff_t = frame_rect.top - win_rect.top
            diff_r = win_rect.right - frame_rect.right
            diff_b = win_rect.bottom - frame_rect.bottom
            return max(0, diff_l), max(0, diff_t), max(0, diff_r), max(0, diff_b)
        return 0, 0, 0, 0

    @classmethod
    def get_all_monitors(cls) -> List[MonitorData]:
        """Enumerates all active display monitors with work areas."""
        monitors: List[MonitorData] = []

        def enum_cb(hmonitor, hdc, lprect, lparam):
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
                is_pri = bool(mi.dwFlags & 1)
                monitors.append(MonitorData(hmonitor, mi.rcMonitor, mi.rcWork, is_pri))
            return True

        MonitorEnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(RECT), wintypes.LPARAM)
        user32.EnumDisplayMonitors(None, None, MonitorEnumProc(enum_cb), 0)

        # Primary monitor first, sorted left-to-right
        monitors.sort(key=lambda m: (not m.is_primary, m.x))
        return monitors

    @classmethod
    def get_monitor_for_window(cls, hwnd: int) -> Optional[MonitorData]:
        """Returns the monitor containing the window, or primary monitor."""
        hmonitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
            return MonitorData(hmonitor, mi.rcMonitor, mi.rcWork, bool(mi.dwFlags & 1))
        all_m = cls.get_all_monitors()
        return all_m[0] if all_m else None

    @classmethod
    def get_monitor_for_point(cls, x: int, y: int) -> Optional[MonitorData]:
        """Returns the monitor containing (x, y)."""
        pt = POINT(x, y)
        hmonitor = user32.MonitorFromPoint(pt, MONITOR_DEFAULTTONEAREST)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(mi)):
            return MonitorData(hmonitor, mi.rcMonitor, mi.rcWork, bool(mi.dwFlags & 1))
        all_m = cls.get_all_monitors()
        return all_m[0] if all_m else None

    # --- Core Window Positioning & Snapping ---

    def move_resize_window(self, hwnd: int, x: int, y: int, w: int, h: int, compensate_frame: bool = True) -> bool:
        """Moves and resizes window, restoring if maximized/minimized."""
        if not hwnd or not user32.IsWindow(hwnd):
            return False

        # Restore window if maximized or minimized without blocking sleeps
        style = user32.GetWindowLongW(hwnd, GWL_STYLE)
        if style & WS_MAXIMIZE or style & WS_MINIMIZE:
            user32.ShowWindow(hwnd, SW_RESTORE)

        if compensate_frame:
            # Compensate for invisible DWM drop-shadow padding
            ml, mt, mr, mb = self.get_window_frame_margins(hwnd)
            x -= ml
            y -= mt
            w += (ml + mr)
            h += (mt + mb)

        flags = SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED | SWP_SHOWWINDOW
        res = user32.SetWindowPos(hwnd, None, int(x), int(y), int(w), int(h), flags)
        if not res:
            err = kernel32.GetLastError()
            print(f"[WindowEngine] SetWindowPos failed for hwnd={hex(hwnd)} (error={err}). Elevated window (UIPI) or access denied.")
        return bool(res)

    def calculate_snap_bounds(self, action: str, monitor: MonitorData, gap: int = 0) -> Tuple[int, int, int, int]:
        """Calculates exact pixel rect (x, y, w, h) for a named snap grid action on the monitor."""
        mx = monitor.work_x + gap
        my = monitor.work_y + gap
        mw = max(100, monitor.work_w - (gap * 2))
        mh = max(100, monitor.work_h - (gap * 2))

        # Halves
        if action == "snap_left_half":
            return mx, my, mw // 2, mh
        elif action == "snap_right_half":
            return mx + (mw // 2), my, mw - (mw // 2), mh
        elif action == "snap_top_half":
            return mx, my, mw, mh // 2
        elif action == "snap_bottom_half":
            return mx, my + (mh // 2), mw, mh - (mh // 2)

        # Quarters
        elif action == "snap_top_left":
            return mx, my, mw // 2, mh // 2
        elif action == "snap_top_right":
            return mx + (mw // 2), my, mw - (mw // 2), mh // 2
        elif action == "snap_bottom_left":
            return mx, my + (mh // 2), mw // 2, mh - (mh // 2)
        elif action == "snap_bottom_right":
            return mx + (mw // 2), my + (mh // 2), mw - (mw // 2), mh - (mh // 2)

        # Thirds & Two-Thirds (Horizontal)
        elif action == "snap_left_third":
            return mx, my, mw // 3, mh
        elif action == "snap_center_third":
            w3 = mw // 3
            return mx + w3, my, w3, mh
        elif action == "snap_right_third":
            w3 = mw // 3
            return mx + (w3 * 2), my, mw - (w3 * 2), mh
        elif action == "snap_left_two_thirds":
            w23 = (mw * 2) // 3
            return mx, my, w23, mh
        elif action == "snap_right_two_thirds":
            w3 = mw // 3
            return mx + w3, my, mw - w3, mh

        # Thirds & Two-Thirds (Vertical)
        elif action == "snap_top_third":
            return mx, my, mw, mh // 3
        elif action == "snap_middle_third":
            h3 = mh // 3
            return mx, my + h3, mw, h3
        elif action == "snap_bottom_third":
            h3 = mh // 3
            return mx, my + (h3 * 2), mw, mh - (h3 * 2)
        elif action == "snap_top_two_thirds":
            return mx, my, mw, (mh * 2) // 3
        elif action == "snap_bottom_two_thirds":
            h3 = mh // 3
            return mx, my + h3, mw, mh - h3

        # Ninths (3x3 Grid)
        elif action == "snap_ninth_top_left":
            return mx, my, mw // 3, mh // 3
        elif action == "snap_ninth_top_center":
            return mx + (mw // 3), my, mw // 3, mh // 3
        elif action == "snap_ninth_top_right":
            w3 = mw // 3
            return mx + (w3 * 2), my, mw - (w3 * 2), mh // 3
        elif action == "snap_ninth_mid_left":
            return mx, my + (mh // 3), mw // 3, mh // 3
        elif action == "snap_ninth_center":
            return mx + (mw // 3), my + (mh // 3), mw // 3, mh // 3
        elif action == "snap_ninth_mid_right":
            w3 = mw // 3
            return mx + (w3 * 2), my + (mh // 3), mw - (w3 * 2), mh // 3
        elif action == "snap_ninth_bot_left":
            h3 = mh // 3
            return mx, my + (h3 * 2), mw // 3, mh - (h3 * 2)
        elif action == "snap_ninth_bot_center":
            h3 = mh // 3
            return mx + (mw // 3), my + (h3 * 2), mw // 3, mh - (h3 * 2)
        elif action == "snap_ninth_bot_right":
            w3, h3 = mw // 3, mh // 3
            return mx + (w3 * 2), my + (h3 * 2), mw - (w3 * 2), mh - (h3 * 2)

        # Center Window (72% width, 76% height)
        elif action == "center_window":
            cw = int(mw * 0.72)
            ch = int(mh * 0.76)
            cx = mx + (mw - cw) // 2
            cy = my + (mh - ch) // 2
            return cx, cy, cw, ch

        # Maximize
        elif action == "maximize_window":
            return mx, my, mw, mh

        return mx, my, mw // 2, mh

    def snap_window(self, action: str, hwnd: Optional[int] = None) -> Optional[str]:
        """
        Executes a grid snap action with repeating size-cycling support.
        Returns human-readable name of the executed snap.
        """
        target_hwnd = hwnd or self.get_target_window()
        print(f"[WindowEngine] snap_window target_hwnd={hex(target_hwnd) if target_hwnd else 'None'}, title='{self.get_window_title(target_hwnd) if target_hwnd else ''}'")
        if not target_hwnd:
            return None

        monitor = self.get_monitor_for_window(target_hwnd)
        if not monitor:
            return None

        # Repeating snap cycle support
        effective_action = action
        cycle_enabled = self.config.get("cycle_repeating_snaps", True) if self.config else True
        cycle_timeout = (self.config.get("snap_cycle_timeout_ms", 2200) / 1000.0) if self.config else 2.2
        now = time.time()

        cycles = {
            "snap_left_half": ["snap_left_half", "snap_left_third", "snap_left_two_thirds"],
            "snap_right_half": ["snap_right_half", "snap_right_third", "snap_right_two_thirds"],
            "snap_top_half": ["snap_top_half", "snap_top_third", "snap_top_two_thirds"],
            "snap_bottom_half": ["snap_bottom_half", "snap_bottom_third", "snap_bottom_two_thirds"],
        }

        base_key = None
        for k, v in cycles.items():
            if action in v:
                base_key = k
                break

        if cycle_enabled and base_key:
            is_same_window = (
                self._last_snap_hwnd is not None and
                target_hwnd is not None and
                int(self._last_snap_hwnd) == int(target_hwnd)
            )
            if (self._last_snap_action == base_key and
                is_same_window and
                (now - self._last_snap_time) <= cycle_timeout):
                # Cycle to next size
                self._cycle_index = (self._cycle_index + 1) % len(cycles[base_key])
                effective_action = cycles[base_key][self._cycle_index]
                print(f"[WindowEngine] Cycling '{base_key}' to step {self._cycle_index}: {effective_action}")
            else:
                self._cycle_index = 0
                effective_action = cycles[base_key][0]

            self._last_snap_action = base_key
            self._last_snap_hwnd = int(target_hwnd)
            self._last_snap_time = now

        gap = self.config.get("gap_pixels", 6) if self.config else 6
        x, y, w, h = self.calculate_snap_bounds(effective_action, monitor, gap=gap)
        self.move_resize_window(target_hwnd, x, y, w, h)

        # Human-readable labels
        labels = {
            "snap_left_half": "Snapped: Left Half (1/2)",
            "snap_left_third": "Snapped: Left Third (1/3)",
            "snap_left_two_thirds": "Snapped: Left 2/3",
            "snap_right_half": "Snapped: Right Half (1/2)",
            "snap_right_third": "Snapped: Right Third (1/3)",
            "snap_right_two_thirds": "Snapped: Right 2/3",
            "snap_top_half": "Snapped: Top Half",
            "snap_bottom_half": "Snapped: Bottom Half",
            "snap_top_left": "Snapped: Top-Left Quarter",
            "snap_top_right": "Snapped: Top-Right Quarter",
            "snap_bottom_left": "Snapped: Bottom-Left Quarter",
            "snap_bottom_right": "Snapped: Bottom-Right Quarter",
            "center_window": "Window Centered",
        }
        return labels.get(effective_action, f"Snapped: {effective_action}")

    # --- Window State Operations ---

    def maximize_window(self, hwnd: Optional[int] = None) -> str:
        target = hwnd or self.get_target_window()
        if target:
            user32.ShowWindow(target, SW_MAXIMIZE)
            return "Window Maximized"
        return ""

    def minimize_window(self, hwnd: Optional[int] = None) -> str:
        target = hwnd or self.get_target_window()
        if target:
            user32.ShowWindow(target, SW_MINIMIZE)
            return "Window Minimized"
        return ""

    def restore_window(self, hwnd: Optional[int] = None) -> str:
        target = hwnd or self.get_target_window()
        if target:
            user32.ShowWindow(target, SW_RESTORE)
            return "Window Restored"
        return ""

    # --- Multi-Monitor Window Shifter ---

    def move_to_monitor(self, direction: str = "next", hwnd: Optional[int] = None) -> str:
        """Transfers window to the next or previous physical display monitor."""
        target = hwnd or self.get_target_window()
        if not target:
            return ""

        monitors = self.get_all_monitors()
        if len(monitors) <= 1:
            return "Only 1 Monitor Detected"

        current_mon = self.get_monitor_for_window(target)
        if not current_mon:
            return ""

        # Find current monitor index
        curr_idx = 0
        for i, m in enumerate(monitors):
            if m.handle == current_mon.handle:
                curr_idx = i
                break

        # Calculate next/prev index
        step = 1 if direction == "next" else -1
        target_idx = (curr_idx + step) % len(monitors)
        next_mon = monitors[target_idx]

        # Calculate proportional position and scale
        wx, wy, ww, wh = self.get_window_rect(target)
        rel_x = (wx - current_mon.work_x) / max(1, current_mon.work_w)
        rel_y = (wy - current_mon.work_y) / max(1, current_mon.work_h)
        rel_w = ww / max(1, current_mon.work_w)
        rel_h = wh / max(1, current_mon.work_h)

        new_w = max(200, int(rel_w * next_mon.work_w))
        new_h = max(150, int(rel_h * next_mon.work_h))
        new_x = int(next_mon.work_x + (rel_x * next_mon.work_w))
        new_y = int(next_mon.work_y + (rel_y * next_mon.work_h))

        # Clamp inside target monitor work area
        new_x = min(max(new_x, next_mon.work_x), next_mon.work_x + next_mon.work_w - new_w)
        new_y = min(max(new_y, next_mon.work_y), next_mon.work_y + next_mon.work_h - new_h)

        self.move_resize_window(target, new_x, new_y, new_w, new_h)
        return f"Moved to Monitor {target_idx + 1}"

    # --- Throw Window to Mouse Pointer ---

    def throw_to_pointer(self, hwnd: Optional[int] = None) -> str:
        """Teleports window so its titlebar centers right under mouse pointer."""
        target = hwnd or self.get_target_window()
        if not target:
            return ""

        mx, my = self.get_cursor_pos()
        _, _, ww, wh = self.get_window_rect(target)

        # Place cursor at top-center of titlebar (offset ~24px down)
        new_x = mx - (ww // 2)
        new_y = my - 24

        # Keep on monitor
        mon = self.get_monitor_for_point(mx, my)
        if mon:
            new_x = max(mon.work_x, min(new_x, mon.work_x + mon.work_w - ww))
            new_y = max(mon.work_y, min(new_y, mon.work_y + mon.work_h - wh))

        self.move_resize_window(target, new_x, new_y, ww, wh)
        user32.SetForegroundWindow(target)
        return "Window Thrown to Pointer"

    # --- Stash Window to Screen Edge (Toggle) ---

    def stash_toggle(self, hwnd: Optional[int] = None) -> str:
        """Slides window off screen leaving a peek tab, or restores it."""
        target = hwnd or self.get_target_window()
        if not target:
            return ""

        if target in self._stashed_windows:
            # Restore stashed window
            orig_x, orig_y, orig_w, orig_h = self._stashed_windows.pop(target)
            self.move_resize_window(target, orig_x, orig_y, orig_w, orig_h)
            user32.SetForegroundWindow(target)
            return "Window Restored from Stash"
        else:
            # Stash window
            cur_x, cur_y, cur_w, cur_h = self.get_window_rect(target)
            self._stashed_windows[target] = (cur_x, cur_y, cur_w, cur_h)

            mon = self.get_monitor_for_window(target)
            if not mon:
                return ""

            # Determine closest edge (Left vs Right)
            dist_left = abs(cur_x - mon.work_x)
            dist_right = abs((mon.work_x + mon.work_w) - (cur_x + cur_w))

            PEEK_WIDTH = 32  # Visible pixels of peek tab
            if dist_left <= dist_right:
                stashed_x = mon.work_x - cur_w + PEEK_WIDTH
            else:
                stashed_x = (mon.work_x + mon.work_w) - PEEK_WIDTH

            self.move_resize_window(target, stashed_x, cur_y, cur_w, cur_h)
            return "Window Stashed to Edge"

    # --- Always on Top Toggle ---

    def toggle_topmost(self, hwnd: Optional[int] = None) -> str:
        """Toggles WS_EX_TOPMOST flag on active window."""
        target = hwnd or self.get_target_window()
        if not target:
            return ""

        ex_style = user32.GetWindowLongW(target, GWL_EXSTYLE)
        is_topmost = bool(ex_style & WS_EX_TOPMOST)

        flags = SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW
        if is_topmost:
            user32.SetWindowPos(target, HWND_NOTOPMOST, 0, 0, 0, 0, flags)
            return "Always on Top: OFF"
        else:
            user32.SetWindowPos(target, HWND_TOPMOST, 0, 0, 0, 0, flags)
            return "Always on Top: ON"

    # --- Named Layout Save & Restore ---

    def save_current_layout(self, layout_name: str) -> bool:
        """Saves positions of all visible top-level windows into JSON config."""
        if not self.config or not layout_name:
            return False

        monitors = self.get_all_monitors()
        saved_windows = []

        def enum_cb(hwnd, lparam):
            if not self.is_valid_user_window(hwnd):
                return True
            title = self.get_window_title(hwnd)
            class_name = self.get_window_class_name(hwnd)
            wx, wy, ww, wh = self.get_window_rect(hwnd)

            mon = self.get_monitor_for_window(hwnd)
            mon_idx = 0
            for idx, m in enumerate(monitors):
                if mon and m.handle == mon.handle:
                    mon_idx = idx
                    break

            saved_windows.append({
                "title": title,
                "class_name": class_name,
                "rect": [wx, wy, ww, wh],
                "monitor_index": mon_idx,
            })
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)

        layouts = self.config.data.setdefault("saved_window_layouts", {})
        layouts[layout_name] = saved_windows
        self.config.save()
        return True

    def restore_layout(self, layout_name: str) -> str:
        """Restores positions of windows matching the saved layout."""
        if not self.config:
            return ""

        layouts = self.config.data.get("saved_window_layouts", {})
        if layout_name not in layouts:
            return f"Layout '{layout_name}' Not Found"

        saved_list = layouts[layout_name]
        restored_count = 0

        def enum_cb(hwnd, lparam):
            nonlocal restored_count
            if not self.is_valid_user_window(hwnd):
                return True
            title = self.get_window_title(hwnd)

            for item in saved_list:
                s_title = item.get("title", "")
                if s_title and (s_title in title or title in s_title):
                    rect = item.get("rect")
                    if rect and len(rect) == 4:
                        self.move_resize_window(hwnd, rect[0], rect[1], rect[2], rect[3])
                        restored_count += 1
                        break
            return True

        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows(WNDENUMPROC(enum_cb), 0)
        return f"Restored {restored_count} Windows ('{layout_name}')"
