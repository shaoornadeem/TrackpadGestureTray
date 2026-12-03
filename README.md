# 🖐 TrackpadGestureTray

> **A lightweight, high-performance Windows system tray companion that turns Windows Precision Touchpad gestures into advanced window snapping, multi-monitor navigation, and productivity superpowers.**

---

## 🌟 Highlights & Features

- **⚡ Instant Grid Snapping:** Snap any active window or the window under your cursor to halves (1/2), quarters (1/4), horizontal & vertical thirds (1/3, 2/3), 3x3 ninths, and centered floating frames.
- **🔄 Repeating Snap Cycling:** Repeat the same snap gesture (e.g., 3-finger swipe left) within 2.2 seconds to automatically cycle window width between **1/2 ➔ 1/3 ➔ 2/3** without memorizing extra shortcuts.
- **🖥 Multi-Monitor Window Shifting:** Move windows proportionally across multiple displays with a single 4-finger swipe.
- **🖐 Super-Modifier Window Dragging (Linux-style Alt-Drag):** Hold your configurable Super Modifier (`Alt`, `Ctrl+Alt`, etc.) and **left-drag anywhere inside a window** to move it, or **right-drag anywhere** to resize it—no need to aim for tiny window borders!
- **🧲 Drag-to-Edge Snapping & Visual Footprints:** Drag a window near screen borders or corners to see a semi-transparent cyan footprint preview and cursor tooltip, then release to snap.
- **📦 Edge Stashing:** Stash windows off-screen leaving a subtle peek tab, then restore them instantly.
- **🎯 Throw Window to Pointer:** Teleport any window under your mouse pointer with its titlebar positioned for immediate work.
- **💬 Non-Activating HUD Action Toasts:** Unobtrusive, auto-fading feedback toasts confirm every action without stealing window focus.
- **🗂 Named Window Layouts:** Save your full multi-monitor window arrangement into JSON presets and restore them with a click.
- **👤 Named Profiles & Cheat Sheet:** Built-in settings window with toggles for every action, live testing, profile import/export, and a direct link to Windows Touchpad settings.

---

## 🛠 Touchpad Advanced Gestures Setup (Windows 10 & 11)

Windows Precision Touchpads allow users to assign custom keyboard shortcuts to 3-finger and 4-finger swipes and taps.

### Step 1: Open Windows Touchpad Settings
- **Windows 11:** Open **Settings** (`Win + I`) ➔ **Bluetooth & devices** ➔ **Touchpad** ➔ Scroll down and click **Advanced gestures**.
- **Windows 10:** Open **Settings** (`Win + I`) ➔ **Devices** ➔ **Touchpad** ➔ Under *Related settings*, click **Advanced gesture configuration**.

*(You can also click **"Open Windows Touchpad Settings"** inside TrackpadGestureTray's Settings window!)*

### Step 2: Configure 3-Finger & 4-Finger Gestures
Under **Three-finger gestures** and **Four-finger gestures**, set the dropdown for each gesture to **"Custom shortcut"**, click **"Start recording"**, press the keyboard keys listed below, and click **"Stop recording"**:

| Gesture in Windows Settings | Action Triggered | Recommended Shortcut | Description & Superpower |
|---|---|---|---|
| **3-Finger Tap** | Middle Click | `Ctrl + Alt + Shift + M` | Opens links in background tabs, closes tabs instantly |
| **3-Finger Swipe Left** | Snap Left Half | `Ctrl + Alt + Shift + Left` | Snaps left (repeating cycles: 1/2 ➔ 1/3 ➔ 2/3) |
| **3-Finger Swipe Right** | Snap Right Half | `Ctrl + Alt + Shift + Right` | Snaps right (repeating cycles: 1/2 ➔ 1/3 ➔ 2/3) |
| **3-Finger Swipe Up** | Maximize Window | `Ctrl + Alt + Shift + Up` | Maximizes active window |
| **3-Finger Swipe Down** | Minimize Window | `Ctrl + Alt + Shift + Down` | Minimizes active window to taskbar |
| **4-Finger Tap** | Throw to Pointer | `Ctrl + Alt + Shift + Space` | Teleports active window directly under cursor |
| **4-Finger Swipe Left** | Previous Monitor | `Ctrl + Alt + Shift + P` | Moves window to left / previous display |
| **4-Finger Swipe Right** | Next Monitor | `Ctrl + Alt + Shift + N` | Moves window to right / next display |
| **4-Finger Swipe Up** | Toggle Fullscreen | `Ctrl + Alt + Shift + F` | Toggles borderless F11 fullscreen |
| **4-Finger Swipe Down** | Stash Window | `Ctrl + Alt + Shift + S` | Slides window off-screen leaving peek tab |

---

## 📋 Actions Cheat Sheet

All actions can be enabled or disabled per profile in `config.json` or via the **Settings & Cheat Sheet** GUI:

### Window Snapping & Thirds
- `snap_left_half`: Snap window to left 50% width (cycles 1/2 ➔ 1/3 ➔ 2/3).
- `snap_right_half`: Snap window to right 50% width (cycles 1/2 ➔ 1/3 ➔ 2/3).
- `snap_top_half`: Snap window to top 50% height.
- `snap_bottom_half`: Snap window to bottom 50% height.
- `snap_top_left` / `snap_top_right`: Quarter quadrant snaps (top corners).
- `snap_bottom_left` / `snap_bottom_right`: Quarter quadrant snaps (bottom corners).
- `snap_left_third`: Snap to 1st column (1/3 screen width).
- `snap_center_third`: Snap to center column (1/3 screen width).
- `snap_right_third`: Snap to 3rd column (1/3 screen width).
- `snap_left_two_thirds`: Snap across left two columns (2/3 screen width).
- `snap_right_two_thirds`: Snap across right two columns (2/3 screen width).
- `center_window`: Center window with optimal 72% width and 76% height.

### Window Management & Multi-Monitor
- `maximize_window`: Maximizes the active window.
- `minimize_window`: Minimizes the active window.
- `restore_window`: Restores window from maximized/minimized state.
- `move_next_monitor`: Shifts window to the next monitor preserving proportional position.
- `move_prev_monitor`: Shifts window to the previous monitor.
- `throw_to_pointer`: Centers window titlebar under mouse pointer.
- `stash_toggle`: Toggles sliding window off-screen into an edge peek tab.
- `toggle_topmost`: Toggles window always-on-top pin.
- `close_window`: Safely closes active window (`WM_CLOSE`).
- `toggle_fullscreen`: Toggles fullscreen (`F11`).

### System Controls & Utilities
- `volume_up` / `volume_down` / `volume_mute`: Instant system volume control.
- `brightness_up` / `brightness_down`: Display backlight adjustment via WMI.
- `middle_click`: Mouse middle click at pointer location.
- `lock_workstation`: Locks Windows immediately (`LockWorkStation`).
- `snipping_tool`: Opens Windows screen snip overlay (`Win + Shift + S`).
- `emoji_panel`: Opens Windows emoji & clipboard history (`Win + .`).
- `task_manager`: Opens Windows Task Manager (`Ctrl + Shift + Esc`).

---

## 🖐 Super-Modifier Window Dragging & Edge Snapping

TrackpadGestureTray includes an Alt-drag implementation for Windows:
1. **Hold Super Key (`Alt` by default):**
   - **Left-Click & Drag anywhere** inside any application window to move it smoothly.
   - **Right-Click & Drag anywhere** inside a window to resize it dynamically.
2. **Drag-to-Edge Snapping:**
   - Drag a window toward screen edges or corners to trigger visual footprint preview rectangles and target badges.
   - Release the mouse button to snap the window into place.

---

## 🛡 Windows Input Architecture & Hard Security Boundaries

TrackpadGestureTray uses an advanced dual-layer Windows input architecture engineered specifically to eliminate chord interference from other applications (such as Gemini dictation, browsers, or text editors):

1. **Primary Input Path (`WH_KEYBOARD_LL` Low-Level Hook):**
   - Installed via `SetWindowsHookExW(WH_KEYBOARD_LL, ...)` on a dedicated message-pump thread attached to the interactive desktop.
   - Intercepts touchpad gesture custom shortcuts and keyboard chords at the earliest user-mode input stage.
   - When a chord matches (e.g. `Ctrl + Alt + Shift + Left`):
     - Executes the assigned action asynchronously in under 0.5ms.
     - **SWALLOWS the trigger key:** Returns `1` without calling `CallNextHookEx`, completely preventing the key from leaking into Notepad, Chrome, or any foreground window.
     - **Sensibly suppresses chord key-ups:** Swallows the trigger keyup and participating modifier keyups, preventing orphan `Alt` releases that would otherwise trigger application menu bars or dictation popups.
   - Non-matching keys pass through instantly via `CallNextHookEx` with zero added latency.

2. **Fallback Path & Conflict Detection (`RegisterHotKey`):**
   - On startup, the app attempts to register fallback handlers via Win32 `RegisterHotKey`.
   - Any combo already claimed by another running application is detected, logged to the console, and surfaced in the Settings UI so you always know which shortcuts have conflicts.

3. **Hard Windows Security Limits (By OS Design):**
   - **`Ctrl + Alt + Del` (Secure Attention Sequence / SAS):**
     Handled exclusively by the Windows kernel (`win32k.sys`) and Winlogon. User-mode hooks are deliberately bypassed by Windows security design.
   - **`Win + L` (Workstation Lock):**
     Reserved exclusively by the Windows kernel for `LockWorkStation`. Cannot be intercepted or overridden by any user-mode hook.
   - **The Secure Desktop (UAC Prompts & Logon Screen):**
     UAC elevation prompts and logon/lock screens run on an isolated desktop session (`Winlogon`). All standard user applications and hooks are isolated from the Secure Desktop.
   - **UIPI (User Interface Privilege Isolation):**
     A standard (non-elevated) application cannot intercept or inject input when an elevated (Administrator) window has focus (such as Task Manager or an elevated console). To control elevated windows, launch TrackpadGestureTray as Administrator ("Run as administrator").

---

## 🚀 Installation & Running

### Prerequisites
- Windows 10 or Windows 11 (64-bit)
- Python 3.10+ (tested with Python 3.13)

### 1. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 2. Run Application
```powershell
python main.py
```
A sleek trackpad icon will appear in your Windows system tray. Double-click the tray icon (or right-click and choose **Settings & Gesture Cheat Sheet...**) to open the GUI.

---

## 📦 Building a Standalone Executable (.exe)

You can compile TrackpadGestureTray into a single executable using PyInstaller:

```powershell
pyinstaller TrackpadGestureTray.spec
```

The resulting executable will be created in `dist/TrackpadGestureTray.exe` and runs without requiring an open console window.

---

## 📂 Project Architecture

```
TrackpadGestureTray/
├── main.py              # Application entry point, pystray icon, Tkinter loop
├── window_engine.py     # Win32 SetWindowPos grid snapping, DPI awareness, layouts
├── overlays.py          # Translucent snap footprint, cursor tooltip, HUD toasts
├── actions.py           # Registry and dispatcher for all system/snapping actions
├── hotkeys.py           # Global keyboard hook listener for touchpad shortcuts
├── drag_helper.py       # Super-modifier (Alt) move/resize & edge snap detection
├── settings_window.py   # Native Tkinter settings cheat sheet and profile manager
├── config.py            # Persistent config and profile manager (config.json)
├── config.json          # Configuration storage (profiles, hotkeys, enables)
├── requirements.txt     # Python dependencies
├── README.md            # Detailed documentation and setup guide
└── TrackpadGestureTray.spec # PyInstaller build specification
```

---

## 📜 License
MIT License. Built for precision touchpad users and multitasking power users.

