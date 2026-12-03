"""
hotkeys.py - Ultra-Reliable Win32 Low-Level Keyboard Hook (WH_KEYBOARD_LL) & Chord Router.

ARCHITECTURAL PRINCIPLES & WINDOWS SECURITY LIMITS:
-----------------------------------------------------------------------------
1. Primary Input Path (WH_KEYBOARD_LL):
   Installed via SetWindowsHookExW(WH_KEYBOARD_LL, ...) on a dedicated message-pump
   thread attached to the interactive input desktop. It intercepts hardware and
   driver keystrokes (such as Windows Touchpad Advanced Gestures custom shortcuts)
   at the earliest user-mode stage.
   When a full chord matches:
     - Dispatches the associated action(s) asynchronously.
     - SWALLOWS the completing keydown by returning non-zero without calling CallNextHookEx.
     - Sensibly suppresses remaining keyups of the chord (trigger key and active modifiers)
       so no orphan Alt-up or keys reach foreground applications (e.g. preventing Notepad
       text pollution, menu activation, or dictation popups).
   Non-matching keys pass through instantly via CallNextHookEx with zero added latency.

2. Fallback Path (RegisterHotKey):
   Attempts RegisterHotKey for all chords on startup. If another running application
   has already claimed a chord (e.g. Win32 Error 1409: ERROR_HOTKEY_ALREADY_REGISTERED),
   it logs the exact conflict and records it for display in the Settings UI.

3. HARD WINDOWS SECURITY BOUNDARIES (BY OS DESIGN):
   - Ctrl+Alt+Del (SAS / Secure Attention Sequence):
     Handled exclusively by the Windows kernel (win32k.sys) and Winlogon. User-mode hooks
     are deliberately bypassed by Windows security architecture.
   - Win+L (Workstation Lock):
     Reserved exclusively by Windows kernel for LockWorkStation.
   - Secure Desktop (UAC & Logon):
     UAC consent prompts and logon/lock screens run in a separate desktop ("Winlogon").
     All standard user applications and hooks are isolated from the Secure Desktop.
   - UIPI (User Interface Privilege Isolation):
     Under Windows Integrity Mechanism, a non-elevated application cannot inject into or
     intercept input when an elevated (Administrator) window has focus. To manage elevated
     windows, TrackpadGestureTray must be run elevated ("Run as administrator").
-----------------------------------------------------------------------------
"""

import sys
import time
import threading
import traceback
import ctypes
from ctypes import wintypes
from typing import Dict, List, Set, Optional, Callable, Tuple

from actions import ActionManager
from config import ConfigManager
from window_engine import attach_thread_to_input_desktop

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32

# Win32 Constants
WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
WM_QUIT = 0x0012
WM_HOTKEY = 0x0312

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Virtual Key Sets for Modifiers
CTRL_VKS = {0x11, 0xA2, 0xA3}   # VK_CONTROL, VK_LCONTROL, VK_RCONTROL
ALT_VKS = {0x12, 0xA4, 0xA5}    # VK_MENU, VK_LMENU, VK_RMENU
SHIFT_VKS = {0x10, 0xA0, 0xA1}  # VK_SHIFT, VK_LSHIFT, VK_RSHIFT
WIN_VKS = {0x5B, 0x5C}          # VK_LWIN, VK_RWIN
ALL_MODIFIER_VKS = CTRL_VKS | ALT_VKS | SHIFT_VKS | WIN_VKS

# Win32 Virtual Key Lookup Table
VK_MAP: Dict[str, int] = {
    "left": 0x25,
    "up": 0x26,
    "right": 0x27,
    "down": 0x28,
    "space": 0x20,
    "page up": 0x21,
    "pageup": 0x21,
    "page down": 0x22,
    "pagedown": 0x22,
    "home": 0x24,
    "end": 0x23,
    "tab": 0x09,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "backspace": 0x08,
    "delete": 0x2E,
    "insert": 0x2D,
}
# Letters A-Z
for c in range(ord('a'), ord('z') + 1):
    VK_MAP[chr(c)] = 0x41 + (c - ord('a'))
# Digits 0-9
for n in range(0, 10):
    VK_MAP[str(n)] = 0x30 + n
# Function keys F1-F24
for f in range(1, 25):
    VK_MAP[f"f{f}"] = 0x70 + (f - 1)


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_ulonglong)
    ]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_longlong, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

# Configure 64-bit explicit Win32 signatures
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HMODULE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HHOOK

user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
user32.UnhookWindowsHookEx.restype = wintypes.BOOL

user32.CallNextHookEx.argtypes = [wintypes.HHOOK, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_longlong

user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
user32.RegisterHotKey.restype = wintypes.BOOL

user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL


class ChordDefinition:
    """Represents a configured shortcut chord."""
    def __init__(self, name: str, req_ctrl: bool, req_alt: bool, req_shift: bool, req_win: bool, trigger_vk: int, actions: List[str]):
        self.name = name
        self.req_ctrl = req_ctrl
        self.req_alt = req_alt
        self.req_shift = req_shift
        self.req_win = req_win
        self.trigger_vk = trigger_vk
        self.actions = actions

    def matches(self, has_ctrl: bool, has_alt: bool, has_shift: bool, has_win: bool, vk: int) -> bool:
        return (
            vk == self.trigger_vk and
            has_ctrl == self.req_ctrl and
            has_alt == self.req_alt and
            has_shift == self.req_shift and
            has_win == self.req_win
        )

    def __repr__(self):
        return f"<Chord '{self.name}' vk={hex(self.trigger_vk)} C={self.req_ctrl} A={self.req_alt} S={self.req_shift} W={self.req_win}>"


def parse_chord(hotkey_str: str, actions: List[str]) -> Optional[ChordDefinition]:
    """Parses a chord string (e.g. 'ctrl+alt+shift+left') into a ChordDefinition."""
    parts = [p.strip().lower() for p in hotkey_str.split("+")]
    req_ctrl = False
    req_alt = False
    req_shift = False
    req_win = False
    trigger_vk = 0

    for p in parts:
        if p in ("ctrl", "control"):
            req_ctrl = True
        elif p in ("alt", "menu"):
            req_alt = True
        elif p == "shift":
            req_shift = True
        elif p in ("win", "windows", "super"):
            req_win = True
        else:
            trigger_vk = VK_MAP.get(p, 0)

    if trigger_vk == 0:
        return None

    return ChordDefinition(
        name=hotkey_str.lower().strip(),
        req_ctrl=req_ctrl,
        req_alt=req_alt,
        req_shift=req_shift,
        req_win=req_win,
        trigger_vk=trigger_vk,
        actions=actions
    )


class HotkeyManager:
    """
    Primary Global Input Router using Win32 WH_KEYBOARD_LL low-level hook.
    Detects full configured chords, executes mapped actions, and swallows
    the key events so foreground applications never receive them.
    Also tests and logs any RegisterHotKey conflicts.
    """

    def __init__(self, action_manager: ActionManager, config_manager: ConfigManager):
        self.action_manager = action_manager
        self.config = config_manager

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._hook: Optional[int] = None
        self._lock = threading.Lock()

        # Configured chords
        self._chords: List[ChordDefinition] = []
        self._chords_by_trigger: Dict[int, List[ChordDefinition]] = {}

        # Live modifier state tracking
        self._ctrl_down = False
        self._alt_down = False
        self._shift_down = False
        self._win_down = False

        # Key suppression set for clean swallowing
        self._suppress_keyups: Set[int] = set()

        # RegisterHotKey fallback tracking & conflicts
        self._fallback_ids: List[int] = []
        self._conflicts: Dict[str, str] = {}

        # Keep C callback reference alive
        self._hook_proc_ref = HOOKPROC(self._low_level_keyboard_proc)

    def start(self):
        """Starts the low-level keyboard hook thread and checks RegisterHotKey fallback."""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._build_chord_tables()
            self._check_register_hotkey_conflicts()

            ready_event = threading.Event()
            self._thread = threading.Thread(
                target=self._run_hook_loop,
                args=(ready_event,),
                name="LLKeyboardHookThread",
                daemon=True
            )
            self._thread.start()
            ready_event.wait(timeout=2.0)
            print(f"[HotkeyManager] WH_KEYBOARD_LL low-level keyboard hook active: Hooking {len(self._chords)} configured chords.")

    def stop(self):
        """Uninstalls low-level keyboard hook and releases thread message pump."""
        with self._lock:
            if not self._running:
                return
            self._running = False

            if self._thread_id:
                try:
                    user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
                except Exception:
                    pass

            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)

            self._thread = None
            self._thread_id = None
            self._hook = None

            # Clean fallback hotkeys
            for hid in self._fallback_ids:
                try:
                    user32.UnregisterHotKey(None, hid)
                except Exception:
                    pass
            self._fallback_ids.clear()
            print("[HotkeyManager] Unregistered low-level keyboard hook and fallback hotkeys.")

    def reload(self):
        """Reloads chord configuration dynamically from active profile."""
        self.stop()
        self.start()

    def get_conflicts(self) -> Dict[str, str]:
        """Returns detected RegisterHotKey conflict records."""
        return dict(self._conflicts)

    # --- Chord Configuration Parsing ---

    def _build_chord_tables(self):
        """Builds lookup structures from the active configuration profile."""
        slots = self.config.get_hotkey_slots()
        self._chords.clear()
        self._chords_by_trigger.clear()

        for hotkey_str, action_list in slots.items():
            if not hotkey_str or not action_list:
                continue
            actions = [action_list] if isinstance(action_list, str) else list(action_list)
            chord = parse_chord(hotkey_str, actions)
            if chord:
                self._chords.append(chord)
                self._chords_by_trigger.setdefault(chord.trigger_vk, []).append(chord)

    def _check_register_hotkey_conflicts(self):
        """
        Attempts RegisterHotKey on each chord as fallback and logs conflicts.
        Per requirement (2): on startup detect and LOG any RegisterHotKey failures
        listing exactly which combos failed as already-registered by another app.
        """
        self._conflicts.clear()
        self._fallback_ids.clear()

        hid = 1
        for chord in self._chords:
            mods = 0
            if chord.req_ctrl:
                mods |= MOD_CONTROL
            if chord.req_alt:
                mods |= MOD_ALT
            if chord.req_shift:
                mods |= MOD_SHIFT
            if chord.req_win:
                mods |= MOD_WIN

            res = user32.RegisterHotKey(None, hid, mods | MOD_NOREPEAT, chord.trigger_vk)
            if res:
                self._fallback_ids.append(hid)
                hid += 1
            else:
                err = ctypes.GetLastError()
                err_msg = f"Win32 Error {err} (Already registered by another app)"
                self._conflicts[chord.name] = err_msg
                print(f"[HotkeyManager] RegisterHotKey CONFLICT for chord '{chord.name}': {err_msg}")

        if not self._conflicts:
            print("[HotkeyManager] RegisterHotKey fallback verification: All combos registered without conflict.")
        else:
            print(f"[HotkeyManager] RegisterHotKey conflicts logged for {len(self._conflicts)} combos.")

    # --- Low-Level Hook Thread & Message Pump ---

    def _run_hook_loop(self, ready_event: threading.Event):
        """Installs WH_KEYBOARD_LL hook on interactive desktop and pumps messages."""
        attach_thread_to_input_desktop()
        self._thread_id = kernel32.GetCurrentThreadId()

        # Install global low-level keyboard hook
        self._hook = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL,
            self._hook_proc_ref,
            None,
            0
        )
        if not self._hook:
            err = ctypes.GetLastError()
            print(f"[HotkeyManager] CRITICAL: Failed to install WH_KEYBOARD_LL hook (Error {err})!")
        else:
            print(f"[HotkeyManager] Hook handle: {hex(self._hook)}")

        ready_event.set()

        # Standard message pump required for WH_KEYBOARD_LL dispatching
        msg = wintypes.MSG()
        while self._running:
            res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if res <= 0:
                break
            if msg.message == WM_QUIT:
                break
            elif msg.message == WM_HOTKEY:
                # Handle fallback WM_HOTKEY if low-level hook was bypassed
                hid = msg.wParam
                if 1 <= hid <= len(self._chords):
                    chord = self._chords[hid - 1]
                    self._dispatch_chord(chord)
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None

    # --- Hook Callback (Ultra-Fast < 0.5ms Evaluation) ---

    def _low_level_keyboard_proc(self, nCode: int, wParam: int, lParam: int) -> int:
        """
        Low-level keyboard hook callback.
        Fast evaluation: inspects modifier state, checks trigger keys against chords,
        swallows matching chords (returns 1), and passes non-matching keys immediately.
        """
        if nCode == 0 and lParam:
            try:
                p_kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                vk = p_kb.vkCode
                is_down = (wParam == WM_KEYDOWN or wParam == WM_SYSKEYDOWN)
                is_up = (wParam == WM_KEYUP or wParam == WM_SYSKEYUP)

                # 1. Update internal modifier tracking
                if vk in CTRL_VKS:
                    self._ctrl_down = is_down
                elif vk in ALT_VKS:
                    self._alt_down = is_down
                elif vk in SHIFT_VKS:
                    self._shift_down = is_down
                elif vk in WIN_VKS:
                    self._win_down = is_down

                # 2. Check keyup suppression for swallowed chords
                if is_up:
                    if vk in self._suppress_keyups:
                        self._suppress_keyups.remove(vk)
                        return 1  # SWALLOW keyup of completed chord!

                # 3. Check trigger keydown against configured chords
                if is_down and vk not in ALL_MODIFIER_VKS:
                    candidate_chords = self._chords_by_trigger.get(vk)
                    if candidate_chords:
                        # Evaluate modifier states combining hook tracking + GetAsyncKeyState
                        has_ctrl = self._ctrl_down or bool(user32.GetAsyncKeyState(0x11) & 0x8000)
                        has_alt = self._alt_down or bool(user32.GetAsyncKeyState(0x12) & 0x8000)
                        has_shift = self._shift_down or bool(user32.GetAsyncKeyState(0x10) & 0x8000)
                        has_win = self._win_down or bool((user32.GetAsyncKeyState(0x5B) | user32.GetAsyncKeyState(0x5C)) & 0x8000)

                        for chord in candidate_chords:
                            if chord.matches(has_ctrl, has_alt, has_shift, has_win, vk):
                                # >>> CHORD MATCHED! <<<
                                # A. Dispatch actions asynchronously
                                self._dispatch_chord(chord)

                                # B. Suppress keyups of the trigger key and chord modifiers
                                self._suppress_keyups.add(vk)
                                if chord.req_alt:
                                    self._suppress_keyups.update(ALT_VKS)
                                if chord.req_ctrl:
                                    self._suppress_keyups.update(CTRL_VKS)
                                if chord.req_shift:
                                    self._suppress_keyups.update(SHIFT_VKS)

                                # C. SWALLOW the trigger keydown (do not call CallNextHookEx)
                                return 1

            except Exception as e:
                print(f"[HotkeyManager] Hook callback error: {e}")

        # Pass through all non-matching keys instantly
        return user32.CallNextHookEx(self._hook, nCode, wParam, lParam)

    def _dispatch_chord(self, chord: ChordDefinition):
        """Executes action sequence safely in a dedicated worker thread."""
        threading.Thread(
            target=self._execute_chord_actions,
            args=(chord,),
            daemon=True,
            name=f"Chord-{chord.name}"
        ).start()

    def _execute_chord_actions(self, chord: ChordDefinition):
        try:
            self.action_manager.execute_sequence(chord.actions)
        except Exception as e:
            print(f"[HotkeyManager] Error executing chord '{chord.name}': {e}")
            traceback.print_exc()

    @property
    def is_active(self) -> bool:
        return self._running and self._hook is not None
