"""
drag_helper.py - Super Modifier Window Drag/Resize and Edge Snapping Engine.
Implements:
1. Super Modifier Hold + Left-Drag: Move window from anywhere inside the client area.
2. Super Modifier Hold + Right-Drag: Resize window from anywhere without hunting for borders.
3. Drag-to-Edge Detection: Live snap footprint preview and snapping on release at screen edges/corners.
"""

import sys
import time
import threading
import ctypes
from ctypes import wintypes
from typing import Optional, Tuple

import pynput.mouse as mouse

from window_engine import WindowEngine, MonitorData, attach_thread_to_input_desktop
from overlays import OverlayManager
from config import ConfigManager

user32 = ctypes.windll.user32

# Virtual key codes
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12       # Alt key
VK_LWIN = 0x5B
VK_RWIN = 0x5C

EDGE_THRESHOLD = 32   # Pixels from screen work area border to trigger snap preview
CORNER_SIZE = 75      # Pixels from corners for quarter snap detection
MIN_WINDOW_W = 200
MIN_WINDOW_H = 140


def is_key_down(vk: int) -> bool:
    """Checks if virtual key is currently physically pressed."""
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


class DragHelper:
    """
    Hooks mouse events to enable Super+Drag window moving/resizing and
    drag-to-screen-edge snapping with real-time footprint overlays.
    """

    def __init__(self, window_engine: WindowEngine, overlay_manager: OverlayManager, config_manager: ConfigManager):
        self.win_engine = window_engine
        self.overlays = overlay_manager
        self.config = config_manager

        self._listener: Optional[mouse.Listener] = None
        self._running = False
        self._lock = threading.Lock()

        # Drag state tracking
        self._dragging_mode: Optional[str] = None  # None, "move", "resize", or "edge_watch"
        self._target_hwnd: Optional[int] = None
        self._drag_start_mouse: Tuple[int, int] = (0, 0)
        self._drag_start_win_rect: Tuple[int, int, int, int] = (0, 0, 0, 0)
        self._last_move_time: float = 0.0

        # Edge snap preview state
        self._active_snap_zone: Optional[str] = None
        self._active_snap_monitor: Optional[MonitorData] = None

    def start(self):
        """Starts background mouse listener."""
        with self._lock:
            if self._running:
                return
            self._running = True
            attach_thread_to_input_desktop()
            self._listener = mouse.Listener(
                on_move=self._on_mouse_move,
                on_click=self._on_mouse_click
            )
            self._listener.daemon = True
            self._listener.start()
            print("[DragHelper] Mouse drag/snap listener active.")

    def stop(self):
        """Stops background mouse listener."""
        with self._lock:
            self._running = False
            if self._listener:
                try:
                    self._listener.stop()
                except Exception:
                    pass
                self._listener = None
            self.overlays.hide_footprint()
            print("[DragHelper] Mouse drag/snap listener stopped.")

    def _is_super_modifier_held(self) -> bool:
        """Evaluates whether configured super modifier combo is held."""
        if not self.config.get("drag_helper_enabled", True):
            return False

        modifier = self.config.get("super_modifier", "alt").lower().strip()
        if modifier == "alt":
            return is_key_down(VK_MENU)
        elif modifier == "ctrl+alt":
            return is_key_down(VK_CONTROL) and is_key_down(VK_MENU)
        elif modifier == "win+alt":
            return (is_key_down(VK_LWIN) or is_key_down(VK_RWIN)) and is_key_down(VK_MENU)
        elif modifier == "ctrl+shift":
            return is_key_down(VK_CONTROL) and is_key_down(VK_SHIFT)
        elif modifier == "shift+alt":
            return is_key_down(VK_SHIFT) and is_key_down(VK_MENU)

        return is_key_down(VK_MENU)

    def _on_mouse_click(self, x: int, y: int, button: mouse.Button, pressed: bool):
        """Handles mouse press and release events."""
        if not self._running:
            return

        ix, iy = int(x), int(y)

        if pressed:
            # Mouse Button Pressed Down
            super_held = self._is_super_modifier_held()

            if super_held and button == mouse.Button.left:
                # Super + Left Click -> Begin Move Window Anywhere
                hwnd = self.win_engine.get_window_under_cursor()
                if not hwnd or not self.win_engine.is_valid_user_window(hwnd):
                    hwnd = self.win_engine.get_target_window()

                if hwnd and self.win_engine.is_valid_user_window(hwnd):
                    # Restore if maximized before dragging
                    style = user32.GetWindowLongW(hwnd, -16)
                    if style & 0x01000000:  # WS_MAXIMIZE
                        user32.ShowWindow(hwnd, 9)  # SW_RESTORE

                    self._dragging_mode = "move"
                    self._target_hwnd = hwnd
                    self._drag_start_mouse = (ix, iy)
                    self._drag_start_win_rect = self.win_engine.get_window_rect(hwnd)
                    user32.SetForegroundWindow(hwnd)

            elif super_held and button == mouse.Button.right:
                # Super + Right Click -> Begin Resize Window Anywhere
                hwnd = self.win_engine.get_window_under_cursor()
                if not hwnd or not self.win_engine.is_valid_user_window(hwnd):
                    hwnd = self.win_engine.get_target_window()

                if hwnd and self.win_engine.is_valid_user_window(hwnd):
                    self._dragging_mode = "resize"
                    self._target_hwnd = hwnd
                    self._drag_start_mouse = (ix, iy)
                    self._drag_start_win_rect = self.win_engine.get_window_rect(hwnd)
                    user32.SetForegroundWindow(hwnd)

            elif button == mouse.Button.left:
                # Standard Left Click -> Monitor for drag-to-edge snapping
                if self.config.get("drag_to_edge_enabled", True):
                    hwnd = self.win_engine.get_target_window()
                    if hwnd and self.win_engine.is_valid_user_window(hwnd):
                        self._dragging_mode = "edge_watch"
                        self._target_hwnd = hwnd
                        self._drag_start_mouse = (ix, iy)
                        self._drag_start_win_rect = self.win_engine.get_window_rect(hwnd)

        else:
            # Mouse Button Released
            if self._active_snap_zone and self._target_hwnd:
                # User released inside an edge snap zone -> Perform Snap!
                target = self._target_hwnd
                zone = self._active_snap_zone
                label = self.win_engine.snap_window(zone, hwnd=target)
                if label:
                    self.overlays.show_toast(label)

            # Cleanup visual feedback and dragging state
            if self._active_snap_zone:
                self.overlays.hide_footprint()

            self._active_snap_zone = None
            self._active_snap_monitor = None
            self._dragging_mode = None
            self._target_hwnd = None

    def _on_mouse_move(self, x: int, y: int):
        """Handles cursor movements during active drag operations."""
        if not self._running or not self._dragging_mode or not self._target_hwnd:
            return

        ix, iy = int(x), int(y)
        now = time.time()

        # Throttle position updates (~60 FPS) to maintain high responsiveness
        if (now - self._last_move_time) < 0.014:
            return
        self._last_move_time = now

        dx = ix - self._drag_start_mouse[0]
        dy = iy - self._drag_start_mouse[1]
        start_x, start_y, start_w, start_h = self._drag_start_win_rect

        # 1. Super+LeftDrag: Window Movement
        if self._dragging_mode == "move":
            new_x = start_x + dx
            new_y = start_y + dy
            self.win_engine.move_resize_window(
                self._target_hwnd,
                new_x,
                new_y,
                start_w,
                start_h,
                compensate_frame=False
            )

        # 2. Super+RightDrag: Window Resizing
        elif self._dragging_mode == "resize":
            new_w = max(MIN_WINDOW_W, start_w + dx)
            new_h = max(MIN_WINDOW_H, start_h + dy)
            self.win_engine.move_resize_window(
                self._target_hwnd,
                start_x,
                start_y,
                new_w,
                new_h,
                compensate_frame=False
            )

        # 3. Check for Drag-to-Edge Snapping Zones
        if self.config.get("drag_to_edge_enabled", True):
            if abs(dx) > 10 or abs(dy) > 10:
                self._detect_edge_snap(ix, iy)

    def _detect_edge_snap(self, x: int, y: int):
        """Detects whether pointer is positioned in any screen edge or corner snap zone."""
        mon = self.win_engine.get_monitor_for_point(x, y)
        if not mon:
            return

        wx = mon.work_x
        wy = mon.work_y
        ww = mon.work_w
        wh = mon.work_h
        w_right = wx + ww
        w_bottom = wy + wh

        detected_zone: Optional[str] = None
        zone_label: Optional[str] = None

        win_near_left = False
        win_near_right = False
        win_near_top = False
        if self._target_hwnd and user32.IsWindow(self._target_hwnd):
            try:
                wx_cur, wy_cur, ww_cur, _ = self.win_engine.get_window_rect(self._target_hwnd)
                if wx_cur <= wx + 10:
                    win_near_left = True
                if (wx_cur + ww_cur) >= (w_right - 10):
                    win_near_right = True
                if wy_cur <= wy + 10:
                    win_near_top = True
            except Exception:
                pass

        near_left = (x <= wx + EDGE_THRESHOLD) or win_near_left
        near_right = (x >= w_right - EDGE_THRESHOLD) or win_near_right
        near_top = (y <= wy + EDGE_THRESHOLD) or win_near_top
        near_bottom = (y >= w_bottom - EDGE_THRESHOLD)

        near_corner_top = (y <= wy + CORNER_SIZE)
        near_corner_bottom = (y >= w_bottom - CORNER_SIZE)
        near_corner_left = (x <= wx + CORNER_SIZE)
        near_corner_right = (x >= w_right - CORNER_SIZE)

        # Top edge and corners
        if near_top:
            if near_corner_left:
                detected_zone = "snap_top_left"
                zone_label = "Top-Left (1/4)"
            elif near_corner_right:
                detected_zone = "snap_top_right"
                zone_label = "Top-Right (1/4)"
            else:
                detected_zone = "maximize_window"
                zone_label = "Maximize"

        # Bottom edge and corners
        elif near_bottom:
            if near_corner_left:
                detected_zone = "snap_bottom_left"
                zone_label = "Bottom-Left (1/4)"
            elif near_corner_right:
                detected_zone = "snap_bottom_right"
                zone_label = "Bottom-Right (1/4)"
            else:
                detected_zone = "snap_bottom_half"
                zone_label = "Bottom Half"

        # Left edge and corners
        elif near_left:
            if near_corner_top:
                detected_zone = "snap_top_left"
                zone_label = "Top-Left (1/4)"
            elif near_corner_bottom:
                detected_zone = "snap_bottom_left"
                zone_label = "Bottom-Left (1/4)"
            else:
                detected_zone = "snap_left_half"
                zone_label = "Left Half (1/2)"

        # Right edge and corners
        elif near_right:
            if near_corner_top:
                detected_zone = "snap_top_right"
                zone_label = "Top-Right (1/4)"
            elif near_corner_bottom:
                detected_zone = "snap_bottom_right"
                zone_label = "Bottom-Right (1/4)"
            else:
                detected_zone = "snap_right_half"
                zone_label = "Right Half (1/2)"

        if detected_zone:
            if detected_zone != self._active_snap_zone or mon != self._active_snap_monitor:
                self._active_snap_zone = detected_zone
                self._active_snap_monitor = mon

                gap = self.config.get("gap_pixels", 6)
                fx, fy, fw, fh = self.win_engine.calculate_snap_bounds(detected_zone, mon, gap=gap)
                self.overlays.show_footprint(fx, fy, fw, fh, zone_label)
        else:
            if self._active_snap_zone:
                self._active_snap_zone = None
                self._active_snap_monitor = None
                self.overlays.hide_footprint()
