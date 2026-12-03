"""
actions.py - Central Action Registry and Dispatcher for TrackpadGestureTray.
Implements:
- Grid Snapping & Window Placement (via WindowEngine).
- System Volume Up, Volume Down, Volume Mute.
- Screen Brightness Up / Down.
- Lock Workstation, Snipping Tool, Emoji Panel, Task Manager.
- Mouse Middle Click at Pointer (touchpad tap gesture).
- Close Window (WM_CLOSE), Toggle Fullscreen (F11).
- Visual feedback via OverlayManager HUD Toast.
"""

import os
import sys
import time
import subprocess
import ctypes
from typing import Optional, Callable, Dict, Any

from window_engine import WindowEngine
from overlays import OverlayManager

user32 = ctypes.windll.user32

# Win32 Virtual Key Codes
VK_LWIN = 0x5B
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12       # Alt
VK_ESCAPE = 0x1B
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_OEM_PERIOD = 0xBE
VK_F11 = 0x7A
VK_KEY_S = 0x53

KEYEVENTF_KEYUP = 0x0002
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
WM_CLOSE = 0x0010


def send_key_combo(keys: list):
    """Simulates pressing and releasing a sequence of virtual keys."""
    for vk in keys:
        user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.02)
    for vk in reversed(keys):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)


class ActionManager:
    """Dispatches named actions and provides feedback toasts."""

    def __init__(self, window_engine: WindowEngine, overlay_manager: OverlayManager, config_manager=None):
        self.win_engine = window_engine
        self.overlays = overlay_manager
        self.config = config_manager
        self.registry: Dict[str, Dict[str, Any]] = {}
        self.execution_listeners: list = []
        self._init_registry()

    def _init_registry(self):
        self.registry = {
            # --- Grid Snap Actions ---
            "snap_left_half": {
                "name": "Snap Left Half (1/2)",
                "category": "Window Snapping",
                "desc": "Snaps window to the left half. Repeating cycles 1/2 -> 1/3 -> 2/3.",
                "func": lambda: self._handle_snap("snap_left_half")
            },
            "snap_right_half": {
                "name": "Snap Right Half (1/2)",
                "category": "Window Snapping",
                "desc": "Snaps window to the right half. Repeating cycles 1/2 -> 1/3 -> 2/3.",
                "func": lambda: self._handle_snap("snap_right_half")
            },
            "snap_top_half": {
                "name": "Snap Top Half (1/2)",
                "category": "Window Snapping",
                "desc": "Snaps window to the top half. Repeating cycles 1/2 -> 1/3 -> 2/3.",
                "func": lambda: self._handle_snap("snap_top_half")
            },
            "snap_bottom_half": {
                "name": "Snap Bottom Half (1/2)",
                "category": "Window Snapping",
                "desc": "Snaps window to the bottom half. Repeating cycles 1/2 -> 1/3 -> 2/3.",
                "func": lambda: self._handle_snap("snap_bottom_half")
            },
            "snap_top_left": {
                "name": "Snap Top-Left (Quarter)",
                "category": "Window Snapping",
                "desc": "Snaps window to the top-left quadrant.",
                "func": lambda: self._handle_snap("snap_top_left")
            },
            "snap_top_right": {
                "name": "Snap Top-Right (Quarter)",
                "category": "Window Snapping",
                "desc": "Snaps window to the top-right quadrant.",
                "func": lambda: self._handle_snap("snap_top_right")
            },
            "snap_bottom_left": {
                "name": "Snap Bottom-Left (Quarter)",
                "category": "Window Snapping",
                "desc": "Snaps window to the bottom-left quadrant.",
                "func": lambda: self._handle_snap("snap_bottom_left")
            },
            "snap_bottom_right": {
                "name": "Snap Bottom-Right (Quarter)",
                "category": "Window Snapping",
                "desc": "Snaps window to the bottom-right quadrant.",
                "func": lambda: self._handle_snap("snap_bottom_right")
            },
            "snap_left_third": {
                "name": "Snap Left Third (1/3)",
                "category": "Window Thirds",
                "desc": "Snaps window to the first column (1/3 width).",
                "func": lambda: self._handle_snap("snap_left_third")
            },
            "snap_center_third": {
                "name": "Snap Center Third (1/3)",
                "category": "Window Thirds",
                "desc": "Snaps window to the center column (1/3 width).",
                "func": lambda: self._handle_snap("snap_center_third")
            },
            "snap_right_third": {
                "name": "Snap Right Third (1/3)",
                "category": "Window Thirds",
                "desc": "Snaps window to the right column (1/3 width).",
                "func": lambda: self._handle_snap("snap_right_third")
            },
            "snap_left_two_thirds": {
                "name": "Snap Left Two-Thirds (2/3)",
                "category": "Window Thirds",
                "desc": "Snaps window across the left two columns (2/3 width).",
                "func": lambda: self._handle_snap("snap_left_two_thirds")
            },
            "snap_right_two_thirds": {
                "name": "Snap Right Two-Thirds (2/3)",
                "category": "Window Thirds",
                "desc": "Snaps window across the right two columns (2/3 width).",
                "func": lambda: self._handle_snap("snap_right_two_thirds")
            },
            "center_window": {
                "name": "Center Window",
                "category": "Window Management",
                "desc": "Centers the window with 72% width and 76% height.",
                "func": lambda: self._handle_snap("center_window")
            },

            # --- Window State & Management ---
            "maximize_window": {
                "name": "Maximize Window",
                "category": "Window Management",
                "desc": "Maximizes the active window to full screen.",
                "func": self._maximize
            },
            "minimize_window": {
                "name": "Minimize Window",
                "category": "Window Management",
                "desc": "Minimizes the active window to taskbar.",
                "func": self._minimize
            },
            "restore_window": {
                "name": "Restore Window",
                "category": "Window Management",
                "desc": "Restores window from minimized or maximized state.",
                "func": self._restore
            },
            "move_next_monitor": {
                "name": "Move to Next Monitor",
                "category": "Multi-Monitor",
                "desc": "Transfers window proportionally to the next display screen.",
                "func": self._move_next_monitor
            },
            "move_prev_monitor": {
                "name": "Move to Previous Monitor",
                "category": "Multi-Monitor",
                "desc": "Transfers window proportionally to the previous display screen.",
                "func": self._move_prev_monitor
            },
            "throw_to_pointer": {
                "name": "Throw Window to Pointer",
                "category": "Window Management",
                "desc": "Teleports window so its titlebar centers right under the cursor.",
                "func": self._throw_to_pointer
            },
            "stash_toggle": {
                "name": "Stash Window to Edge (Toggle)",
                "category": "Window Management",
                "desc": "Slides window off-screen leaving a peek tab, or restores it.",
                "func": self._stash_toggle
            },
            "toggle_topmost": {
                "name": "Toggle Always-on-Top",
                "category": "Window Management",
                "desc": "Pins or unpins window to float above all other windows.",
                "func": self._toggle_topmost
            },
            "close_window": {
                "name": "Close Window",
                "category": "Window Management",
                "desc": "Closes active window safely via WM_CLOSE.",
                "func": self._close_window
            },
            "toggle_fullscreen": {
                "name": "Toggle Fullscreen (F11)",
                "category": "Window Management",
                "desc": "Toggles application borderless fullscreen mode.",
                "func": self._toggle_fullscreen
            },

            # --- Touchpad Tap & Mouse Actions ---
            "middle_click": {
                "name": "Mouse Middle Click",
                "category": "Touchpad & Mouse",
                "desc": "Sends middle click at cursor (useful for 3-finger tap tab open/close).",
                "func": self._middle_click
            },

            # --- System Audio & Display ---
            "volume_up": {
                "name": "Volume Up",
                "category": "System Controls",
                "desc": "Increases system audio volume.",
                "func": self._volume_up
            },
            "volume_down": {
                "name": "Volume Down",
                "category": "System Controls",
                "desc": "Decreases system audio volume.",
                "func": self._volume_down
            },
            "volume_mute": {
                "name": "Volume Mute Toggle",
                "category": "System Controls",
                "desc": "Toggles audio mute on or off.",
                "func": self._volume_mute
            },
            "brightness_up": {
                "name": "Brightness Up",
                "category": "System Controls",
                "desc": "Increases display backlight brightness.",
                "func": self._brightness_up
            },
            "brightness_down": {
                "name": "Brightness Down",
                "category": "System Controls",
                "desc": "Decreases display backlight brightness.",
                "func": self._brightness_down
            },

            # --- Utilities & Productivity ---
            "lock_workstation": {
                "name": "Lock Workstation",
                "category": "Productivity",
                "desc": "Locks Windows workstation immediately.",
                "func": self._lock_workstation
            },
            "snipping_tool": {
                "name": "Snipping Tool (Win+Shift+S)",
                "category": "Productivity",
                "desc": "Launches Windows screen snip overlay.",
                "func": self._snipping_tool
            },
            "emoji_panel": {
                "name": "Emoji & Symbols Panel (Win+.)",
                "category": "Productivity",
                "desc": "Opens Windows emoji and clipboard history panel.",
                "func": self._emoji_panel
            },
            "task_manager": {
                "name": "Task Manager (Ctrl+Shift+Esc)",
                "category": "Productivity",
                "desc": "Opens Windows Task Manager.",
                "func": self._task_manager
            },
        }

    def execute_action(self, action_id: str) -> bool:
        """Executes a single action if enabled in config."""
        if self.config and not self.config.is_action_enabled(action_id):
            print(f"[ActionManager] Action '{action_id}' is disabled in settings.")
            return False

        action_def = self.registry.get(action_id)
        if not action_def:
            print(f"[ActionManager] Unknown action: '{action_id}'")
            return False

        try:
            func = action_def["func"]
            func()
            for listener in list(self.execution_listeners):
                try:
                    listener(action_id, action_def)
                except Exception:
                    pass
            return True
        except Exception as e:
            print(f"[ActionManager] Error executing action '{action_id}': {e}")
            return False

    def execute_sequence(self, action_ids: list):
        """Executes an ordered list of actions."""
        for aid in action_ids:
            self.execute_action(aid)

    # --- Action Implementations ---

    def _handle_snap(self, snap_name: str):
        label = self.win_engine.snap_window(snap_name)
        if label:
            self.overlays.show_toast(label)

    def _maximize(self):
        msg = self.win_engine.maximize_window()
        if msg:
            self.overlays.show_toast(msg)

    def _minimize(self):
        msg = self.win_engine.minimize_window()
        if msg:
            self.overlays.show_toast(msg)

    def _restore(self):
        msg = self.win_engine.restore_window()
        if msg:
            self.overlays.show_toast(msg)

    def _move_next_monitor(self):
        msg = self.win_engine.move_to_monitor("next")
        if msg:
            self.overlays.show_toast(msg)

    def _move_prev_monitor(self):
        msg = self.win_engine.move_to_monitor("prev")
        if msg:
            self.overlays.show_toast(msg)

    def _throw_to_pointer(self):
        msg = self.win_engine.throw_to_pointer()
        if msg:
            self.overlays.show_toast(msg)

    def _stash_toggle(self):
        msg = self.win_engine.stash_toggle()
        if msg:
            self.overlays.show_toast(msg)

    def _toggle_topmost(self):
        msg = self.win_engine.toggle_topmost()
        if msg:
            self.overlays.show_toast(msg)

    def _close_window(self):
        target = self.win_engine.get_target_window()
        if target:
            user32.PostMessageW(target, WM_CLOSE, 0, 0)
            self.overlays.show_toast("Window Closed")

    def _toggle_fullscreen(self):
        send_key_combo([VK_F11])
        self.overlays.show_toast("Fullscreen Toggled (F11)")

    def _middle_click(self):
        user32.mouse_event(MOUSEEVENTF_MIDDLEDOWN, 0, 0, 0, 0)
        time.sleep(0.01)
        user32.mouse_event(MOUSEEVENTF_MIDDLEUP, 0, 0, 0, 0)
        self.overlays.show_toast("Middle Click")

    def _volume_up(self):
        for _ in range(2):
            user32.keybd_event(VK_VOLUME_UP, 0, 0, 0)
            user32.keybd_event(VK_VOLUME_UP, 0, KEYEVENTF_KEYUP, 0)
        self.overlays.show_toast("Volume Up 🔊")

    def _volume_down(self):
        for _ in range(2):
            user32.keybd_event(VK_VOLUME_DOWN, 0, 0, 0)
            user32.keybd_event(VK_VOLUME_DOWN, 0, KEYEVENTF_KEYUP, 0)
        self.overlays.show_toast("Volume Down 🔉")

    def _volume_mute(self):
        user32.keybd_event(VK_VOLUME_MUTE, 0, 0, 0)
        user32.keybd_event(VK_VOLUME_MUTE, 0, KEYEVENTF_KEYUP, 0)
        self.overlays.show_toast("Mute Toggled 🔇")

    def _brightness_up(self):
        try:
            cmd = '(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, [math]::Min(100, (Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightness).CurrentBrightness + 10))'
            subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd], creationflags=0x08000000)
            self.overlays.show_toast("Brightness Up ☀️")
        except Exception:
            self.overlays.show_toast("Brightness Up")

    def _brightness_down(self):
        try:
            cmd = '(Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1, [math]::Max(0, (Get-WmiObject -Namespace root/wmi -Class WmiMonitorBrightness).CurrentBrightness - 10))'
            subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd], creationflags=0x08000000)
            self.overlays.show_toast("Brightness Down 🌙")
        except Exception:
            self.overlays.show_toast("Brightness Down")

    def _lock_workstation(self):
        user32.LockWorkStation()
        self.overlays.show_toast("Workstation Locked 🔒")

    def _snipping_tool(self):
        send_key_combo([VK_LWIN, VK_SHIFT, VK_KEY_S])
        self.overlays.show_toast("Snipping Tool ✂️")

    def _emoji_panel(self):
        send_key_combo([VK_LWIN, VK_OEM_PERIOD])
        self.overlays.show_toast("Emoji Panel 😊")

    def _task_manager(self):
        print("[ActionManager] Launching Task Manager...")
        try:
            subprocess.Popen(["taskmgr.exe"])
        except Exception as e:
            try:
                os.startfile("taskmgr.exe")
            except Exception:
                send_key_combo([VK_CONTROL, VK_SHIFT, VK_ESCAPE])
        self.overlays.show_toast("Task Manager 📊")

