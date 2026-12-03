"""
settings_window.py - Native Tkinter Settings GUI, Action Cheat Sheet, and Profile Manager.
Provides:
- Complete cheat sheet of all gesture actions with live toggle checkboxes and hotkey mappings.
- Windows Touchpad Advanced Gestures quick-setup guide with direct Windows Settings shortcut.
- Profile switcher, creator, and JSON export/import.
- Drag helper modifier selector and overlay appearance controls.
- Live Gesture / Action Trigger Monitor.
- Interactive System & Gesture Diagnostics.
"""

import os
import sys
import json
import time
import subprocess
from typing import Optional, Callable, Dict, Any

import tkinter as tk
from tkinter import ttk, messagebox, filedialog

from config import ConfigManager
from actions import ActionManager


# Modern Dark Palette
BG_DARK = "#181825"
BG_PANEL = "#1e1e2e"
BG_CARD = "#28283d"
BG_ACCENT = "#313244"
TEXT_MAIN = "#cdd6f4"
TEXT_MUTED = "#a6adc8"
TEXT_DIM = "#6c7086"
ACCENT_BLUE = "#38bdf8"
ACCENT_PURPLE = "#cba6f7"
ACCENT_GREEN = "#a6e3a1"
ACCENT_RED = "#f38ba8"


class SettingsWindow:
    """Manages the lifecycle and UI controls of the Settings & Cheat Sheet window."""

    _instance: Optional["SettingsWindow"] = None

    @classmethod
    def open_window(cls, config_manager: ConfigManager, action_manager: ActionManager, on_reload_hotkeys: Optional[Callable] = None, hotkey_manager=None, touchpad_manager=None):
        """Single-instance window opener."""
        if cls._instance and cls._instance.is_alive():
            cls._instance.bring_to_front()
            return cls._instance

        cls._instance = cls(config_manager, action_manager, on_reload_hotkeys, hotkey_manager, touchpad_manager)
        return cls._instance

    def __init__(self, config_manager: ConfigManager, action_manager: ActionManager, on_reload_hotkeys: Optional[Callable] = None, hotkey_manager=None, touchpad_manager=None):
        self.config = config_manager
        self.action_manager = action_manager
        self.on_reload_hotkeys = on_reload_hotkeys
        self.hotkey_manager = hotkey_manager
        self.touchpad_manager = touchpad_manager

        self.root = tk.Toplevel()
        self.root.title("Trackpad Gesture Tray — Settings & Cheat Sheet")
        self.root.geometry("880x700")
        self.root.minsize(800, 580)
        self.root.configure(bg=BG_DARK)

        # Track checkbox variables for live update
        self._action_vars: Dict[str, tk.BooleanVar] = {}

        # Register live action execution listener
        self._action_listener = self._on_action_executed
        if self._action_listener not in self.action_manager.execution_listeners:
            self.action_manager.execution_listeners.append(self._action_listener)

        self._init_styles()
        self._build_header()
        self._build_live_monitor_banner()
        self._build_profile_bar()
        self._build_notebook()
        self._build_footer()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.lift()
        self.root.focus_force()

    def is_alive(self) -> bool:
        return self.root is not None and self.root.winfo_exists()

    def bring_to_front(self):
        if self.is_alive():
            self.root.deiconify()
            self.root.lift()
            self.root.focus_force()

    def _on_close(self):
        if self._action_listener in self.action_manager.execution_listeners:
            self.action_manager.execution_listeners.remove(self._action_listener)
        SettingsWindow._instance = None
        self.root.destroy()

    def _on_action_executed(self, action_id: str, action_def: dict):
        """Updates live monitor banner when any gesture or action is executed."""
        if not self.is_alive():
            return
        name = action_def.get("name", action_id)
        now_str = time.strftime("%H:%M:%S")

        def update_ui():
            if hasattr(self, "live_monitor_lbl") and self.live_monitor_lbl.winfo_exists():
                self.live_monitor_lbl.config(
                    text=f"⚡ Live Detected Action: [{name}] at {now_str}",
                    fg=ACCENT_GREEN
                )
        self.root.after(0, update_ui)

    def _init_styles(self):
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("TNotebook", background=BG_DARK, borderwidth=0)
        style.configure("TNotebook.Tab", background=BG_PANEL, foreground=TEXT_MUTED, padding=[16, 8], font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab",
                  background=[("selected", BG_CARD)],
                  foreground=[("selected", ACCENT_BLUE)])

        style.configure("TFrame", background=BG_DARK)
        style.configure("Card.TFrame", background=BG_PANEL, relief="flat")

    def _build_header(self):
        header_frame = tk.Frame(self.root, bg=BG_DARK, pady=10, padx=20)
        header_frame.pack(fill=tk.X)

        title_lbl = tk.Label(
            header_frame,
            text="🖐 Trackpad Gesture Companion",
            font=("Segoe UI", 16, "bold"),
            fg=ACCENT_BLUE,
            bg=BG_DARK
        )
        title_lbl.pack(anchor=tk.W)

        subtitle_lbl = tk.Label(
            header_frame,
            text="Trigger grid snapping, multi-monitor shifts, system controls & window movement via touchpad gestures.",
            font=("Segoe UI", 9),
            fg=TEXT_MUTED,
            bg=BG_DARK
        )
        subtitle_lbl.pack(anchor=tk.W, pady=(2, 0))

    def _build_live_monitor_banner(self):
        banner = tk.Frame(self.root, bg=BG_CARD, padx=16, pady=6)
        banner.pack(fill=tk.X, padx=16, pady=(0, 8))

        conflicts = self.hotkey_manager.get_conflicts() if self.hotkey_manager else {}
        tp_found = self.touchpad_manager.touchpad_found if self.touchpad_manager else False

        if tp_found:
            tp_status = "Touchpad Raw Input: ACTIVE (2-Finger Titlebar Swipes Ready)"
            fg_color = ACCENT_GREEN
        else:
            tp_status = "Touchpad Raw Input: No Touchpad HID detected (Hotkeys Active)"
            fg_color = ACCENT_BLUE

        if conflicts:
            banner_text = f"⚠ {len(conflicts)} combos conflicted (swallowed via hook) | {tp_status}"
            fg_color = "#facc15" # Yellow alert
        else:
            banner_text = f"📡 Gesture Monitor: {tp_status} | WH_KEYBOARD_LL active"

        self.live_monitor_lbl = tk.Label(
            banner,
            text=banner_text,
            font=("Segoe UI", 9, "bold"),
            fg=fg_color,
            bg=BG_CARD,
            anchor=tk.W
        )
        self.live_monitor_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True)

        btn_diag = tk.Button(
            banner,
            text="🧪 Run Diagnostics",
            font=("Segoe UI", 8, "bold"),
            bg=BG_ACCENT,
            fg=TEXT_MAIN,
            activebackground=ACCENT_BLUE,
            activeforeground="#000",
            relief=tk.FLAT,
            padx=8,
            pady=2,
            command=self._run_diagnostics_dialog
        )
        btn_diag.pack(side=tk.RIGHT)

    def _build_profile_bar(self):
        bar = tk.Frame(self.root, bg=BG_PANEL, padx=16, pady=8)
        bar.pack(fill=tk.X, padx=16, pady=(0, 10))

        lbl = tk.Label(bar, text="Active Profile:", font=("Segoe UI", 10, "bold"), fg=TEXT_MAIN, bg=BG_PANEL)
        lbl.pack(side=tk.LEFT, padx=(0, 8))

        self.profile_var = tk.StringVar(value=self.config.get_active_profile_name())
        profile_names = self.config.get_all_profile_names()

        self.profile_combo = ttk.Combobox(
            bar,
            textvariable=self.profile_var,
            values=profile_names,
            state="readonly",
            width=24,
            font=("Segoe UI", 9)
        )
        self.profile_combo.pack(side=tk.LEFT, padx=(0, 10))
        self.profile_combo.bind("<<ComboboxSelected>>", self._on_profile_selected)

        # Profile management buttons
        btn_new = tk.Button(
            bar,
            text="+ New",
            font=("Segoe UI", 9),
            bg=BG_ACCENT,
            fg=TEXT_MAIN,
            activebackground=ACCENT_BLUE,
            activeforeground="#000",
            relief=tk.FLAT,
            padx=8,
            command=self._on_new_profile
        )
        btn_new.pack(side=tk.LEFT, padx=(0, 6))

        btn_export = tk.Button(
            bar,
            text="📤 Export",
            font=("Segoe UI", 9),
            bg=BG_ACCENT,
            fg=TEXT_MAIN,
            activebackground=ACCENT_BLUE,
            activeforeground="#000",
            relief=tk.FLAT,
            padx=8,
            command=self._on_export_profile
        )
        btn_export.pack(side=tk.LEFT, padx=(0, 6))

        btn_import = tk.Button(
            bar,
            text="📥 Import",
            font=("Segoe UI", 9),
            bg=BG_ACCENT,
            fg=TEXT_MAIN,
            activebackground=ACCENT_BLUE,
            activeforeground="#000",
            relief=tk.FLAT,
            padx=8,
            command=self._on_import_profile
        )
        btn_import.pack(side=tk.LEFT)

    def _build_notebook(self):
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=16, pady=4)

        # Tab 1: Cheat Sheet & Action Toggles
        tab_actions = tk.Frame(self.notebook, bg=BG_DARK)
        self.notebook.add(tab_actions, text="📋 Actions Cheat Sheet")
        self._populate_actions_tab(tab_actions)

        # Tab 2: Touchpad Gesture Setup Guide
        tab_gestures = tk.Frame(self.notebook, bg=BG_DARK)
        self.notebook.add(tab_gestures, text="👆 Touchpad Gestures Setup")
        self._populate_gestures_tab(tab_gestures)

        # Tab 3: Options & Appearance
        tab_options = tk.Frame(self.notebook, bg=BG_DARK)
        self.notebook.add(tab_options, text="⚙ Behaviors & Snapping")
        self._populate_options_tab(tab_options)

    # --- Tab 1: Cheat Sheet & Action Toggles ---

    def _populate_actions_tab(self, parent: tk.Frame):
        canvas_container = tk.Frame(parent, bg=BG_DARK)
        canvas_container.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        canvas = tk.Canvas(canvas_container, bg=BG_DARK, highlightthickness=0)
        scrollbar = ttk.Scrollbar(canvas_container, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg=BG_DARK)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        win_id = canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")

        def _on_canvas_configure(event):
            canvas.itemconfig(win_id, width=event.width)

        canvas.bind("<Configure>", _on_canvas_configure)
        canvas.configure(xscrollcommand=None, yscrollcommand=scrollbar.set)

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        hotkey_slots = self.config.get_hotkey_slots()
        action_to_keys: Dict[str, list] = {}
        for combo, acts in hotkey_slots.items():
            act_list = [acts] if isinstance(acts, str) else acts
            for a in act_list:
                action_to_keys.setdefault(a, []).append(combo)

        categories: Dict[str, list] = {}
        for aid, adef in self.action_manager.registry.items():
            cat = adef.get("category", "General")
            categories.setdefault(cat, []).append((aid, adef))

        for cat_name, actions in categories.items():
            cat_box = tk.LabelFrame(
                scrollable_frame,
                text=f" {cat_name} ",
                font=("Segoe UI", 10, "bold"),
                fg=ACCENT_PURPLE,
                bg=BG_PANEL,
                relief=tk.GROOVE,
                padx=12,
                pady=8
            )
            cat_box.pack(fill=tk.X, expand=True, padx=8, pady=6)

            for aid, adef in actions:
                row = tk.Frame(cat_box, bg=BG_PANEL)
                row.pack(fill=tk.X, pady=3)

                is_enabled = self.config.is_action_enabled(aid)
                var = tk.BooleanVar(value=is_enabled)
                self._action_vars[aid] = var

                def make_toggle_cb(action_id=aid, variable=var):
                    return lambda: self._on_toggle_action(action_id, variable.get())

                chk = tk.Checkbutton(
                    row,
                    variable=var,
                    command=make_toggle_cb(aid, var),
                    bg=BG_PANEL,
                    activebackground=BG_PANEL,
                    selectcolor=BG_CARD
                )
                chk.pack(side=tk.LEFT)

                name_lbl = tk.Label(
                    row,
                    text=adef.get("name", aid),
                    font=("Segoe UI", 9, "bold"),
                    fg=TEXT_MAIN,
                    bg=BG_PANEL,
                    width=26,
                    anchor=tk.W
                )
                name_lbl.pack(side=tk.LEFT, padx=4)

                desc_lbl = tk.Label(
                    row,
                    text=adef.get("desc", ""),
                    font=("Segoe UI", 8),
                    fg=TEXT_MUTED,
                    bg=BG_PANEL,
                    anchor=tk.W
                )
                desc_lbl.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

                # Hotkey pill
                combos = action_to_keys.get(aid, [])
                hotkey_display = ", ".join(combos).upper() if combos else "—"
                key_lbl = tk.Label(
                    row,
                    text=hotkey_display,
                    font=("Consolas", 8, "bold"),
                    fg=ACCENT_BLUE if combos else TEXT_DIM,
                    bg=BG_CARD,
                    padx=6,
                    pady=2,
                    relief=tk.FLAT
                )
                key_lbl.pack(side=tk.LEFT, padx=8)

                # Test action button
                def make_test_cb(action_id=aid):
                    return lambda: self.action_manager.execute_action(action_id)

                test_btn = tk.Button(
                    row,
                    text="⚡ Test",
                    font=("Segoe UI", 8),
                    bg=BG_ACCENT,
                    fg=TEXT_MAIN,
                    activebackground=ACCENT_BLUE,
                    activeforeground="#000",
                    relief=tk.FLAT,
                    padx=6,
                    pady=1,
                    command=make_test_cb(aid)
                )
                test_btn.pack(side=tk.RIGHT)

    def _on_toggle_action(self, action_id: str, state: bool):
        self.config.set_action_enabled(action_id, state)

    # --- Tab 2: Touchpad Gesture Setup Guide ---

    def _populate_gestures_tab(self, parent: tk.Frame):
        container = tk.Frame(parent, bg=BG_DARK, padx=16, pady=12)
        container.pack(fill=tk.BOTH, expand=True)

        guide_top = tk.Frame(container, bg=BG_DARK)
        guide_top.pack(fill=tk.X, pady=(0, 10))

        info_lbl = tk.Label(
            guide_top,
            text=(
                "How to Map Gestures in Windows:\n"
                "1. Click the button on the right to open Windows Touchpad Settings.\n"
                "2. Scroll down to 'Advanced gestures' (under Related settings).\n"
                "3. Set your 3-finger and 4-finger Swipes and Taps to 'Custom shortcut'.\n"
                "4. Enter the matching shortcut keys from the table below:"
            ),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN,
            bg=BG_DARK,
            justify=tk.LEFT
        )
        info_lbl.pack(side=tk.LEFT, anchor=tk.W)

        open_win_btn = tk.Button(
            guide_top,
            text="⚙ Open Windows Touchpad Settings",
            font=("Segoe UI", 10, "bold"),
            bg=ACCENT_BLUE,
            fg="#000",
            activebackground="#0284c7",
            relief=tk.FLAT,
            padx=12,
            pady=8,
            command=self._open_windows_touchpad_settings
        )
        open_win_btn.pack(side=tk.RIGHT, padx=10)

        # Recommended Gestures Table
        table_frame = tk.LabelFrame(
            container,
            text=" Recommended Windows Touchpad Advanced Gestures Configuration ",
            font=("Segoe UI", 10, "bold"),
            fg=ACCENT_PURPLE,
            bg=BG_PANEL,
            padx=12,
            pady=10
        )
        table_frame.pack(fill=tk.BOTH, expand=True, pady=6)

        headers = ["Gesture (Windows Settings)", "Action Assigned", "Default Shortcut Key", "Notes"]
        header_row = tk.Frame(table_frame, bg=BG_CARD)
        header_row.pack(fill=tk.X, pady=(0, 4))

        col_widths = [26, 26, 24, 28]
        for idx, (title, w) in enumerate(zip(headers, col_widths)):
            lbl = tk.Label(
                header_row,
                text=title,
                font=("Segoe UI", 9, "bold"),
                fg=ACCENT_BLUE,
                bg=BG_CARD,
                width=w,
                anchor=tk.W,
                padx=6,
                pady=4
            )
            lbl.pack(side=tk.LEFT)

        mappings = [
            ("3-Finger Tap", "Mouse Middle Click", "Ctrl+Alt+Shift+M", "Opens/closes browser tabs instantly"),
            ("3-Finger Swipe Left", "Snap Left Half (1/2)", "Ctrl+Alt+Shift+Left", "Repeats to cycle 1/2 -> 1/3 -> 2/3"),
            ("3-Finger Swipe Right", "Snap Right Half (1/2)", "Ctrl+Alt+Shift+Right", "Repeats to cycle 1/2 -> 1/3 -> 2/3"),
            ("3-Finger Swipe Up", "Maximize Window", "Ctrl+Alt+Shift+Up", "Maximizes active window"),
            ("3-Finger Swipe Down", "Minimize Window", "Ctrl+Alt+Shift+Down", "Minimizes active window to taskbar"),
            ("4-Finger Tap", "Throw to Pointer", "Ctrl+Alt+Shift+Space", "Pulls window directly under cursor"),
            ("4-Finger Swipe Left", "Move to Previous Monitor", "Ctrl+Alt+Shift+P", "Transfers window across screens"),
            ("4-Finger Swipe Right", "Move to Next Monitor", "Ctrl+Alt+Shift+N", "Transfers window across screens"),
            ("4-Finger Swipe Up", "Toggle Fullscreen", "Ctrl+Alt+Shift+F", "Toggles borderless F11 fullscreen"),
            ("4-Finger Swipe Down", "Stash Window (Toggle)", "Ctrl+Alt+Shift+S", "Hides window off-edge leaving peek tab"),
        ]

        for gesture, act, shortcut, notes in mappings:
            r = tk.Frame(table_frame, bg=BG_PANEL)
            r.pack(fill=tk.X, pady=2)

            tk.Label(r, text=gesture, font=("Segoe UI", 9, "bold"), fg=TEXT_MAIN, bg=BG_PANEL, width=26, anchor=tk.W, padx=6).pack(side=tk.LEFT)
            tk.Label(r, text=act, font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_PANEL, width=26, anchor=tk.W, padx=6).pack(side=tk.LEFT)
            tk.Label(r, text=shortcut, font=("Consolas", 8, "bold"), fg=ACCENT_GREEN, bg=BG_CARD, width=24, anchor=tk.W, padx=6).pack(side=tk.LEFT)
            tk.Label(r, text=notes, font=("Segoe UI", 8), fg=TEXT_DIM, bg=BG_PANEL, width=28, anchor=tk.W, padx=6).pack(side=tk.LEFT)

    def _open_windows_touchpad_settings(self):
        try:
            subprocess.Popen(["cmd", "/c", "start", "ms-settings:devices-touchpad"])
        except Exception as e:
            messagebox.showerror("Error", f"Failed to open Windows Settings: {e}")

    # --- Tab 3: Options & Snapping ---

    def _populate_options_tab(self, parent: tk.Frame):
        container = tk.Frame(parent, bg=BG_DARK, padx=16, pady=12)
        container.pack(fill=tk.BOTH, expand=True)

        # Section 0: Two-Finger Title Bar Swipes (#1 Feature)
        tb_box = tk.LabelFrame(
            container,
            text=" 🖐 Two-Finger Title Bar Swipes (Swish-style Precision Touchpad Actions) ",
            font=("Segoe UI", 10, "bold"),
            fg=ACCENT_BLUE,
            bg=BG_PANEL,
            padx=14,
            pady=10
        )
        tb_box.pack(fill=tk.X, pady=(0, 10))

        self.var_tb_gesture = tk.BooleanVar(value=self.config.get("titlebar_gesture_enabled", True))
        chk_tb = tk.Checkbutton(
            tb_box,
            text="Enable Two-Finger Title Bar Swipes (Left/Right snap, Up max, Down min, Diagonals quarter)",
            variable=self.var_tb_gesture,
            command=lambda: self.config.set("titlebar_gesture_enabled", self.var_tb_gesture.get()),
            font=("Segoe UI", 9, "bold"),
            fg=TEXT_MAIN,
            bg=BG_PANEL,
            activebackground=BG_PANEL,
            selectcolor=BG_CARD
        )
        chk_tb.pack(anchor=tk.W, pady=(0, 4))

        tb_controls_row = tk.Frame(tb_box, bg=BG_PANEL)
        tb_controls_row.pack(anchor=tk.W, pady=3)

        tk.Label(tb_controls_row, text="Swipe Threshold (% of pad size):", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_PANEL).pack(side=tk.LEFT, padx=(0, 6))
        init_thresh_pct = int(round(float(self.config.get("titlebar_gesture_threshold", 0.06)) * 100))
        self.var_tb_threshold = tk.IntVar(value=init_thresh_pct)
        def _on_thresh_change():
            val = self.var_tb_threshold.get()
            self.config.set("titlebar_gesture_threshold", round(val / 100.0, 3))
        spin_thresh = tk.Spinbox(
            tb_controls_row,
            from_=2,
            to=25,
            textvariable=self.var_tb_threshold,
            width=5,
            font=("Segoe UI", 9),
            command=_on_thresh_change
        )
        spin_thresh.pack(side=tk.LEFT, padx=(0, 16))

        tk.Label(tb_controls_row, text="Cooldown (ms):", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_PANEL).pack(side=tk.LEFT, padx=(0, 6))
        self.var_tb_cooldown = tk.IntVar(value=self.config.get("titlebar_cooldown_ms", 300))
        spin_cd = tk.Spinbox(
            tb_controls_row,
            from_=100,
            to=1000,
            increment=50,
            textvariable=self.var_tb_cooldown,
            width=6,
            font=("Segoe UI", 9),
            command=lambda: self.config.set("titlebar_cooldown_ms", self.var_tb_cooldown.get())
        )
        spin_cd.pack(side=tk.LEFT)

        self.var_tb_pinch = tk.BooleanVar(value=self.config.get("titlebar_pinch_enabled", False))
        chk_pinch = tk.Checkbutton(
            tb_box,
            text="Enable Two-Finger Pinch on Title Bar (Pinch Out -> Fullscreen, Pinch In -> Close Window) [Toggle OFF by default]",
            variable=self.var_tb_pinch,
            command=lambda: self.config.set("titlebar_pinch_enabled", self.var_tb_pinch.get()),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN,
            bg=BG_PANEL,
            activebackground=BG_PANEL,
            selectcolor=BG_CARD
        )
        chk_pinch.pack(anchor=tk.W, pady=(4, 2))

        # Honest hardware detection status label
        tp_found = self.touchpad_manager.touchpad_found if self.touchpad_manager else False
        if tp_found:
            status_text = f"✔ Precision Touchpad Detected: {self.touchpad_manager.touchpad_name[:65]}..."
            status_color = ACCENT_GREEN
        else:
            status_text = "ℹ No Precision Touchpad HID found on this system. (Hotkeys remain fully active)"
            status_color = TEXT_MUTED

        lbl_hw_status = tk.Label(tb_box, text=status_text, font=("Segoe UI", 8, "italic"), fg=status_color, bg=BG_PANEL)
        lbl_hw_status.pack(anchor=tk.W, pady=(2, 0))

        # Section 1: Drag Helper Options
        drag_box = tk.LabelFrame(
            container,
            text=" 🖐 Super Modifier & Window Dragging ",
            font=("Segoe UI", 10, "bold"),
            fg=ACCENT_PURPLE,
            bg=BG_PANEL,
            padx=14,
            pady=10
        )
        drag_box.pack(fill=tk.X, pady=(0, 10))

        self.var_drag_helper = tk.BooleanVar(value=self.config.get("drag_helper_enabled", True))
        chk_drag = tk.Checkbutton(
            drag_box,
            text="Enable Super-Modifier Drag (Left-Drag to Move, Right-Drag to Resize anywhere in window)",
            variable=self.var_drag_helper,
            command=lambda: self.config.set("drag_helper_enabled", self.var_drag_helper.get()),
            font=("Segoe UI", 9, "bold"),
            fg=TEXT_MAIN,
            bg=BG_PANEL,
            activebackground=BG_PANEL,
            selectcolor=BG_CARD
        )
        chk_drag.pack(anchor=tk.W, pady=(0, 6))

        mod_frame = tk.Frame(drag_box, bg=BG_PANEL)
        mod_frame.pack(anchor=tk.W, pady=4)

        tk.Label(mod_frame, text="Super Modifier Key Combo:", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_PANEL).pack(side=tk.LEFT, padx=(0, 10))
        self.var_super_mod = tk.StringVar(value=self.config.get("super_modifier", "alt"))
        mod_combo = ttk.Combobox(
            mod_frame,
            textvariable=self.var_super_mod,
            values=["alt", "ctrl+alt", "win+alt", "ctrl+shift", "shift+alt"],
            state="readonly",
            width=14,
            font=("Segoe UI", 9)
        )
        mod_combo.pack(side=tk.LEFT)
        mod_combo.bind("<<ComboboxSelected>>", lambda e: self.config.set("super_modifier", self.var_super_mod.get()))

        self.var_edge_snap = tk.BooleanVar(value=self.config.get("drag_to_edge_enabled", True))
        chk_edge = tk.Checkbutton(
            drag_box,
            text="Enable Drag-to-Screen-Edge Grid Snapping with Live Footprint Previews",
            variable=self.var_edge_snap,
            command=lambda: self.config.set("drag_to_edge_enabled", self.var_edge_snap.get()),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN,
            bg=BG_PANEL,
            activebackground=BG_PANEL,
            selectcolor=BG_CARD
        )
        chk_edge.pack(anchor=tk.W, pady=(6, 0))

        # Section 2: Grid Snapping Behaviors
        grid_box = tk.LabelFrame(
            container,
            text=" 📐 Grid Snapping & Window Placement ",
            font=("Segoe UI", 10, "bold"),
            fg=ACCENT_PURPLE,
            bg=BG_PANEL,
            padx=14,
            pady=10
        )
        grid_box.pack(fill=tk.X, pady=(0, 10))

        target_frame = tk.Frame(grid_box, bg=BG_PANEL)
        target_frame.pack(anchor=tk.W, pady=4)
        tk.Label(target_frame, text="Snap Target Window Mode:", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_PANEL).pack(side=tk.LEFT, padx=(0, 10))

        self.var_target_mode = tk.StringVar(value=self.config.get("target_window_mode", "active"))
        r_active = tk.Radiobutton(
            target_frame,
            text="Active (Foreground) Window",
            variable=self.var_target_mode,
            value="active",
            command=lambda: self.config.set("target_window_mode", "active"),
            bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_CARD, activebackground=BG_PANEL
        )
        r_active.pack(side=tk.LEFT, padx=(0, 12))

        r_cursor = tk.Radiobutton(
            target_frame,
            text="Window Under Mouse Cursor",
            variable=self.var_target_mode,
            value="under_cursor",
            command=lambda: self.config.set("target_window_mode", "under_cursor"),
            bg=BG_PANEL, fg=TEXT_MAIN, selectcolor=BG_CARD, activebackground=BG_PANEL
        )
        r_cursor.pack(side=tk.LEFT)

        self.var_cycle = tk.BooleanVar(value=self.config.get("cycle_repeating_snaps", True))
        chk_cycle = tk.Checkbutton(
            grid_box,
            text="Enable Repeating Snap Cycling (e.g. repeat Left Snap to cycle 1/2 -> 1/3 -> 2/3 width)",
            variable=self.var_cycle,
            command=lambda: self.config.set("cycle_repeating_snaps", self.var_cycle.get()),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN,
            bg=BG_PANEL,
            activebackground=BG_PANEL,
            selectcolor=BG_CARD
        )
        chk_cycle.pack(anchor=tk.W, pady=4)

        gap_frame = tk.Frame(grid_box, bg=BG_PANEL)
        gap_frame.pack(anchor=tk.W, pady=4)
        tk.Label(gap_frame, text="Window Snap Gap Padding (pixels):", font=("Segoe UI", 9), fg=TEXT_MUTED, bg=BG_PANEL).pack(side=tk.LEFT, padx=(0, 10))

        self.var_gap = tk.IntVar(value=self.config.get("gap_pixels", 6))
        spin_gap = tk.Spinbox(
            gap_frame,
            from_=0,
            to=40,
            textvariable=self.var_gap,
            width=6,
            font=("Segoe UI", 9),
            command=lambda: self.config.set("gap_pixels", self.var_gap.get())
        )
        spin_gap.pack(side=tk.LEFT)

        # Section 3: Visual Overlays & HUD Toasts
        overlay_box = tk.LabelFrame(
            container,
            text=" 🖥 Visual Overlays & HUD Toasts ",
            font=("Segoe UI", 10, "bold"),
            fg=ACCENT_PURPLE,
            bg=BG_PANEL,
            padx=14,
            pady=10
        )
        overlay_box.pack(fill=tk.X)

        self.var_footprint = tk.BooleanVar(value=self.config.get("show_footprint_preview", True))
        chk_footprint = tk.Checkbutton(
            overlay_box,
            text="Show Translucent Footprint Preview Rectangle during snap actions",
            variable=self.var_footprint,
            command=lambda: self.config.set("show_footprint_preview", self.var_footprint.get()),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN, bg=BG_PANEL, activebackground=BG_PANEL, selectcolor=BG_CARD
        )
        chk_footprint.pack(anchor=tk.W, pady=2)

        self.var_tooltip = tk.BooleanVar(value=self.config.get("show_cursor_tooltip", True))
        chk_tooltip = tk.Checkbutton(
            overlay_box,
            text="Show Pointer Snap Zone Tooltip badge",
            variable=self.var_tooltip,
            command=lambda: self.config.set("show_cursor_tooltip", self.var_tooltip.get()),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN, bg=BG_PANEL, activebackground=BG_PANEL, selectcolor=BG_CARD
        )
        chk_tooltip.pack(anchor=tk.W, pady=2)

        self.var_toast = tk.BooleanVar(value=self.config.get("show_hud_toast", True))
        chk_toast = tk.Checkbutton(
            overlay_box,
            text="Show Floating HUD Action Confirmation Toasts",
            variable=self.var_toast,
            command=lambda: self.config.set("show_hud_toast", self.var_toast.get()),
            font=("Segoe UI", 9),
            fg=TEXT_MAIN, bg=BG_PANEL, activebackground=BG_PANEL, selectcolor=BG_CARD
        )
        chk_toast.pack(anchor=tk.W, pady=2)

    # --- System & Diagnostics Dialog ---

    def _run_diagnostics_dialog(self):
        diag = tk.Toplevel(self.root)
        diag.title("TrackpadGestureTray System Diagnostics")
        diag.geometry("540x480")
        diag.configure(bg=BG_DARK)
        diag.transient(self.root)

        tk.Label(diag, text="🧪 System & Gesture Runtime Diagnostics", font=("Segoe UI", 12, "bold"), fg=ACCENT_BLUE, bg=BG_DARK).pack(pady=(14, 6))

        text_box = tk.Text(diag, bg=BG_PANEL, fg=TEXT_MAIN, font=("Consolas", 9), padx=10, pady=10, relief=tk.FLAT)
        text_box.pack(fill=tk.BOTH, expand=True, padx=14, pady=8)

        engine = self.action_manager.win_engine
        monitors = engine.get_all_monitors()
        target_hwnd = engine.get_target_window()
        target_title = engine.get_window_title(target_hwnd) if target_hwnd else "None detected"
        target_class = engine.get_window_class_name(target_hwnd) if target_hwnd else "N/A"
        target_rect = engine.get_window_rect(target_hwnd) if target_hwnd else (0, 0, 0, 0)

        slots = self.config.get_hotkey_slots()

        report = [
            f"=== DISPLAY MONITORS ({len(monitors)} detected) ===",
        ]
        for idx, m in enumerate(monitors):
            report.append(f"  Monitor {idx + 1}: WorkArea=({m.work_x},{m.work_y} {m.work_w}x{m.work_h}) Primary={m.is_primary}")

        report.append("\n=== DETECTED USER APPLICATION WINDOW ===")
        report.append(f"  HWND        : {hex(target_hwnd) if target_hwnd else 'None'}")
        report.append(f"  Title       : {target_title}")
        report.append(f"  Class       : {target_class}")
        report.append(f"  Bounds      : x={target_rect[0]}, y={target_rect[1]}, w={target_rect[2]}, h={target_rect[3]}")

        report.append("\n=== SHORTCUT & GESTURE SLOTS ===")
        report.append(f"  Active Slots Count  : {len(slots)}")
        report.append(f"  Primary Input Path  : WH_KEYBOARD_LL Low-Level Hook (Active)")
        report.append(f"  Super Modifier      : {self.config.get('super_modifier', 'alt').upper()}")
        report.append(f"  Alt-Drag Helper     : {'ENABLED' if self.config.get('drag_helper_enabled', True) else 'DISABLED'}")
        report.append(f"  Drag-to-Edge Snapping: {'ENABLED' if self.config.get('drag_to_edge_enabled', True) else 'DISABLED'}")

        report.append("\n=== PRECISION TOUCHPAD RAW INPUT STATUS ===")
        if self.touchpad_manager:
            tp_found = self.touchpad_manager.touchpad_found
            report.append(f"  Touchpad Found      : {'YES' if tp_found else 'NO'}")
            report.append(f"  Device Name         : {self.touchpad_manager.touchpad_name or 'None'}")
            report.append(f"  Titlebar Gestures   : {'ENABLED' if self.config.get('titlebar_gesture_enabled', True) else 'DISABLED'}")
            report.append(f"  Gesture Threshold   : {self.config.get('titlebar_gesture_threshold', 0.06)}")
            report.append(f"  Pinch Gestures      : {'ENABLED' if self.config.get('titlebar_pinch_enabled', False) else 'DISABLED'}")
            report.append("\n=== RAW INPUT CANDIDATE ENUMERATION LOG ===")
            for elog in self.touchpad_manager.enumeration_logs:
                report.append(f"  {elog}")
        else:
            report.append("  Touchpad Manager not initialized.")

        conflicts = self.hotkey_manager.get_conflicts() if self.hotkey_manager else {}
        report.append(f"\n=== REGISTERHOTKEY FALLBACK STATUS ({len(conflicts)} conflicts logged) ===")
        if conflicts:
            for combo, err_msg in conflicts.items():
                report.append(f"  ⚠ Conflict: '{combo}' -> {err_msg} (Swallowed cleanly via WH_KEYBOARD_LL)")
        else:
            report.append("  ✔ All chords registered in RegisterHotKey fallback without external conflict.")

        report.append("\n=== VERIFICATION ADVICE ===")
        if "Chrome" in target_title or "Notepad" in target_title or "Code" in target_title or "OneNote" in target_title:
            report.append("  ✔ Target window detected cleanly!")
        else:
            report.append("  ℹ Click on any app (e.g. Chrome/Notepad) before triggering gestures.")

        text_box.insert(tk.END, "\n".join(report))
        text_box.config(state=tk.DISABLED)

        btn_box = tk.Frame(diag, bg=BG_DARK, pady=10)
        btn_box.pack(fill=tk.X)

        def do_test_snap():
            self.action_manager.execute_action("snap_left_half")
            diag.destroy()

        tk.Button(
            btn_box,
            text="⚡ Snap Detected Window to Left Half",
            font=("Segoe UI", 9, "bold"),
            bg=ACCENT_GREEN,
            fg="#000",
            relief=tk.FLAT,
            padx=12,
            pady=4,
            command=do_test_snap
        ).pack(side=tk.LEFT, padx=14)

        tk.Button(
            btn_box,
            text="Close",
            font=("Segoe UI", 9),
            bg=BG_ACCENT,
            fg=TEXT_MAIN,
            relief=tk.FLAT,
            padx=12,
            pady=4,
            command=diag.destroy
        ).pack(side=tk.RIGHT, padx=14)

    # --- Footer & Profiles ---

    def _build_footer(self):
        footer = tk.Frame(self.root, bg=BG_DARK, padx=20, pady=12)
        footer.pack(fill=tk.X, side=tk.BOTTOM)

        tip_lbl = tk.Label(
            footer,
            text="Changes are saved automatically to config.json.",
            font=("Segoe UI", 8),
            fg=TEXT_DIM,
            bg=BG_DARK
        )
        tip_lbl.pack(side=tk.LEFT)

        btn_apply = tk.Button(
            footer,
            text="✔ Save & Reload Hotkeys",
            font=("Segoe UI", 9, "bold"),
            bg=ACCENT_GREEN,
            fg="#000",
            activebackground="#86efac",
            relief=tk.FLAT,
            padx=14,
            pady=6,
            command=self._on_apply_and_reload
        )
        btn_apply.pack(side=tk.RIGHT, padx=(8, 0))

        btn_close = tk.Button(
            footer,
            text="Close",
            font=("Segoe UI", 9),
            bg=BG_ACCENT,
            fg=TEXT_MAIN,
            activebackground=BG_CARD,
            relief=tk.FLAT,
            padx=12,
            pady=6,
            command=self._on_close
        )
        btn_close.pack(side=tk.RIGHT)

    def _on_apply_and_reload(self):
        self.config.save()
        if self.on_reload_hotkeys:
            self.on_reload_hotkeys()
        messagebox.showinfo("Saved", "Settings saved and gesture hotkeys reloaded successfully!")

    def _on_profile_selected(self, event=None):
        new_prof = self.profile_var.get()
        if self.config.set_active_profile(new_prof):
            if self.on_reload_hotkeys:
                self.on_reload_hotkeys()
            self._refresh_window()

    def _refresh_window(self):
        self.profile_combo["values"] = self.config.get_all_profile_names()
        self.profile_var.set(self.config.get_active_profile_name())
        self.notebook.destroy()
        self._build_notebook()

    def _on_new_profile(self):
        prompt = tk.Toplevel(self.root)
        prompt.title("Create New Profile")
        prompt.geometry("380x160")
        prompt.configure(bg=BG_DARK)
        prompt.transient(self.root)
        prompt.grab_set()

        tk.Label(prompt, text="Enter Profile Name:", font=("Segoe UI", 10, "bold"), fg=TEXT_MAIN, bg=BG_DARK).pack(pady=(16, 6))
        entry_var = tk.StringVar()
        entry = tk.Entry(prompt, textvariable=entry_var, font=("Segoe UI", 10), width=30)
        entry.pack(pady=4)
        entry.focus_set()

        def do_create():
            name = entry_var.get().strip()
            if not name:
                return
            if self.config.create_profile(name):
                self.config.set_active_profile(name)
                prompt.destroy()
                self._refresh_window()
                messagebox.showinfo("Created", f"Profile '{name}' created and activated!")
            else:
                messagebox.showwarning("Warning", f"Profile '{name}' already exists or name is invalid.")

        btn_create = tk.Button(
            prompt,
            text="Create",
            font=("Segoe UI", 9, "bold"),
            bg=ACCENT_BLUE,
            fg="#000",
            relief=tk.FLAT,
            padx=12,
            pady=4,
            command=do_create
        )
        btn_create.pack(pady=12)

    def _on_export_profile(self):
        prof_name = self.config.get_active_profile_name()
        filepath = filedialog.asksaveasfilename(
            parent=self.root,
            title="Export Profile",
            initialfile=f"{prof_name}.json",
            defaultextension=".json",
            filetypes=[("JSON Files", "*.json")]
        )
        if filepath:
            if self.config.export_profile(prof_name, filepath):
                messagebox.showinfo("Exported", f"Profile '{prof_name}' exported to:\n{filepath}")
            else:
                messagebox.showerror("Error", "Failed to export profile.")

    def _on_import_profile(self):
        filepath = filedialog.askopenfilename(
            parent=self.root,
            title="Import Profile JSON",
            filetypes=[("JSON Files", "*.json")]
        )
        if filepath:
            imported_name = self.config.import_profile(filepath)
            if imported_name:
                self.config.set_active_profile(imported_name)
                self._refresh_window()
                if self.on_reload_hotkeys:
                    self.on_reload_hotkeys()
                messagebox.showinfo("Imported", f"Successfully imported profile: '{imported_name}'!")
            else:
                messagebox.showerror("Error", "Failed to import profile. Invalid JSON format.")
