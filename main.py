"""
main.py - Entry Point for TrackpadGestureTray System Tray Companion Application.
Orchestrates:
- Pystray system tray icon with rich quick-action menus.
- Global Hotkey Manager (native Win32 RegisterHotKey router).
- Alt-Drag & Drag-to-Edge Snapping Engine.
- Click-through Footprint & HUD Toast Overlays.
- Native Tkinter Settings & Gesture Cheat Sheet GUI.
- Single-instance enforcement.
"""

import os
import sys
import time
import threading
import ctypes
from ctypes import wintypes
from typing import Optional

from PIL import Image, ImageDraw
import pystray
from pystray import MenuItem as Item, Menu

import tkinter as tk
from tkinter import simpledialog, messagebox

from config import ConfigManager
from window_engine import WindowEngine, attach_thread_to_input_desktop
from overlays import OverlayManager
from actions import ActionManager
from hotkeys import HotkeyManager
from drag_helper import DragHelper
from touchpad_raw import TouchpadRawInputManager
from settings_window import SettingsWindow

kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
ERROR_ALREADY_EXISTS = 183


def create_tray_icon_image() -> Image.Image:
    """Generates a modern high-resolution trackpad gesture tray icon."""
    size = (64, 64)
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Outer trackpad body with rounded corners
    draw.rounded_rectangle(
        [4, 6, 60, 58],
        radius=12,
        fill=(24, 24, 37, 255),
        outline=(56, 189, 248, 255),
        width=3
    )

    # Top indicator bar
    draw.line([22, 12, 42, 12], fill=(88, 91, 112, 255), width=2)

    # 3 Touchpad Gesture Contact Points (Glowing cyan and purple)
    draw.ellipse([14, 24, 24, 34], fill=(56, 189, 248, 255))
    draw.ellipse([27, 20, 37, 30], fill=(203, 166, 247, 255))
    draw.ellipse([40, 24, 50, 34], fill=(56, 189, 248, 255))

    # Bottom gesture swipe curve
    draw.arc([18, 36, 46, 50], start=20, end=160, fill=(166, 227, 161, 255), width=2)

    return image


class TrackpadGestureTrayApp:
    """Main application lifecycle controller."""

    def __init__(self):
        self._mutex_handle = None
        self._ensure_single_instance()
        attach_thread_to_input_desktop()

        # Tkinter root for UI coordination (single root for entire process)
        self.tk_root = tk.Tk()
        self.tk_root.withdraw()

        # Initialize core engines
        self.config = ConfigManager()
        self.win_engine = WindowEngine(self.config)
        self.overlays = OverlayManager(self.config, root=self.tk_root)
        self.action_manager = ActionManager(self.win_engine, self.overlays, self.config)
        self.hotkey_manager = HotkeyManager(self.action_manager, self.config)
        self.drag_helper = DragHelper(self.win_engine, self.overlays, self.config)
        self.touchpad_manager = TouchpadRawInputManager(self.win_engine, self.overlays, self.config, self.action_manager)

        # Tray icon handle
        self.icon: Optional[pystray.Icon] = None
        self._is_terminating = False

    def _ensure_single_instance(self):
        """Enforces a single running instance via Win32 named Mutex."""
        mutex_name = "Global\\TrackpadGestureTray_SingleInstance_Mutex_v1"
        self._mutex_handle = kernel32.CreateMutexW(None, True, mutex_name)
        last_error = kernel32.GetLastError()
        if last_error == ERROR_ALREADY_EXISTS:
            ctypes.windll.user32.MessageBoxW(
                0,
                "TrackpadGestureTray is already running in your system tray.",
                "Trackpad Gesture Tray",
                0x00000040  # MB_ICONINFORMATION
            )
            sys.exit(0)

    def start(self):
        """Starts background listeners and system tray icon."""
        print("==========================================================================")
        print("          TRACKPAD GESTURE TRAY - WINDOWS GESTURE COMPANION")
        print("==========================================================================")
        print(f"  Active Profile       : {self.config.get_active_profile_name()}")
        print(f"  Super Modifier       : {self.config.get('super_modifier', 'alt').upper()}")
        print(f"  Alt-Drag Helper      : {self.config.get('drag_helper_enabled', True)}")
        print(f"  Drag-to-Edge Snap    : {self.config.get('drag_to_edge_enabled', True)}")
        print(f"  Snap Cycle Repeating : {self.config.get('cycle_repeating_snaps', True)}")
        print(f"  Title Bar Gestures   : {self.config.get('titlebar_gesture_enabled', True)} (Touchpad Found: {self.touchpad_manager.touchpad_found})")
        print("==========================================================================")

        # Start workers
        self.hotkey_manager.start()
        self.drag_helper.start()
        self.touchpad_manager.start()

        # Welcome notification
        self.overlays.show_toast("🖐 Trackpad Gesture Tray Active")

        # Build and run system tray icon
        self._build_tray_icon()
        self.icon.run_detached()

        # Enter Tkinter event loop
        try:
            self.tk_root.mainloop()
        except KeyboardInterrupt:
            self.exit_app()

    def _build_tray_icon(self):
        """Builds pystray context menu and associates callbacks."""
        image = create_tray_icon_image()

        def make_action_cb(action_id: str):
            def handler(icon, item):
                # Small pause allows Windows popup menu to close cleanly
                time.sleep(0.04)
                self.action_manager.execute_action(action_id)
            return handler

        # Snapping Submenu
        snap_menu = Menu(
            Item("Left Half (1/2)", make_action_cb("snap_left_half")),
            Item("Right Half (1/2)", make_action_cb("snap_right_half")),
            Item("Top Half (1/2)", make_action_cb("snap_top_half")),
            Item("Bottom Half (1/2)", make_action_cb("snap_bottom_half")),
            Menu.SEPARATOR,
            Item("Top-Left Quarter", make_action_cb("snap_top_left")),
            Item("Top-Right Quarter", make_action_cb("snap_top_right")),
            Item("Bottom-Left Quarter", make_action_cb("snap_bottom_left")),
            Item("Bottom-Right Quarter", make_action_cb("snap_bottom_right")),
            Menu.SEPARATOR,
            Item("Left Third (1/3)", make_action_cb("snap_left_third")),
            Item("Center Third (1/3)", make_action_cb("snap_center_third")),
            Item("Right Third (1/3)", make_action_cb("snap_right_third")),
            Item("Left Two-Thirds (2/3)", make_action_cb("snap_left_two_thirds")),
            Item("Right Two-Thirds (2/3)", make_action_cb("snap_right_two_thirds")),
            Menu.SEPARATOR,
            Item("Center Window", make_action_cb("center_window")),
            Item("Maximize Window", make_action_cb("maximize_window")),
            Item("Minimize Window", make_action_cb("minimize_window")),
            Item("Restore Window", make_action_cb("restore_window")),
        )

        # Layouts Submenu
        def get_layout_menu():
            layouts = self.config.data.get("saved_window_layouts", {})
            items = [
                Item("💾 Save Current Layout...", lambda icon, item: self.tk_root.after(0, self._on_save_layout_dialog))
            ]
            if layouts:
                items.append(Menu.SEPARATOR)
                for name in layouts.keys():
                    def make_restore_cb(ln=name):
                        return lambda icon, item: self._restore_layout(ln)
                    items.append(Item(f"📂 Restore: {name}", make_restore_cb(name)))
            return items

        # Profiles Submenu
        def get_profile_menu():
            items = []
            for prof in self.config.get_all_profile_names():
                def make_prof_cb(p=prof):
                    return lambda icon, item: self._switch_profile(p)
                items.append(Item(
                    prof,
                    make_prof_cb(prof),
                    checked=lambda item, p=prof: p == self.config.get_active_profile_name()
                ))
            return items

        # Main Context Menu
        menu = Menu(
            Item("⚡ Quick Snap", snap_menu),
            Menu.SEPARATOR,
            Item("🖥 Move to Next Monitor", make_action_cb("move_next_monitor")),
            Item("🖥 Move to Previous Monitor", make_action_cb("move_prev_monitor")),
            Item("🎯 Throw Window to Pointer", make_action_cb("throw_to_pointer")),
            Item("📦 Stash / Restore Window", make_action_cb("stash_toggle")),
            Item("📌 Toggle Always-on-Top", make_action_cb("toggle_topmost")),
            Menu.SEPARATOR,
            Item(
                "🖐 Super-Modifier Drag Helper",
                self._toggle_drag_helper,
                checked=lambda item: self.config.get("drag_helper_enabled", True)
            ),
            Item(
                "🧲 Drag-to-Edge Snapping",
                self._toggle_edge_snapping,
                checked=lambda item: self.config.get("drag_to_edge_enabled", True)
            ),
            Menu.SEPARATOR,
            Item("🗂 Saved Window Layouts", Menu(get_layout_menu)),
            Item("👤 Switch Profile", Menu(get_profile_menu)),
            Menu.SEPARATOR,
            Item(
                "⚙ Settings & Gesture Cheat Sheet...",
                lambda icon, item: self.tk_root.after(0, self.open_settings),
                default=True
            ),
            Item(
                "🧪 Diagnostics & Verification...",
                lambda icon, item: self.tk_root.after(0, self._open_diagnostics)
            ),
            Item("❌ Exit", lambda icon, item: self.tk_root.after(0, self.exit_app))
        )

        self.icon = pystray.Icon(
            name="TrackpadGestureTray",
            icon=image,
            title="Trackpad Gesture Tray (Click for Settings)",
            menu=menu
        )

    # --- Tray Menu Actions ---

    def _toggle_drag_helper(self, icon, item):
        curr = self.config.get("drag_helper_enabled", True)
        self.config.set("drag_helper_enabled", not curr)
        status = "Enabled" if not curr else "Disabled"
        self.overlays.show_toast(f"Super-Drag: {status}")

    def _toggle_edge_snapping(self, icon, item):
        curr = self.config.get("drag_to_edge_enabled", True)
        self.config.set("drag_to_edge_enabled", not curr)
        status = "Enabled" if not curr else "Disabled"
        self.overlays.show_toast(f"Edge Snapping: {status}")

    def _switch_profile(self, name: str):
        if self.config.set_active_profile(name):
            self.hotkey_manager.reload()
            self.overlays.show_toast(f"Profile: {name}")

    def _restore_layout(self, layout_name: str):
        msg = self.win_engine.restore_layout(layout_name)
        if msg:
            self.overlays.show_toast(msg)

    def _on_save_layout_dialog(self):
        name = simpledialog.askstring("Save Window Layout", "Enter a name for this window layout:")
        if name and name.strip():
            clean_name = name.strip()
            if self.win_engine.save_current_layout(clean_name):
                self.overlays.show_toast(f"Saved Layout: '{clean_name}'")
                messagebox.showinfo("Success", f"Window layout '{clean_name}' saved successfully!")

    def open_settings(self):
        """Opens native Tkinter Settings & Gesture Cheat Sheet window."""
        SettingsWindow.open_window(
            self.config,
            self.action_manager,
            on_reload_hotkeys=self.hotkey_manager.reload,
            hotkey_manager=self.hotkey_manager,
            touchpad_manager=self.touchpad_manager
        )

    def _open_diagnostics(self):
        win = SettingsWindow.open_window(
            self.config,
            self.action_manager,
            on_reload_hotkeys=self.hotkey_manager.reload,
            hotkey_manager=self.hotkey_manager,
            touchpad_manager=self.touchpad_manager
        )
        if win and hasattr(win, "_run_diagnostics_dialog"):
            win._run_diagnostics_dialog()

    def exit_app(self):
        """Performs clean and graceful application termination."""
        if self._is_terminating:
            return
        self._is_terminating = True
        print("[TrackpadGestureTray] Shutting down...")

        # Stop workers
        self.win_engine._tracker_running = False
        self.hotkey_manager.stop()
        self.drag_helper.stop()
        self.touchpad_manager.stop()
        self.overlays.stop()

        # Stop tray icon
        if self.icon:
            try:
                self.icon.stop()
            except Exception:
                pass

        # Release mutex
        if self._mutex_handle:
            try:
                kernel32.CloseHandle(self._mutex_handle)
            except Exception:
                pass

        # Quit Tkinter
        try:
            self.tk_root.quit()
            self.tk_root.destroy()
        except Exception:
            pass

        print("[TrackpadGestureTray] Shutdown complete. Goodbye!")
        sys.exit(0)


def main():
    app = TrackpadGestureTrayApp()
    app.start()


if __name__ == "__main__":
    main()
