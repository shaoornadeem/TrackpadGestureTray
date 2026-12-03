"""
test_titlebar_gesture.py - Unit and Integration Verification for Precision Touchpad Title Bar Gestures.
Tests the TitlebarGestureRecognizer state machine using synthetic contact frames:
1. Swipe LEFT on title bar      -> Snap Left Half (1/2)
2. Swipe RIGHT on title bar     -> Snap Right Half (1/2)
3. Swipe UP on title bar        -> Maximize Window
4. Swipe DOWN on title bar      -> Minimize Window
5. Diagonal UP-LEFT on title bar-> Snap Top-Left Quarter (1/4)
6. Diagonal DOWN-RIGHT on title -> Snap Bottom-Right Quarter (1/4)
7. Swipe starting OFF title bar -> NO action (geometry unchanged)

Asserts geometry/state changes matching test_systematic.py.
Exits with 0 on all pass, non-zero on any failure.
"""

import os
import sys
import time
import subprocess
import ctypes
from ctypes import wintypes

from window_engine import WindowEngine, RECT
from overlays import OverlayManager
from config import ConfigManager
from actions import ActionManager
from touchpad_raw import TitlebarGestureRecognizer, TouchContact

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

SW_RESTORE = 9
WM_CLOSE = 0x0010
WM_NCHITTEST = 0x0084
HTCAPTION = 2

print("==========================================================================")
print("     TRACKPAD GESTURE TRAY - TITLE BAR GESTURE RECOGNIZER TEST SUITE")
print("==========================================================================")

# 1. Initialize configuration and engines
cfg = ConfigManager()
cfg.set("titlebar_gesture_enabled", True)
cfg.set("titlebar_gesture_threshold", 0.06)
cfg.set("titlebar_cooldown_ms", 50)  # Low cooldown for fast automated testing

win_engine = WindowEngine(cfg)
overlays = OverlayManager(cfg)
action_mgr = ActionManager(win_engine, overlays, cfg)
recognizer = TitlebarGestureRecognizer(win_engine, overlays, cfg, action_mgr)

monitors = win_engine.get_all_monitors()
if not monitors:
    print("FAIL: No active display monitors found!")
    sys.exit(1)
mon = monitors[0]
print(f"Primary monitor work area: {mon.work_x},{mon.work_y} {mon.work_w}x{mon.work_h}")

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

# 2. Launch real Notepad test window
print("\n[Setup] Launching fresh Notepad process for gesture target...")
test_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md")
proc = subprocess.Popen(["notepad.exe", test_file])
time.sleep(1.2)

notepad_hwnd = None
for i in range(25):
    h = user32.FindWindowW("Notepad", None)
    if h and user32.IsWindow(h):
        notepad_hwnd = h
        break
    time.sleep(0.2)

if not notepad_hwnd:
    # Try finding any window with class 'Notepad' via EnumWindows
    def enum_notepad(h, lp):
        global notepad_hwnd
        cls = win_engine.get_window_class_name(h)
        if cls == "Notepad":
            notepad_hwnd = h
            return False
        return True
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(WNDENUMPROC(enum_notepad), 0)

if not notepad_hwnd:
    print("FAIL: Could not locate Notepad test window HWND!")
    try:
        proc.terminate()
    except Exception:
        pass
    sys.exit(1)

title = win_engine.get_window_title(notepad_hwnd)
print(f"[Setup] Target Notepad found: HWND={hex(notepad_hwnd)} ('{title}')")

# Ensure Notepad is visible, restored, and brought to top
user32.ShowWindow(notepad_hwnd, SW_RESTORE)
user32.SetForegroundWindow(notepad_hwnd)
time.sleep(0.3)


def reset_notepad_pos(w=600, h=450):
    """Positions Notepad in center of screen as a normal floating window."""
    user32.ShowWindow(notepad_hwnd, SW_RESTORE)
    time.sleep(0.2)
    cx = mon.work_x + (mon.work_w - w) // 2
    cy = mon.work_y + (mon.work_h - h) // 2
    user32.SetWindowPos(notepad_hwnd, 0, cx, cy, w, h, 0x0040)
    time.sleep(0.3)
    user32.SetForegroundWindow(notepad_hwnd)
    time.sleep(0.2)


def get_titlebar_and_off_coords():
    """Computes title bar and off-titlebar (client area) coordinates for Notepad."""
    r = RECT()
    user32.GetWindowRect(notepad_hwnd, ctypes.byref(r))
    sm_cycaption = user32.GetSystemMetrics(4)  # SM_CYCAPTION

    tb_x = r.left + 80
    tb_y = r.top + max(8, sm_cycaption // 2)

    off_x = r.left + 80
    off_y = r.top + sm_cycaption + 60

    return (tb_x, tb_y), (off_x, off_y), r


def feed_swipe(dx_total: float, dy_total: float, cursor_pos: tuple, num_steps: int = 6):
    """Injects synthetic two-finger contact frames through TitlebarGestureRecognizer."""
    recognizer.reset()
    # Contact frame 0: Touch down
    c1 = TouchContact(id=0, x=0.50, y=0.50, tip_switch=True)
    c2 = TouchContact(id=1, x=0.60, y=0.50, tip_switch=True)
    recognizer.process_frame(2, [c1, c2], cursor_pos=cursor_pos)

    # Movement frames
    for s in range(1, num_steps + 1):
        frac = s / float(num_steps)
        c1 = TouchContact(id=0, x=0.50 + (dx_total * frac), y=0.50 + (dy_total * frac), tip_switch=True)
        c2 = TouchContact(id=1, x=0.60 + (dx_total * frac), y=0.50 + (dy_total * frac), tip_switch=True)
        recognizer.process_frame(2, [c1, c2], cursor_pos=cursor_pos)

    # Release frame: All fingers lifted
    recognizer.process_frame(0, [], cursor_pos=cursor_pos)
    time.sleep(0.5)


results = {}
half_w = mon.work_w // 2
half_h = mon.work_h // 2

# Verify WM_NCHITTEST titlebar detection
tb_pt, off_pt, _ = get_titlebar_and_off_coords()
lparam_tb = (tb_pt[0] & 0xFFFF) | ((tb_pt[1] & 0xFFFF) << 16)
lparam_off = (off_pt[0] & 0xFFFF) | ((off_pt[1] & 0xFFFF) << 16)
hit_tb = user32.SendMessageW(notepad_hwnd, WM_NCHITTEST, 0, lparam_tb)
hit_off = user32.SendMessageW(notepad_hwnd, WM_NCHITTEST, 0, lparam_off)

print(f"[Verification] Hit test at title bar {tb_pt}: {hit_tb} (HTCAPTION={HTCAPTION})")
print(f"[Verification] Hit test at client area {off_pt}: {hit_off} (HTCLIENT={1})")
if hit_tb != HTCAPTION:
    print(f"WARNING: WM_NCHITTEST did not return HTCAPTION at {tb_pt}. Retrying with root ancestor...")

# =========================================================================
# TEST 1: Swipe LEFT on Title Bar -> Snap Left Half (1/2)
# =========================================================================
print("\n--- Test 1: Two-Finger Swipe LEFT on Title Bar -> Snap Left Half ---")
reset_notepad_pos()
tb_pt, _, _ = get_titlebar_and_off_coords()
feed_swipe(dx_total=-0.14, dy_total=0.0, cursor_pos=tb_pt)

r1 = RECT()
user32.GetWindowRect(notepad_hwnd, ctypes.byref(r1))
print(f"  Rect after Swipe Left: ({r1.left}, {r1.top}, {r1.width}, {r1.height})")
is_left_half = (abs(r1.left - mon.work_x) <= 24 and abs(r1.width - half_w) <= 32)
results["swipe_left_half"] = is_left_half
print(f"  RESULT: {'PASS' if is_left_half else 'FAIL'}")

# =========================================================================
# TEST 2: Swipe RIGHT on Title Bar -> Snap Right Half (1/2)
# =========================================================================
print("\n--- Test 2: Two-Finger Swipe RIGHT on Title Bar -> Snap Right Half ---")
reset_notepad_pos()
tb_pt, _, _ = get_titlebar_and_off_coords()
feed_swipe(dx_total=+0.14, dy_total=0.0, cursor_pos=tb_pt)

r2 = RECT()
user32.GetWindowRect(notepad_hwnd, ctypes.byref(r2))
print(f"  Rect after Swipe Right: ({r2.left}, {r2.top}, {r2.width}, {r2.height})")
right_x = mon.work_x + half_w
is_right_half = (abs(r2.left - right_x) <= 32 and abs(r2.width - half_w) <= 32)
results["swipe_right_half"] = is_right_half
print(f"  RESULT: {'PASS' if is_right_half else 'FAIL'}")

# =========================================================================
# TEST 3: Swipe UP on Title Bar -> Maximize Window
# =========================================================================
print("\n--- Test 3: Two-Finger Swipe UP on Title Bar -> Maximize Window ---")
reset_notepad_pos()
tb_pt, _, _ = get_titlebar_and_off_coords()
feed_swipe(dx_total=0.0, dy_total=-0.14, cursor_pos=tb_pt)

style = user32.GetWindowLongW(notepad_hwnd, -16)  # GWL_STYLE
is_maximized = bool(style & 0x01000000)           # WS_MAXIMIZE
print(f"  Is Maximized (WS_MAXIMIZE): {is_maximized}")
results["swipe_up_maximize"] = is_maximized
print(f"  RESULT: {'PASS' if is_maximized else 'FAIL'}")

# =========================================================================
# TEST 4: Swipe DOWN on Title Bar -> Minimize Window
# =========================================================================
print("\n--- Test 4: Two-Finger Swipe DOWN on Title Bar -> Minimize Window ---")
# Reset window to floating position
reset_notepad_pos()
tb_pt, _, _ = get_titlebar_and_off_coords()
feed_swipe(dx_total=0.0, dy_total=+0.14, cursor_pos=tb_pt)

is_minimized = bool(user32.IsIconic(notepad_hwnd))
print(f"  Is Minimized (IsIconic): {is_minimized}")
results["swipe_down_minimize"] = is_minimized
print(f"  RESULT: {'PASS' if is_minimized else 'FAIL'}")

# Restore window for subsequent tests
user32.ShowWindow(notepad_hwnd, SW_RESTORE)
time.sleep(0.3)

# =========================================================================
# TEST 5: Diagonal Swipe UP-LEFT -> Snap Top-Left Quarter
# =========================================================================
print("\n--- Test 5: Two-Finger Diagonal Swipe UP-LEFT -> Snap Top-Left Quarter ---")
reset_notepad_pos()
tb_pt, _, _ = get_titlebar_and_off_coords()
feed_swipe(dx_total=-0.11, dy_total=-0.11, cursor_pos=tb_pt)

r5 = RECT()
user32.GetWindowRect(notepad_hwnd, ctypes.byref(r5))
print(f"  Rect after Diagonal Up-Left: ({r5.left}, {r5.top}, {r5.width}, {r5.height})")
is_top_left = (
    abs(r5.left - mon.work_x) <= 24 and
    abs(r5.top - mon.work_y) <= 24 and
    abs(r5.width - half_w) <= 32 and
    abs(r5.height - half_h) <= 32
)
results["swipe_diagonal_up_left"] = is_top_left
print(f"  RESULT: {'PASS' if is_top_left else 'FAIL'}")

# =========================================================================
# TEST 6: Diagonal Swipe DOWN-RIGHT -> Snap Bottom-Right Quarter
# =========================================================================
print("\n--- Test 6: Two-Finger Diagonal Swipe DOWN-RIGHT -> Snap Bottom-Right Quarter ---")
reset_notepad_pos()
tb_pt, _, _ = get_titlebar_and_off_coords()
feed_swipe(dx_total=+0.11, dy_total=+0.11, cursor_pos=tb_pt)

r6 = RECT()
user32.GetWindowRect(notepad_hwnd, ctypes.byref(r6))
print(f"  Rect after Diagonal Down-Right: ({r6.left}, {r6.top}, {r6.width}, {r6.height})")
bottom_y = mon.work_y + half_h
is_bottom_right = (
    abs(r6.left - right_x) <= 32 and
    abs(r6.top - bottom_y) <= 32 and
    abs(r6.width - half_w) <= 32 and
    abs(r6.height - half_h) <= 32
)
results["swipe_diagonal_down_right"] = is_bottom_right
print(f"  RESULT: {'PASS' if is_bottom_right else 'FAIL'}")

# =========================================================================
# TEST 7: Swipe starting OFF Title Bar (Client Area) -> NO ACTION
# =========================================================================
print("\n--- Test 7: Swipe starting OFF Title Bar -> NO ACTION ---")
reset_notepad_pos(w=520, h=380)
_, off_pt, r_before = get_titlebar_and_off_coords()
print(f"  Rect Before (Client area swipe): ({r_before.left}, {r_before.top}, {r_before.width}, {r_before.height})")

# Swipe left while cursor is inside client area
feed_swipe(dx_total=-0.14, dy_total=0.0, cursor_pos=off_pt)

r_after = RECT()
user32.GetWindowRect(notepad_hwnd, ctypes.byref(r_after))
print(f"  Rect After:  ({r_after.left}, {r_after.top}, {r_after.width}, {r_after.height})")

no_change = (
    abs(r_after.left - r_before.left) <= 4 and
    abs(r_after.top - r_before.top) <= 4 and
    abs(r_after.width - r_before.width) <= 4 and
    abs(r_after.height - r_before.height) <= 4 and
    not bool(user32.IsIconic(notepad_hwnd))
)
results["off_titlebar_ignored"] = no_change
print(f"  Ignored Safely: {no_change}")
print(f"  RESULT: {'PASS' if no_change else 'FAIL'}")

# =========================================================================
# Cleanup & Summary
# =========================================================================
try:
    user32.PostMessageW(notepad_hwnd, WM_CLOSE, 0, 0)
except Exception:
    pass

overlays.stop()

print("\n==========================================================================")
print("                   TITLE BAR GESTURE TEST RESULTS")
print("==========================================================================")
all_passed = True
for name, passed in results.items():
    status = "PASS" if passed else "FAIL"
    if not passed:
        all_passed = False
    print(f"  {name:28}: {status}")

print(f"\nOverall Result: {'ALL TESTS PASSED' if all_passed else 'SOME TESTS FAILED'}")
print("==========================================================================")

if not all_passed:
    sys.exit(1)
sys.exit(0)
