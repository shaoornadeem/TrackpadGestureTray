"""
touchpad_raw.py - High-Performance Windows Precision Touchpad Raw Input & Title Bar Gesture Recognizer.
Implements:
1. Message-only window (HWND_MESSAGE) with Win32 message pump on a dedicated thread.
2. Precision Touchpad Raw Input registration (usUsagePage=0x0D, usUsage=0x05, RIDEV_INPUTSINK).
3. Raw HID report parsing via hid.dll preparsed data (HidP_GetCaps, HidP_GetUsageValue, HidP_GetUsages).
4. Swish-style Title Bar gesture state machine (8-way swipes & pinch gestures on window title bar).
5. Comprehensive device enumeration logging and honest status reporting.
"""

import os
import sys
import time
import math
import ctypes
from ctypes import wintypes
import threading
from typing import Optional, List, Dict, Tuple, Any, NamedTuple

# Ensure Win32 types & prototypes
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
hid = ctypes.windll.hid

LPARAM = ctypes.c_ssize_t
WPARAM = wintypes.WPARAM
LRESULT = ctypes.c_ssize_t

# Win32 & HID Constants
WM_INPUT = 0x00FF
WM_CLOSE = 0x0010
WM_DESTROY = 0x0002
WM_NCHITTEST = 0x0084

HTCLIENT = 1
HTCAPTION = 2

RIDEV_INPUTSINK = 0x00000100
RID_INPUT = 0x10000003
RIDI_PREPARSEDDATA = 0x20000005
RIDI_DEVICENAME = 0x20000007
RIDI_DEVICEINFO = 0x2000000B

RIM_TYPEMOUSE = 0
RIM_TYPEKEYBOARD = 1
RIM_TYPEHID = 2

HWND_MESSAGE = wintypes.HWND(-3)
GA_ROOT = 2

# HID Pages & Usages
HID_PAGE_GENERIC_DESKTOP = 0x01
HID_PAGE_DIGITIZER = 0x0D

HID_USAGE_X = 0x30
HID_USAGE_Y = 0x31
HID_USAGE_TOUCH_PAD = 0x05
HID_USAGE_TIP_SWITCH = 0x42
HID_USAGE_CONTACT_ID = 0x51
HID_USAGE_CONTACT_COUNT = 0x54

HIDP_STATUS_SUCCESS = 0x00110000


# --- Ctypes Structures for Raw Input & HID ---

class TouchContact(NamedTuple):
    id: int
    x: float          # Normalized 0.0 -> 1.0
    y: float          # Normalized 0.0 -> 1.0
    tip_switch: bool


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
        ("dwFlags", wintypes.DWORD),
        ("hwndTarget", wintypes.HWND),
    ]


class RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [
        ("hDevice", wintypes.HANDLE),
        ("dwType", wintypes.DWORD),
    ]


class RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSize", wintypes.DWORD),
        ("hDevice", wintypes.HANDLE),
        ("wParam", wintypes.WPARAM),
    ]


class RAWHID(ctypes.Structure):
    _fields_ = [
        ("dwSizeHid", wintypes.DWORD),
        ("dwCount", wintypes.DWORD),
        ("bRawData", ctypes.c_ubyte * 1),
    ]


class RAWINPUT_U(ctypes.Union):
    _fields_ = [
        ("hid", RAWHID),
    ]


class RAWINPUT(ctypes.Structure):
    _fields_ = [
        ("header", RAWINPUTHEADER),
        ("data", RAWINPUT_U),
    ]


class RID_DEVICE_INFO_MOUSE(ctypes.Structure):
    _fields_ = [
        ("dwId", wintypes.DWORD),
        ("dwNumberOfButtons", wintypes.DWORD),
        ("dwSampleRate", wintypes.DWORD),
        ("fHasHorizontalWheel", wintypes.BOOL),
    ]


class RID_DEVICE_INFO_KEYBOARD(ctypes.Structure):
    _fields_ = [
        ("dwType", wintypes.DWORD),
        ("dwSubType", wintypes.DWORD),
        ("dwKeyboardMode", wintypes.DWORD),
        ("dwNumberOfFunctionKeys", wintypes.DWORD),
        ("dwNumberOfIndicators", wintypes.DWORD),
        ("dwNumberOfKeysTotal", wintypes.DWORD),
    ]


class RID_DEVICE_INFO_HID(ctypes.Structure):
    _fields_ = [
        ("dwVendorId", wintypes.DWORD),
        ("dwProductId", wintypes.DWORD),
        ("dwVersionNumber", wintypes.DWORD),
        ("usUsagePage", wintypes.USHORT),
        ("usUsage", wintypes.USHORT),
    ]


class RID_DEVICE_INFO_UNION(ctypes.Union):
    _fields_ = [
        ("mouse", RID_DEVICE_INFO_MOUSE),
        ("keyboard", RID_DEVICE_INFO_KEYBOARD),
        ("hid", RID_DEVICE_INFO_HID),
    ]


class RID_DEVICE_INFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwType", wintypes.DWORD),
        ("u", RID_DEVICE_INFO_UNION),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


class _Range(ctypes.Structure):
    _fields_ = [
        ("UsageMin", wintypes.USHORT),
        ("UsageMax", wintypes.USHORT),
        ("StringMin", wintypes.USHORT),
        ("StringMax", wintypes.USHORT),
        ("DesignatorMin", wintypes.USHORT),
        ("DesignatorMax", wintypes.USHORT),
        ("DataIndexMin", wintypes.USHORT),
        ("DataIndexMax", wintypes.USHORT),
    ]


class _NotRange(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("Reserved1", wintypes.USHORT),
        ("StringIndex", wintypes.USHORT),
        ("Reserved2", wintypes.USHORT),
        ("DesignatorIndex", wintypes.USHORT),
        ("Reserved3", wintypes.USHORT),
        ("DataIndex", wintypes.USHORT),
        ("Reserved4", wintypes.USHORT),
    ]


class _RangeUnion(ctypes.Union):
    _fields_ = [
        ("Range", _Range),
        ("NotRange", _NotRange),
    ]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wintypes.USHORT),
        ("ReportID", ctypes.c_ubyte),
        ("IsAlias", wintypes.BOOLEAN),
        ("BitField", wintypes.USHORT),
        ("LinkCollection", wintypes.USHORT),
        ("LinkUsage", wintypes.USHORT),
        ("LinkUsagePage", wintypes.USHORT),
        ("IsRange", wintypes.BOOLEAN),
        ("IsStringRange", wintypes.BOOLEAN),
        ("IsDesignatorRange", wintypes.BOOLEAN),
        ("IsAbsolute", wintypes.BOOLEAN),
        ("HasNull", wintypes.BOOLEAN),
        ("Reserved", ctypes.c_ubyte),
        ("BitSize", wintypes.USHORT),
        ("ReportCount", wintypes.USHORT),
        ("Reserved2", wintypes.USHORT * 5),
        ("UnitsExp", wintypes.ULONG),
        ("Units", wintypes.ULONG),
        ("LogicalMin", wintypes.LONG),
        ("LogicalMax", wintypes.LONG),
        ("PhysicalMin", wintypes.LONG),
        ("PhysicalMax", wintypes.LONG),
        ("u", _RangeUnion),
    ]


class HIDP_BUTTON_CAPS(ctypes.Structure):
    _fields_ = [
        ("UsagePage", wintypes.USHORT),
        ("ReportID", ctypes.c_ubyte),
        ("IsAlias", wintypes.BOOLEAN),
        ("BitField", wintypes.USHORT),
        ("LinkCollection", wintypes.USHORT),
        ("LinkUsage", wintypes.USHORT),
        ("LinkUsagePage", wintypes.USHORT),
        ("IsRange", wintypes.BOOLEAN),
        ("IsStringRange", wintypes.BOOLEAN),
        ("IsDesignatorRange", wintypes.BOOLEAN),
        ("IsAbsolute", wintypes.BOOLEAN),
        ("Reserved", wintypes.ULONG * 10),
        ("u", _RangeUnion),
    ]


from window_engine import POINT, RECT, attach_thread_to_input_desktop

kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

user32.UnregisterClassW.argtypes = [wintypes.LPCWSTR, wintypes.HINSTANCE]
user32.UnregisterClassW.restype = wintypes.BOOL

user32.CreateWindowExW.argtypes = [
    wintypes.DWORD,
    wintypes.LPCWSTR,
    wintypes.LPCWSTR,
    wintypes.DWORD,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.HWND,
    wintypes.HMENU,
    wintypes.HINSTANCE,
    wintypes.LPVOID
]
user32.CreateWindowExW.restype = wintypes.HWND

user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL

user32.WindowFromPoint.argtypes = [POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetRawInputDeviceList.argtypes = [
    ctypes.POINTER(RAWINPUTDEVICELIST),
    ctypes.POINTER(wintypes.UINT),
    wintypes.UINT
]
user32.GetRawInputDeviceList.restype = wintypes.UINT

user32.GetRawInputDeviceInfoW.argtypes = [
    wintypes.HANDLE,
    wintypes.UINT,
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.UINT)
]
user32.GetRawInputDeviceInfoW.restype = wintypes.UINT

user32.RegisterRawInputDevices.argtypes = [
    ctypes.POINTER(RAWINPUTDEVICE),
    wintypes.UINT,
    wintypes.UINT
]
user32.RegisterRawInputDevices.restype = wintypes.BOOL

user32.GetRawInputData.argtypes = [
    wintypes.HANDLE,
    wintypes.UINT,
    ctypes.c_void_p,
    ctypes.POINTER(wintypes.UINT),
    wintypes.UINT
]
user32.GetRawInputData.restype = wintypes.UINT

user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, WPARAM, LPARAM]
user32.DefWindowProcW.restype = LRESULT

hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]
hid.HidP_GetCaps.restype = wintypes.LONG

hid.HidP_GetValueCaps.argtypes = [
    ctypes.c_int,
    ctypes.POINTER(HIDP_VALUE_CAPS),
    ctypes.POINTER(wintypes.USHORT),
    ctypes.c_void_p
]
hid.HidP_GetValueCaps.restype = wintypes.LONG

hid.HidP_GetButtonCaps.argtypes = [
    ctypes.c_int,
    ctypes.POINTER(HIDP_BUTTON_CAPS),
    ctypes.POINTER(wintypes.USHORT),
    ctypes.c_void_p
]
hid.HidP_GetButtonCaps.restype = wintypes.LONG

hid.HidP_GetUsageValue.argtypes = [
    ctypes.c_int,
    wintypes.USHORT,
    wintypes.USHORT,
    wintypes.USHORT,
    ctypes.POINTER(wintypes.ULONG),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.ULONG
]
hid.HidP_GetUsageValue.restype = wintypes.LONG

hid.HidP_GetUsages.argtypes = [
    ctypes.c_int,
    wintypes.USHORT,
    wintypes.USHORT,
    ctypes.POINTER(wintypes.USHORT),
    ctypes.POINTER(wintypes.ULONG),
    ctypes.c_void_p,
    ctypes.c_void_p,
    wintypes.ULONG
]
hid.HidP_GetUsages.restype = wintypes.LONG

WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, WPARAM, LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.UINT),
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HANDLE),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HANDLE),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
        ("hIconSm", wintypes.HANDLE),
    ]

user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wintypes.ATOM


class DeviceContext:
    """Caches HID preparsed data, capabilities, and normalization limits per device handle."""
    def __init__(self, h_device: int, name: str, is_touchpad: bool):
        self.h_device = h_device
        self.name = name
        self.is_touchpad = is_touchpad
        self.preparsed_buf: Optional[ctypes.Array] = None
        self.caps: Optional[HIDP_CAPS] = None
        self.max_x: int = 1
        self.max_y: int = 1
        self.contact_collections: List[int] = []
        self.contact_count_col: int = 0


# --- Title Bar Gesture Recognizer State Machine ---

class TitlebarGestureRecognizer:
    """
    Gesture State Machine:
    Detects two-finger swipes and optional pinch gestures on window title bars.
    Maps 8-way directions to Swish-style window operations:
      LEFT       -> snap_left_half
      RIGHT      -> snap_right_half
      UP         -> maximize_window
      DOWN       -> minimize_window
      UP-LEFT    -> snap_top_left
      UP-RIGHT   -> snap_top_right
      DOWN-LEFT  -> snap_bottom_left
      DOWN-RIGHT -> snap_bottom_right
    Optional Pinch:
      Ratio >= 1.3 -> toggle_fullscreen
      Ratio <= 0.7 -> close_window
    """

    STATE_IDLE = "IDLE"
    STATE_TRACKING = "TRACKING"
    STATE_FIRED = "FIRED"
    STATE_IGNORE = "IGNORE"

    DIRECTION_ACTION_MAP = {
        "left": "snap_left_half",
        "right": "snap_right_half",
        "up": "maximize_window",
        "down": "minimize_window",
        "up_left": "snap_top_left",
        "up_right": "snap_top_right",
        "down_left": "snap_bottom_left",
        "down_right": "snap_bottom_right",
    }

    ACTION_LABELS = {
        "snap_left_half": "Snap Left Half (1/2)",
        "snap_right_half": "Snap Right Half (1/2)",
        "maximize_window": "Maximize Window",
        "minimize_window": "Minimize Window",
        "snap_top_left": "Snap Top-Left (1/4)",
        "snap_top_right": "Snap Top-Right (1/4)",
        "snap_bottom_left": "Snap Bottom-Left (1/4)",
        "snap_bottom_right": "Snap Bottom-Right (1/4)",
        "toggle_fullscreen": "Toggle Fullscreen",
        "close_window": "Close Window",
    }

    def __init__(self, window_engine, overlay_manager, config_manager, action_manager=None):
        self.win_engine = window_engine
        self.overlays = overlay_manager
        self.config = config_manager
        self.action_manager = action_manager

        self.state = self.STATE_IDLE
        self.target_hwnd: Optional[int] = None
        self.start_centroid: Tuple[float, float] = (0.0, 0.0)
        self.start_distance: float = 0.0
        self.last_fire_time: float = 0.0
        self.last_fired_action: Optional[str] = None
        self.last_action_label: Optional[str] = None
        self._lock = threading.Lock()

    def reset(self):
        """Resets the state machine back to IDLE."""
        with self._lock:
            self.state = self.STATE_IDLE
            self.target_hwnd = None
            self.start_centroid = (0.0, 0.0)
            self.start_distance = 0.0

    def is_window_fullscreen(self, hwnd: int) -> bool:
        """Evaluates whether a target window is already in borderless fullscreen mode."""
        if not hwnd or not user32.IsWindow(hwnd):
            return False
        mon = self.win_engine.get_monitor_for_window(hwnd)
        if not mon:
            return False
        rect = RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        # Spanning full physical monitor display area
        is_monitor_size = (
            rect.left <= mon.x and
            rect.top <= mon.y and
            w >= mon.w and
            h >= mon.h
        )
        if is_monitor_size:
            style = user32.GetWindowLongW(hwnd, -16)  # GWL_STYLE
            # Lacks WS_CAPTION (0x00C00000) or has WS_POPUP (0x80000000)
            if not (style & 0x00C00000) or bool(style & 0x80000000):
                return True
        return False

    def is_on_titlebar(self, hwnd: int, pt: Tuple[int, int]) -> bool:
        """Sends WM_NCHITTEST to confirm whether cursor coordinate is specifically on caption."""
        lparam = (int(pt[0]) & 0xFFFF) | ((int(pt[1]) & 0xFFFF) << 16)
        hit = user32.SendMessageW(hwnd, WM_NCHITTEST, 0, lparam)
        return hit == HTCAPTION

    def classify_direction(self, dx: float, dy: float) -> str:
        """
        Classifies displacement vector (dx, dy) into one of 8 sectors:
        0 deg is right (+dx), 90 deg is down (+dy), -90 deg is up (-dy), 180 deg is left (-dx).
        """
        angle = math.degrees(math.atan2(dy, dx))
        if -22.5 <= angle < 22.5:
            return "right"
        elif 22.5 <= angle < 67.5:
            return "down_right"
        elif 67.5 <= angle < 112.5:
            return "down"
        elif 112.5 <= angle < 157.5:
            return "down_left"
        elif angle >= 157.5 or angle < -157.5:
            return "left"
        elif -157.5 <= angle < -112.5:
            return "up_left"
        elif -112.5 <= angle < -67.5:
            return "up"
        elif -67.5 <= angle < -22.5:
            return "up_right"
        return "right"

    def process_frame(
        self,
        contact_count: int,
        contacts: List[TouchContact],
        cursor_pos: Optional[Tuple[int, int]] = None
    ) -> Optional[str]:
        """
        Feeds a frame of trackpad contacts into the gesture state machine.
        Returns the action name if a gesture fired on this frame, else None.
        """
        with self._lock:
            # 1. Check feature toggle
            if self.config and not self.config.get("titlebar_gesture_enabled", True):
                if contact_count == 0:
                    self.state = self.STATE_IDLE
                return None

            now = time.time()

            # 2. When contact count is 0 (all fingers lifted)
            if contact_count == 0:
                self.state = self.STATE_IDLE
                self.target_hwnd = None
                return None

            # 3. Transitions from IDLE -> Begin Tracking
            if self.state == self.STATE_IDLE:
                if contact_count != 2 or len(contacts) < 2:
                    return None

                # Enforce cooldown (default 300ms)
                cooldown_sec = (self.config.get("titlebar_cooldown_ms", 300) / 1000.0) if self.config else 0.3
                if (now - self.last_fire_time) < cooldown_sec:
                    self.state = self.STATE_IGNORE
                    return None

                # Record cursor position
                if cursor_pos is not None:
                    pt_x, pt_y = cursor_pos
                else:
                    pt_x, pt_y = self.win_engine.get_cursor_pos()

                pt_win = POINT(int(pt_x), int(pt_y))
                target_wfp = user32.WindowFromPoint(pt_win)
                if not target_wfp:
                    self.state = self.STATE_IGNORE
                    return None

                # Find root top-level application window
                root = user32.GetAncestor(target_wfp, GA_ROOT) or target_wfp

                # Safety Check: Desktop or Shell
                if root in (user32.GetDesktopWindow(), user32.GetShellWindow()):
                    self.state = self.STATE_IGNORE
                    return None

                # Safety Check: Our own application windows
                pid = wintypes.DWORD()
                user32.GetWindowThreadProcessId(root, ctypes.byref(pid))
                if pid.value == os.getpid():
                    self.state = self.STATE_IGNORE
                    return None

                # Safety Check: Valid user application window
                if not self.win_engine.is_valid_user_window(root):
                    self.state = self.STATE_IGNORE
                    return None

                # Safety Check: Target window already in fullscreen
                if self.is_window_fullscreen(root):
                    self.state = self.STATE_IGNORE
                    return None

                # Safety Check: MUST START on the window's TITLE BAR
                on_title = self.is_on_titlebar(target_wfp, (pt_x, pt_y)) or self.is_on_titlebar(root, (pt_x, pt_y))
                if not on_title:
                    self.state = self.STATE_IGNORE
                    return None

                # All safety checks passed -> Initialize tracking
                active = [c for c in contacts if c.tip_switch]
                if len(active) < 2:
                    active = contacts[:2]

                c1, c2 = active[0], active[1]
                start_cx = (c1.x + c2.x) / 2.0
                start_cy = (c1.y + c2.y) / 2.0
                start_dist = math.hypot(c2.x - c1.x, c2.y - c1.y)

                self.target_hwnd = root
                self.start_centroid = (start_cx, start_cy)
                self.start_distance = max(start_dist, 0.001)
                self.state = self.STATE_TRACKING
                return None

            # 4. Tracking State
            elif self.state == self.STATE_TRACKING:
                if contact_count != 2 or len(contacts) < 2:
                    # Finger count changed -> ignore until full release
                    self.state = self.STATE_IGNORE
                    return None

                active = [c for c in contacts if c.tip_switch]
                if len(active) < 2:
                    active = contacts[:2]

                c1, c2 = active[0], active[1]
                cur_cx = (c1.x + c2.x) / 2.0
                cur_cy = (c1.y + c2.y) / 2.0
                cur_dist = math.hypot(c2.x - c1.x, c2.y - c1.y)

                dx = cur_cx - self.start_centroid[0]
                dy = cur_cy - self.start_centroid[1]
                dist_ratio = cur_dist / self.start_distance

                # Optional Pinch (Config Toggle, default OFF)
                pinch_enabled = self.config.get("titlebar_pinch_enabled", False) if self.config else False
                if pinch_enabled and self.start_distance > 0.01:
                    if dist_ratio >= 1.3:
                        # Pinch Out -> Fullscreen
                        fired = self._fire_action("toggle_fullscreen", self.target_hwnd)
                        self.state = self.STATE_FIRED
                        return fired
                    elif dist_ratio <= 0.7:
                        # Pinch In -> Close Window
                        fired = self._fire_action("close_window", self.target_hwnd)
                        self.state = self.STATE_FIRED
                        return fired

                # Dominant-axis swipe displacement
                dominant_disp = max(abs(dx), abs(dy))
                threshold = float(self.config.get("titlebar_gesture_threshold", 0.06)) if self.config else 0.06

                if dominant_disp >= threshold:
                    direction = self.classify_direction(dx, dy)
                    action = self.DIRECTION_ACTION_MAP.get(direction)
                    if action:
                        fired = self._fire_action(action, self.target_hwnd)
                        self.state = self.STATE_FIRED
                        return fired

                return None

            # 5. Fired or Ignore State: Ignore all movement until contact_count returns to 0
            elif self.state in (self.STATE_FIRED, self.STATE_IGNORE):
                return None

            return None

    def _fire_action(self, action_id: str, target_hwnd: int) -> str:
        """Executes the Swish-style action on the target window, showing footprint preview & HUD toast."""
        self.last_fire_time = time.time()
        self.last_fired_action = action_id
        hud_label = self.ACTION_LABELS.get(action_id, action_id)

        try:
            if action_id == "maximize_window":
                res = self.win_engine.maximize_window(hwnd=target_hwnd)
                if res:
                    hud_label = res
            elif action_id == "minimize_window":
                res = self.win_engine.minimize_window(hwnd=target_hwnd)
                if res:
                    hud_label = res
            elif action_id == "close_window":
                user32.PostMessageW(target_hwnd, WM_CLOSE, 0, 0)
                hud_label = "Window Closed"
            elif action_id == "toggle_fullscreen":
                user32.keybd_event(0x7A, 0, 0, 0)  # VK_F11
                time.sleep(0.01)
                user32.keybd_event(0x7A, 0, 0x0002, 0)
                hud_label = "Fullscreen Toggled (F11)"
            else:
                # Snap actions
                res = self.win_engine.snap_window(action_id, hwnd=target_hwnd)
                if res:
                    hud_label = res
        except Exception as e:
            print(f"[TitlebarGestureRecognizer] Error executing '{action_id}' on hwnd={hex(target_hwnd)}: {e}")

        self.last_action_label = hud_label

        # Show translucent footprint preview for snap & maximize actions
        try:
            if action_id not in ("minimize_window", "close_window", "toggle_fullscreen"):
                mon = self.win_engine.get_monitor_for_window(target_hwnd)
                if mon:
                    gap = self.config.get("gap_pixels", 6) if self.config else 6
                    fx, fy, fw, fh = self.win_engine.calculate_snap_bounds(action_id, mon, gap=gap)
                    self.overlays.show_footprint(fx, fy, fw, fh, hud_label)
                    # Automatically hide footprint after brief preview
                    threading.Timer(0.65, self.overlays.hide_footprint).start()
        except Exception as e:
            print(f"[TitlebarGestureRecognizer] Error showing footprint: {e}")

        # Show HUD banner toast
        try:
            self.overlays.show_toast(hud_label)
        except Exception as e:
            print(f"[TitlebarGestureRecognizer] Error showing toast: {e}")

        # Notify execution listeners (for live monitor update)
        if self.action_manager:
            for listener in list(self.action_manager.execution_listeners):
                try:
                    listener(action_id, {"name": f"Titlebar Swipe: {hud_label}"})
                except Exception:
                    pass

        print(f"[TitlebarGestureRecognizer] FIRED '{action_id}' on HWND={hex(target_hwnd)} ('{hud_label}')")
        return action_id


# --- Touchpad Raw Input Manager & Message Loop ---

class TouchpadRawInputManager:
    """
    Background worker thread managing:
    - Message-only window (HWND_MESSAGE) with Win32 message pump.
    - Precision Touchpad RAWINPUT sink registration.
    - HID report parsing via hid.dll preparsed data.
    - Feeding contact frames into TitlebarGestureRecognizer.
    """

    def __init__(self, window_engine, overlay_manager, config_manager, action_manager=None):
        self.win_engine = window_engine
        self.overlays = overlay_manager
        self.config = config_manager
        self.action_manager = action_manager

        self.recognizer = TitlebarGestureRecognizer(
            self.win_engine,
            self.overlays,
            self.config,
            self.action_manager
        )

        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._hwnd: Optional[int] = None
        self._running = False
        self._wnd_proc_ref = None  # Prevent GC of WNDPROC delegate

        # Hardware & Enumeration Status
        self.devices: Dict[int, DeviceContext] = {}
        self.touchpad_found: bool = False
        self.touchpad_name: Optional[str] = None
        self.touchpad_device_id: Optional[int] = None
        self.enumeration_logs: List[str] = []

        # Perform initial hardware enumeration and log devices
        self._enumerate_devices()

    def _enumerate_devices(self):
        """Enumerates all Raw Input candidate devices and logs whether a Touch Pad HID was found."""
        self.enumeration_logs.clear()
        self.touchpad_found = False
        self.touchpad_name = None

        log_lines = []
        log_lines.append("=== RAW INPUT DEVICE ENUMERATION ===")

        num_devs = wintypes.UINT()
        user32.GetRawInputDeviceList(None, ctypes.byref(num_devs), ctypes.sizeof(RAWINPUTDEVICELIST))
        total_count = num_devs.value
        log_lines.append(f"Total candidate raw input devices detected: {total_count}")

        if total_count == 0:
            log_lines.append("No raw input devices found.")
            self.enumeration_logs = log_lines
            return

        dev_array = (RAWINPUTDEVICELIST * total_count)()
        actual_count = user32.GetRawInputDeviceList(dev_array, ctypes.byref(num_devs), ctypes.sizeof(RAWINPUTDEVICELIST))

        for i in range(actual_count):
            d = dev_array[i]
            h_dev = d.hDevice
            dw_type = d.dwType

            type_name = "UNKNOWN"
            if dw_type == RIM_TYPEMOUSE:
                type_name = "MOUSE"
            elif dw_type == RIM_TYPEKEYBOARD:
                type_name = "KEYBOARD"
            elif dw_type == RIM_TYPEHID:
                type_name = "HID"

            # Query device name
            name_size = wintypes.UINT()
            user32.GetRawInputDeviceInfoW(h_dev, RIDI_DEVICENAME, None, ctypes.byref(name_size))
            dev_name = ""
            if name_size.value > 0:
                name_buf = ctypes.create_unicode_buffer(name_size.value)
                user32.GetRawInputDeviceInfoW(h_dev, RIDI_DEVICENAME, name_buf, ctypes.byref(name_size))
                dev_name = name_buf.value

            # Query device info
            info = RID_DEVICE_INFO()
            info.cbSize = ctypes.sizeof(RID_DEVICE_INFO)
            info_size = wintypes.UINT(ctypes.sizeof(RID_DEVICE_INFO))
            res = user32.GetRawInputDeviceInfoW(h_dev, RIDI_DEVICEINFO, ctypes.byref(info), ctypes.byref(info_size))

            is_touchpad = False
            details = ""

            if dw_type == RIM_TYPEHID and res != 0:
                hid_info = info.u.hid
                vid = hex(hid_info.dwVendorId)
                pid = hex(hid_info.dwProductId)
                page = hex(hid_info.usUsagePage)
                usage = hex(hid_info.usUsage)
                details = f"VID={vid}, PID={pid}, UsagePage={page}, Usage={usage}"

                if hid_info.usUsagePage == HID_PAGE_DIGITIZER and hid_info.usUsage == HID_USAGE_TOUCH_PAD:
                    is_touchpad = True
                    self.touchpad_found = True
                    self.touchpad_name = dev_name
                    self.touchpad_device_id = h_dev

            log_entry = f"[{i:02d}] Type={type_name:<8} Handle={h_dev} Name='{dev_name}'"
            if details:
                log_entry += f" ({details})"
            if is_touchpad:
                log_entry += "  <-- *** PRECISION TOUCHPAD HID FOUND ***"

            log_lines.append(log_entry)

            # Pre-cache HID context if it's a HID device
            if dw_type == RIM_TYPEHID:
                ctx = DeviceContext(h_dev, dev_name, is_touchpad)
                self._load_device_caps(ctx)
                self.devices[h_dev] = ctx

        if self.touchpad_found:
            log_lines.append(f"\n[OK] Precision Touchpad HID found: YES\n  Device: {self.touchpad_name}")
        else:
            log_lines.append("\n[NONE] Precision Touchpad HID found: NO (Standard mouse/keyboard inputs only)")

        self.enumeration_logs = log_lines

        # Print enumeration logs to stdout
        for line in log_lines:
            print(f"[TouchpadRaw] {line}")

    def _load_device_caps(self, ctx: DeviceContext):
        """Loads preparsed HID data and extracts value caps for normalisation."""
        size = wintypes.UINT()
        user32.GetRawInputDeviceInfoW(ctx.h_device, RIDI_PREPARSEDDATA, None, ctypes.byref(size))
        if size.value == 0:
            return

        buf = (ctypes.c_char * size.value)()
        user32.GetRawInputDeviceInfoW(ctx.h_device, RIDI_PREPARSEDDATA, buf, ctypes.byref(size))
        ctx.preparsed_buf = buf

        caps = HIDP_CAPS()
        p_data = ctypes.cast(buf, ctypes.c_void_p)
        status = hid.HidP_GetCaps(p_data, ctypes.byref(caps))
        if status != HIDP_STATUS_SUCCESS:
            return

        ctx.caps = caps

        # Read Value Caps to extract max X, max Y, and contact link collections
        if caps.NumberInputValueCaps > 0:
            num_v = wintypes.USHORT(caps.NumberInputValueCaps)
            vcaps = (HIDP_VALUE_CAPS * caps.NumberInputValueCaps)()
            res = hid.HidP_GetValueCaps(0, vcaps, ctypes.byref(num_v), p_data)
            if res == HIDP_STATUS_SUCCESS:
                cols = set()
                for i in range(num_v.value):
                    vc = vcaps[i]
                    u = vc.u.NotRange.Usage if not vc.IsRange else None
                    if vc.UsagePage == HID_PAGE_GENERIC_DESKTOP and u == HID_USAGE_X:
                        ctx.max_x = max(1, vc.LogicalMax)
                        cols.add(vc.LinkCollection)
                    elif vc.UsagePage == HID_PAGE_GENERIC_DESKTOP and u == HID_USAGE_Y:
                        ctx.max_y = max(1, vc.LogicalMax)
                        cols.add(vc.LinkCollection)
                    elif vc.UsagePage == HID_PAGE_DIGITIZER and u == HID_USAGE_CONTACT_COUNT:
                        ctx.contact_count_col = vc.LinkCollection
                ctx.contact_collections = sorted(list(cols))

    def start(self):
        """Starts background message-only window and GetMessage loop."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_message_pump, name="TouchpadRawInputThread", daemon=True)
        self._thread.start()
        print("[TouchpadRaw] Touchpad Raw Input worker thread started.")

    def stop(self):
        """Stops message-only window and joins thread."""
        self._running = False
        if self._hwnd and user32.IsWindow(self._hwnd):
            user32.PostMessageW(self._hwnd, WM_CLOSE, 0, 0)
        if self._thread_id:
            user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=0.6)
        print("[TouchpadRaw] Touchpad Raw Input worker thread stopped.")

    def _wnd_proc(self, hwnd: int, msg: int, wparam: int, lparam: int) -> int:
        if msg == WM_INPUT:
            self._handle_raw_input(lparam)
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
        elif msg == WM_DESTROY:
            user32.PostQuitMessage(0)
            return 0
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def _handle_raw_input(self, h_raw_input: int):
        """Parses WM_INPUT raw HID packet and feeds contact points to recognizer."""
        cb_size = wintypes.UINT()
        res = user32.GetRawInputData(h_raw_input, RID_INPUT, None, ctypes.byref(cb_size), ctypes.sizeof(RAWINPUTHEADER))
        if cb_size.value == 0:
            return

        buf = ctypes.create_string_buffer(cb_size.value)
        res = user32.GetRawInputData(h_raw_input, RID_INPUT, buf, ctypes.byref(cb_size), ctypes.sizeof(RAWINPUTHEADER))
        if res <= 0:
            return

        raw_ptr = ctypes.cast(buf, ctypes.POINTER(RAWINPUT))
        raw = raw_ptr.contents

        if raw.header.dwType != RIM_TYPEHID:
            return

        h_dev = raw.header.hDevice
        ctx = self.devices.get(h_dev)
        if not ctx:
            # Query and cache on the fly
            ctx = DeviceContext(h_dev, "Unknown", False)
            self._load_device_caps(ctx)
            if ctx.caps and ctx.caps.UsagePage == HID_PAGE_DIGITIZER and ctx.caps.Usage == HID_USAGE_TOUCH_PAD:
                ctx.is_touchpad = True
                self.touchpad_found = True
            self.devices[h_dev] = ctx

        if not ctx.is_touchpad or not ctx.preparsed_buf:
            return

        dw_size_hid = raw.data.hid.dwSizeHid
        dw_count = raw.data.hid.dwCount
        if dw_size_hid == 0 or dw_count == 0:
            return

        p_preparsed = ctypes.cast(ctx.preparsed_buf, ctypes.c_void_p)
        base_addr = ctypes.addressof(raw.data.hid.bRawData)

        # Process each report in packet
        for r_idx in range(dw_count):
            report_addr = ctypes.c_void_p(base_addr + (r_idx * dw_size_hid))

            # 1. Extract Contact Count
            val_cnt = wintypes.ULONG()
            status = hid.HidP_GetUsageValue(
                0,  # HidP_Input
                HID_PAGE_DIGITIZER,
                ctx.contact_count_col,
                HID_USAGE_CONTACT_COUNT,
                ctypes.byref(val_cnt),
                p_preparsed,
                report_addr,
                dw_size_hid
            )
            raw_contact_count = val_cnt.value if status == HIDP_STATUS_SUCCESS else 0

            # 2. Extract active contacts across collections
            extracted_contacts: List[TouchContact] = []

            for col in ctx.contact_link_collections:
                # Query Tip Switch via HidP_GetUsages
                usage_len = wintypes.ULONG(16)
                usage_list = (wintypes.USHORT * 16)()
                u_status = hid.HidP_GetUsages(
                    0,  # HidP_Input
                    HID_PAGE_DIGITIZER,
                    col,
                    usage_list,
                    ctypes.byref(usage_len),
                    p_preparsed,
                    report_addr,
                    dw_size_hid
                )
                tip_switch = False
                if u_status == HIDP_STATUS_SUCCESS:
                    for ui in range(usage_len.value):
                        if usage_list[ui] == HID_USAGE_TIP_SWITCH:
                            tip_switch = True
                            break

                # Query Contact ID
                cid_val = wintypes.ULONG()
                hid.HidP_GetUsageValue(
                    0,
                    HID_PAGE_DIGITIZER,
                    col,
                    HID_USAGE_CONTACT_ID,
                    ctypes.byref(cid_val),
                    p_preparsed,
                    report_addr,
                    dw_size_hid
                )

                # Query X
                x_val = wintypes.ULONG()
                hid.HidP_GetUsageValue(
                    0,
                    HID_PAGE_GENERIC_DESKTOP,
                    col,
                    HID_USAGE_X,
                    ctypes.byref(x_val),
                    p_preparsed,
                    report_addr,
                    dw_size_hid
                )

                # Query Y
                y_val = wintypes.ULONG()
                hid.HidP_GetUsageValue(
                    0,
                    HID_PAGE_GENERIC_DESKTOP,
                    col,
                    HID_USAGE_Y,
                    ctypes.byref(y_val),
                    p_preparsed,
                    report_addr,
                    dw_size_hid
                )

                norm_x = float(x_val.value) / float(ctx.max_x) if ctx.max_x > 0 else 0.0
                norm_y = float(y_val.value) / float(ctx.max_y) if ctx.max_y > 0 else 0.0

                contact = TouchContact(
                    id=cid_val.value,
                    x=norm_x,
                    y=norm_y,
                    tip_switch=tip_switch
                )
                if tip_switch:
                    extracted_contacts.append(contact)

            # Determine final contact count
            effective_count = raw_contact_count if raw_contact_count > 0 else len(extracted_contacts)

            # Feed frame to recognizer
            self.recognizer.process_frame(effective_count, extracted_contacts)

    def _run_message_pump(self):
        """Dedicated message-only window and GetMessage loop."""
        attach_thread_to_input_desktop()
        self._thread_id = kernel32.GetCurrentThreadId()

        # Register message-only window class
        cls_name = "TrackpadGestureSinkClass"
        self._wnd_proc_ref = WNDPROC(self._wnd_proc)

        h_inst = kernel32.GetModuleHandleW(None)
        wnd_class = WNDCLASSEXW()
        wnd_class.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wnd_class.lpfnWndProc = self._wnd_proc_ref
        wnd_class.hInstance = h_inst
        wnd_class.lpszClassName = cls_name

        user32.RegisterClassExW(ctypes.byref(wnd_class))

        # Create HWND_MESSAGE window
        self._hwnd = user32.CreateWindowExW(
            0,
            cls_name,
            "TrackpadGestureSink",
            0,
            0,
            0,
            0,
            0,
            HWND_MESSAGE,
            None,
            h_inst,
            None
        )

        if not self._hwnd:
            print("[TouchpadRaw] ERROR: Failed to create message-only window!")
            return

        # Register for Precision Touchpad Raw Input
        rid = RAWINPUTDEVICE()
        rid.usUsagePage = HID_PAGE_DIGITIZER
        rid.usUsage = HID_USAGE_TOUCH_PAD
        rid.dwFlags = RIDEV_INPUTSINK
        rid.hwndTarget = self._hwnd

        reg_success = user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(RAWINPUTDEVICE))
        if reg_success:
            print(f"[TouchpadRaw] RegisterRawInputDevices SUCCESS on HWND={hex(self._hwnd)}")
        else:
            err = kernel32.GetLastError()
            print(f"[TouchpadRaw] RegisterRawInputDevices failed (error code {err}).")

        # Win32 GetMessage pump
        msg = wintypes.MSG()
        while self._running:
            res = user32.GetMessageW(ctypes.byref(msg), 0, 0, 0)
            if res <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        # Cleanup window
        if self._hwnd and user32.IsWindow(self._hwnd):
            user32.DestroyWindow(self._hwnd)
            self._hwnd = None
        user32.UnregisterClassW(cls_name, h_inst)
