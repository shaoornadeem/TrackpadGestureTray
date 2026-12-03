"""
config.py - Persistent Configuration and Profile Manager for TrackpadGestureTray.
Manages global hotkey slots, touchpad action bindings, drag-helper modifiers,
window snap presets, overlay appearance, and user profiles.
"""

import os
import sys
import json
import copy
from typing import Dict, Any, Optional

APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(APP_DIR, "config.json")

DEFAULT_HOTKEY_SLOTS = {
    # 3-Finger / 4-Finger Touchpad Gesture Mappings (Configurable in Windows Settings)
    "ctrl+alt+shift+left": ["snap_left_half"],
    "ctrl+alt+shift+right": ["snap_right_half"],
    "ctrl+alt+shift+up": ["maximize_window"],
    "ctrl+alt+shift+down": ["minimize_window"],
    "ctrl+alt+shift+c": ["center_window"],
    "ctrl+alt+shift+t": ["toggle_topmost"],
    "ctrl+alt+shift+s": ["stash_toggle"],
    "ctrl+alt+shift+n": ["move_next_monitor"],
    "ctrl+alt+shift+p": ["move_prev_monitor"],
    "ctrl+alt+shift+m": ["middle_click"],
    "ctrl+alt+shift+w": ["close_window"],
    "ctrl+alt+shift+f": ["toggle_fullscreen"],
    "ctrl+alt+shift+page up": ["volume_up"],
    "ctrl+alt+shift+page down": ["volume_down"],
    "ctrl+alt+shift+home": ["volume_mute"],
    "ctrl+alt+shift+l": ["lock_workstation"],
    "ctrl+alt+shift+e": ["emoji_panel"],
    "ctrl+alt+shift+k": ["task_manager"],
    "ctrl+alt+shift+o": ["snipping_tool"],
    "ctrl+alt+shift+space": ["throw_to_pointer"],
}

DEFAULT_ENABLED_ACTIONS = {
    "snap_left_half": True,
    "snap_right_half": True,
    "snap_top_half": True,
    "snap_bottom_half": True,
    "snap_top_left": True,
    "snap_top_right": True,
    "snap_bottom_left": True,
    "snap_bottom_right": True,
    "snap_left_third": True,
    "snap_center_third": True,
    "snap_right_third": True,
    "snap_left_two_thirds": True,
    "snap_right_two_thirds": True,
    "center_window": True,
    "maximize_window": True,
    "minimize_window": True,
    "restore_window": True,
    "move_next_monitor": True,
    "move_prev_monitor": True,
    "throw_to_pointer": True,
    "stash_toggle": True,
    "toggle_topmost": True,
    "volume_up": True,
    "volume_down": True,
    "volume_mute": True,
    "brightness_up": True,
    "brightness_down": True,
    "middle_click": True,
    "close_window": True,
    "toggle_fullscreen": True,
    "lock_workstation": True,
    "snipping_tool": True,
    "emoji_panel": True,
    "task_manager": True,
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "active_profile": "Default",
    "profiles": {
        "Default": {
            "name": "Default (Multitasking & Gestures)",
            "hotkey_slots": copy.deepcopy(DEFAULT_HOTKEY_SLOTS),
            "enabled_actions": copy.deepcopy(DEFAULT_ENABLED_ACTIONS),
            "super_modifier": "alt",          # "alt", "ctrl+alt", "win+alt", "ctrl+shift"
            "drag_helper_enabled": True,       # Super+LeftDrag moves, Super+RightDrag resizes
            "drag_to_edge_enabled": True,      # Drag window to screen edges to snap
            "cycle_repeating_snaps": True,     # Repeating left snap cycles 1/2 -> 1/3 -> 2/3
            "snap_cycle_timeout_ms": 2200,     # Time window to trigger size cycle
            "show_footprint_preview": True,    # Translucent snap preview footprint
            "show_cursor_tooltip": True,       # Target snap zone name at mouse pointer
            "show_hud_toast": True,            # Action confirmation banner toast
            "toast_duration_ms": 1400,
            "target_window_mode": "active",    # "active" or "under_cursor"
            "footprint_color": "#38bdf8",      # Cyan glow
            "footprint_opacity": 0.45,
            "gap_pixels": 6,                   # Snap padding between windows and monitor edge
            "titlebar_gesture_enabled": True,  # Two-finger trackpad titlebar swipes
            "titlebar_gesture_threshold": 0.06,# Dominant-axis displacement threshold (fraction of pad)
            "titlebar_pinch_enabled": False,   # Optional two-finger pinch (fullscreen / close)
            "titlebar_cooldown_ms": 300,       # Minimum delay between swipe triggers (ms)
        },
        "Productivity / Ultrawide": {
            "name": "Productivity / Ultrawide",
            "hotkey_slots": copy.deepcopy(DEFAULT_HOTKEY_SLOTS),
            "enabled_actions": copy.deepcopy(DEFAULT_ENABLED_ACTIONS),
            "super_modifier": "alt",
            "drag_helper_enabled": True,
            "drag_to_edge_enabled": True,
            "cycle_repeating_snaps": True,
            "snap_cycle_timeout_ms": 2500,
            "show_footprint_preview": True,
            "show_cursor_tooltip": True,
            "show_hud_toast": True,
            "toast_duration_ms": 1200,
            "target_window_mode": "under_cursor",
            "footprint_color": "#a855f7",      # Purple glow
            "footprint_opacity": 0.50,
            "gap_pixels": 8,
            "titlebar_gesture_enabled": True,
            "titlebar_gesture_threshold": 0.06,
            "titlebar_pinch_enabled": False,
            "titlebar_cooldown_ms": 300,
        }
    },
    "saved_window_layouts": {},
    "run_on_startup": False
}


class ConfigManager:
    """Manages application settings, profiles, and persistence to config.json."""

    def __init__(self, config_path: str = CONFIG_FILE):
        self.config_path = config_path
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        """Loads configuration from JSON file or writes defaults if missing/corrupt."""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    self._merge_dicts(self.data, loaded)
                    return
            except Exception as e:
                print(f"[ConfigManager] Error reading config: {e}. Restoring defaults.")
        self.save()

    def _merge_dicts(self, target: dict, source: dict):
        """Deep merges source into target."""
        for k, v in source.items():
            if k in target and isinstance(target[k], dict) and isinstance(v, dict):
                self._merge_dicts(target[k], v)
            else:
                target[k] = v

    def save(self) -> None:
        """Serializes current configuration to disk."""
        try:
            os.makedirs(os.path.dirname(os.path.abspath(self.config_path)), exist_ok=True)
            with open(self.config_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=4)
        except Exception as e:
            print(f"[ConfigManager] Error saving config: {e}")

    # --- Profile Helpers ---

    def get_active_profile_name(self) -> str:
        return self.data.get("active_profile", "Default")

    def get_profile(self, name: Optional[str] = None) -> Dict[str, Any]:
        profile_name = name or self.get_active_profile_name()
        profiles = self.data.setdefault("profiles", {})
        if profile_name not in profiles:
            profiles[profile_name] = copy.deepcopy(DEFAULT_CONFIG["profiles"]["Default"])
            profiles[profile_name]["name"] = profile_name
            self.save()
        return profiles[profile_name]

    def set_active_profile(self, name: str) -> bool:
        if name in self.data.get("profiles", {}):
            self.data["active_profile"] = name
            self.save()
            return True
        return False

    def get_all_profile_names(self) -> list:
        return list(self.data.get("profiles", {}).keys())

    def export_profile(self, profile_name: str, file_path: str) -> bool:
        return self.export_profile_to_json(file_path, profile_name)

    def import_profile(self, file_path: str) -> Optional[str]:
        return self.import_profile_from_json(file_path)

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieves key from active profile first, then root config."""
        prof = self.get_profile()
        if key in prof:
            return prof[key]
        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Sets key in active profile if profile key, else root config."""
        prof = self.get_profile()
        if key in prof or key in DEFAULT_CONFIG["profiles"]["Default"]:
            prof[key] = value
        else:
            self.data[key] = value
        self.save()

    def is_action_enabled(self, action_id: str) -> bool:
        enabled = self.get("enabled_actions", {})
        return enabled.get(action_id, True)

    def set_action_enabled(self, action_id: str, state: bool) -> None:
        prof = self.get_profile()
        enabled = prof.setdefault("enabled_actions", {})
        enabled[action_id] = state
        self.save()

    def get_hotkey_slots(self) -> Dict[str, list]:
        return self.get("hotkey_slots", copy.deepcopy(DEFAULT_HOTKEY_SLOTS))

    def set_hotkey_slot(self, hotkey: str, action_list: list) -> None:
        prof = self.get_profile()
        slots = prof.setdefault("hotkey_slots", {})
        slots[hotkey.lower()] = action_list
        self.save()

    def create_profile(self, new_name: str, base_profile: Optional[str] = None) -> bool:
        profiles = self.data.setdefault("profiles", {})
        if not new_name or new_name in profiles:
            return False
        base = profiles.get(base_profile or self.get_active_profile_name(), DEFAULT_CONFIG["profiles"]["Default"])
        profiles[new_name] = copy.deepcopy(base)
        profiles[new_name]["name"] = new_name
        self.data["active_profile"] = new_name
        self.save()
        return True

    def delete_profile(self, name: str) -> bool:
        profiles = self.data.get("profiles", {})
        if name in profiles and len(profiles) > 1:
            del profiles[name]
            if self.data.get("active_profile") == name:
                self.data["active_profile"] = next(iter(profiles.keys()))
            self.save()
            return True
        return False

    def export_profile_to_json(self, file_path: str, profile_name: Optional[str] = None) -> bool:
        try:
            prof = copy.deepcopy(self.get_profile(profile_name))
            with open(file_path, "w", encoding="utf-8") as f:
                json.dump(prof, f, indent=4)
            return True
        except Exception as e:
            print(f"[ConfigManager] Error exporting profile: {e}")
            return False

    def import_profile_from_json(self, file_path: str) -> Optional[str]:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                imported = json.load(f)
            if not isinstance(imported, dict) or "hotkey_slots" not in imported:
                return None
            name = imported.get("name") or os.path.splitext(os.path.basename(file_path))[0]
            # Ensure unique name
            profiles = self.data.setdefault("profiles", {})
            unique_name = name
            c = 1
            while unique_name in profiles:
                unique_name = f"{name} ({c})"
                c += 1
            imported["name"] = unique_name
            profiles[unique_name] = imported
            self.data["active_profile"] = unique_name
            self.save()
            return unique_name
        except Exception as e:
            print(f"[ConfigManager] Error importing profile: {e}")
            return None
