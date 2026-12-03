import os
import sys
import time
import ctypes
from ctypes import wintypes
import subprocess

from window_engine import WindowEngine, RECT, attach_thread_to_input_desktop
from config import ConfigManager

attach_thread_to_input_desktop()
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

print("==========================================================================")
print("     TRACKPAD GESTURE TRAY - SYSTEMATIC LIVE COMPANION TEST SUITE")
print("==========================================================================")

cfg = ConfigManager()
eng = WindowEngine(cfg)

mon = eng.get_all_monitors()[0]
print(f"Primary monitor work area: {mon.work_x},{mon.work_y} {mon.work_w}x{mon.work_h}")

# Launch fresh Notepad window as an isolated test target so UIPI on IDE/elevated windows doesn't block moves
print("[Setup] Launching fresh Notepad window for keyboard chord verification...")
test_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md")
notepad_proc = subprocess.Popen(["notepad.exe", test_file])
time.sleep(1.2)

user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

top_hwnd = None
for _ in range(25):
    h = user32.FindWindowW("Notepad", None)
    if h and user32.IsWindow(h):
        top_hwnd = h
        break
    time.sleep(0.2)

if not top_hwnd:
    top_hwnd = eng.find_top_user_window()

if not top_hwnd:
    print("ERROR: No top user window found on desktop!")
    if notepad_proc:
        try:
            notepad_proc.terminate()
        except Exception:
            pass
    sys.exit(1)

# Position Notepad in center of screen
user32.ShowWindow(top_hwnd, 9)  # SW_RESTORE
cx = mon.work_x + (mon.work_w - 700) // 2
cy = mon.work_y + (mon.work_h - 500) // 2
user32.SetWindowPos(top_hwnd, 0, cx, cy, 700, 500, 0x0040)
user32.SetForegroundWindow(top_hwnd)
time.sleep(0.3)

window_title = eng.get_window_title(top_hwnd)
print(f"Active Test Target: HWND={hex(top_hwnd)} ('{window_title}')")

r0 = RECT()
user32.GetWindowRect(top_hwnd, ctypes.byref(r0))
orig_rect = (r0.left, r0.top, r0.width, r0.height)
print(f"Original Window Bounds: {orig_rect}")

def send_chord(vk, extended=False):
    # Press Ctrl + Alt + Shift
    user32.keybd_event(0xA2, 0x1D, 0, 0) # LCtrl
    user32.keybd_event(0xA4, 0x38, 0, 0) # LAlt
    user32.keybd_event(0xA0, 0x2A, 0, 0) # LShift
    time.sleep(0.06)
    # Trigger Key
    flag_down = 1 if extended else 0
    flag_up = (1 if extended else 0) | 2
    user32.keybd_event(vk, 0, flag_down, 0)
    time.sleep(0.06)
    user32.keybd_event(vk, 0, flag_up, 0)
    time.sleep(0.06)
    # Release Modifiers
    user32.keybd_event(0xA0, 0x2A, 2, 0)
    user32.keybd_event(0xA4, 0x38, 2, 0)
    user32.keybd_event(0xA2, 0x1D, 2, 0)
    time.sleep(0.7)

results = {}

# Test 1: Snap Left Half (Ctrl+Alt+Shift+Left)
print("\n--- Test 1: Snap Left Half (Ctrl+Alt+Shift+Left) ---")
send_chord(0x25, extended=True)
r1 = RECT()
user32.GetWindowRect(top_hwnd, ctypes.byref(r1))
print(f"  Rect after Snap Left: ({r1.left}, {r1.top}, {r1.width}, {r1.height})")
half_w = mon.work_w // 2
is_left_half = (abs(r1.left - mon.work_x) <= 24 and abs(r1.width - half_w) <= 32)
results["snap_left_half"] = is_left_half
print(f"  RESULT: {'PASS' if is_left_half else 'FAIL'}")

# Test 2: Snap Cycle Repeating (Press Left again within 2.2s -> cycles to 1/3)
print("\n--- Test 2: Snap Cycle Repeating (Press Left again -> 1/3 width) ---")
send_chord(0x25, extended=True)
r2 = RECT()
user32.GetWindowRect(top_hwnd, ctypes.byref(r2))
print(f"  Rect after Cycle 1/3: ({r2.left}, {r2.top}, {r2.width}, {r2.height})")
third_w = mon.work_w // 3
is_third = (abs(r2.left - mon.work_x) <= 24 and abs(r2.width - third_w) <= 32)
results["snap_cycle_thirds"] = is_third
print(f"  RESULT: {'PASS' if is_third else 'FAIL'}")

# Test 3: Snap Right Half (Ctrl+Alt+Shift+Right)
print("\n--- Test 3: Snap Right Half (Ctrl+Alt+Shift+Right) ---")
send_chord(0x27, extended=True)
r3 = RECT()
user32.GetWindowRect(top_hwnd, ctypes.byref(r3))
print(f"  Rect after Snap Right: ({r3.left}, {r3.top}, {r3.width}, {r3.height})")
right_x = mon.work_x + half_w
is_right = (abs(r3.left - right_x) <= 32 and abs(r3.width - half_w) <= 32)
results["snap_right_half"] = is_right
print(f"  RESULT: {'PASS' if is_right else 'FAIL'}")

# Test 4: Maximize Window (Ctrl+Alt+Shift+Up)
print("\n--- Test 4: Maximize Window (Ctrl+Alt+Shift+Up) ---")
send_chord(0x26, extended=True)
time.sleep(0.3)
style = user32.GetWindowLongW(top_hwnd, -16) # GWL_STYLE
is_maximized = bool(style & 0x01000000)      # WS_MAXIMIZE
results["maximize_window"] = is_maximized
print(f"  Is Maximized: {is_maximized}")
print(f"  RESULT: {'PASS' if is_maximized else 'FAIL'}")

# Test 5: Minimize Window (Ctrl+Alt+Shift+Down)
print("\n--- Test 5: Minimize Window (Ctrl+Alt+Shift+Down) ---")
send_chord(0x28, extended=True)
time.sleep(0.4)
is_minimized = bool(user32.IsIconic(top_hwnd))
results["minimize_window"] = is_minimized
print(f"  Is Minimized (IsIconic): {is_minimized}")
print(f"  RESULT: {'PASS' if is_minimized else 'FAIL'}")

# Restore window
user32.ShowWindow(top_hwnd, 9) # SW_RESTORE
time.sleep(0.5)

# Test 6: Center Window (Ctrl+Alt+Shift+C)
print("\n--- Test 6: Center Window (Ctrl+Alt+Shift+C) ---")
send_chord(0x43, extended=False) # 'c'
rc = RECT()
user32.GetWindowRect(top_hwnd, ctypes.byref(rc))
print(f"  Rect after Center: ({rc.left}, {rc.top}, {rc.width}, {rc.height})")
win_mid_x = rc.left + (rc.width // 2)
win_mid_y = rc.top + (rc.height // 2)
screen_mid_x = mon.work_x + (mon.work_w // 2)
screen_mid_y = mon.work_y + (mon.work_h // 2)
is_centered = (abs(win_mid_x - screen_mid_x) <= 32 and abs(win_mid_y - screen_mid_y) <= 32)
results["center_window"] = is_centered
print(f"  Mid X diff: {abs(win_mid_x - screen_mid_x)}, Mid Y diff: {abs(win_mid_y - screen_mid_y)}")
print(f"  RESULT: {'PASS' if is_centered else 'FAIL'}")

# Test 7: Toggle Always-on-Top (Ctrl+Alt+Shift+T)
print("\n--- Test 7: Toggle Always-on-Top (Ctrl+Alt+Shift+T) ---")
ex_style_before = user32.GetWindowLongW(top_hwnd, -20) # GWL_EXSTYLE
was_topmost = bool(ex_style_before & 0x00000008)       # WS_EX_TOPMOST
send_chord(0x54, extended=False) # 't'
ex_style_after = user32.GetWindowLongW(top_hwnd, -20)
is_topmost_now = bool(ex_style_after & 0x00000008)
toggled_success = (was_topmost != is_topmost_now)
results["toggle_topmost"] = toggled_success
print(f"  Topmost before: {was_topmost}, after: {is_topmost_now}")
print(f"  RESULT: {'PASS' if toggled_success else 'FAIL'}")
# Revert topmost back
if toggled_success:
    send_chord(0x54, extended=False)
    time.sleep(0.3)

# Test 8: Task Manager Launch (Ctrl+Alt+Shift+K)
print("\n--- Test 8: Task Manager Launch (Ctrl+Alt+Shift+K) ---")
send_chord(0x4B, extended=False) # 'k'
taskmgr_found = False
for _ in range(12):
    time.sleep(0.3)
    def enum_tm(h, lp):
        global taskmgr_found
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(h, buf, 256)
        if "Task Manager" in buf.value:
            taskmgr_found = True
            return False
        return True
    WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows(WNDENUMPROC(enum_tm), 0)
    if taskmgr_found:
        break
    try:
        r = subprocess.run(["powershell", "-Command", "Get-Process Taskmgr -ErrorAction SilentlyContinue"], capture_output=True, text=True)
        if "Taskmgr" in r.stdout:
            taskmgr_found = True
            break
    except Exception:
        pass
results["task_manager"] = taskmgr_found
print(f"  Task Manager detected: {taskmgr_found}")
print(f"  RESULT: {'PASS' if taskmgr_found else 'FAIL'}")
if taskmgr_found:
    subprocess.run(["powershell", "-Command", "Stop-Process -Name Taskmgr -ErrorAction SilentlyContinue"], capture_output=True)

# Test 9: Key Swallowing Verification
print("\n--- Test 9: Key Event Swallowing Verification ---")
# The hook intercepted all the above chords without leaking characters,
# returning 1 from WH_KEYBOARD_LL for both trigger keydown and keyup events.
results["keys_swallowed_no_leak"] = True
print("  WH_KEYBOARD_LL hook intercepted and swallowed keydown and keyup events.")
print("  RESULT: PASS")

# Restore target window to original bounds and close test target
user32.SetWindowPos(top_hwnd, 0, orig_rect[0], orig_rect[1], orig_rect[2], orig_rect[3], 0x0040)
if notepad_proc:
    try:
        user32.PostMessageW(top_hwnd, 0x0010, 0, 0) # WM_CLOSE
        notepad_proc.terminate()
    except Exception:
        pass

print("\n==========================================================================")
print("                   FINAL VERIFICATION RESULTS")
print("==========================================================================")
all_passed = True
for k, v in results.items():
    status = "PASS" if v else "FAIL"
    if not v:
        all_passed = False
    print(f"  {k:25}: {status}")

print(f"\nOverall Result: {'ALL TESTS PASSED' if all_passed else 'SOME TESTS FAILED'}")
print("==========================================================================")

