# Stealth Screenshot Q&A Tool - Design Spec

## Overview

macOS fully stealth background tool. Hotkey to capture screenshots via invisible drag selection, send to Claude CLI (Opus) for multiple-choice answer recognition, display result in a minimal always-on overlay.

## Requirements

- **Fully stealth**: no Terminal window, no Dock icon, no menu bar, no visible screencapture UI
- **Invisible screenshot selection**: transparent fullscreen overlay, no selection border, IBeam cursor
- **Minimal overlay**: always-on, shows only `{count}{answer}` (e.g., `0`, `3`, `0B`, `0ABC`)
- **Single screen** macOS only
- **Claude CLI with Opus model**

## Tech Stack

| Component | Choice | Reason |
|-----------|--------|--------|
| Language | Python | Fast development, good macOS support |
| GUI | PyQt6 | Transparent windows, frameless, always-on-top |
| Hotkeys | pynput | Global hotkey via CGEventTap, simple API |
| Screenshot | QScreen.grabWindow() | No external tool, fully invisible |
| AI Backend | Claude CLI (`claude -p`) | No SDK/API key needed, `--model opus`, `--thinking` |
| Concurrency | ThreadPoolExecutor(1) | Serial inference, thread-safe overlay updates |

## Architecture

```
[pynput global hotkeys] --(pyqtSignal)--> [Qt main thread]
                                               |
                                       +-------+-------+
                                       |               |
                                 [Overlay]        [Controller]
                                   ^               |
                                   |        [ThreadPoolExecutor(1)]
                             (pyqtSignal)          |
                                   |       +-------+-------+
                                   |       |               |
                                   +-- [ScreenshotLayer]  [Claude CLI]
                                       (transparent       (opus model)
                                        fullscreen,
                                        invisible drag,
                                        QScreen.grab)
```

## Stealth Implementation

- Set `os.environ["LSBackgroundOnly"] = "1"` **before** `QApplication` creation
  - Hides Dock icon and menu bar
  - Fallback: if Dock icon still appears, use PyObjC `NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)`
- Overlay window flags: `Tool | FramelessWindowHint | WindowStaysOnTopHint`
- Screenshot layer: fully transparent, no visual indicators

## File Structure

```
sreenshot qa 2/
  main.py           # Entry point, all application logic
  config.json       # Hotkeys, overlay position/style, Claude settings
  requirements.txt  # PyQt6, pynput
```

## Hotkeys (3)

| Function | Key | Action |
|----------|-----|--------|
| Capture | `Ctrl+Shift+S` | Open invisible screenshot layer, drag to select, save |
| Send | `Ctrl+Shift+Enter` | Send all pending screenshots to Claude CLI |
| Clear | `Ctrl+Shift+D` | Delete all pending screenshots, reset count |

Hotkeys configured in `config.json`, not hardcoded.

## Screenshot Layer

When user presses `Ctrl+Shift+S`:

1. Create fullscreen transparent window, always on top
2. Cursor changes to `IBeamCursor` (text input cursor)
3. **No visual indicators** — screen looks unchanged
4. User presses mouse, drags to select area (invisible)
5. On mouse release: close screenshot layer first, then `QScreen.grabWindow()` captures the dragged rectangle (layer must close before grab to avoid capturing itself)
6. Save to `/tmp/screenshot_qa_{uuid}.png`
7. Overlay count +1
8. `Esc` cancels — no screenshot saved, layer closes

Implementation details:
- `mousePressEvent`: record start point
- `mouseMoveEvent`: record current point (no drawing)
- `mouseReleaseEvent`: record end point, hide window (`self.hide()`), use `QTimer.singleShot(200ms)` to grab after compositing completes
- Grab method: `QApplication.primaryScreen().grabWindow(0)` returns full screen pixmap, then `.copy(QRect(x, y, w, h))` to crop the selected region
- `keyPressEvent`: Esc to cancel

## Overlay Window

Minimal always-on floating display. Content is just text:

| State | Display |
|-------|---------|
| Idle, no screenshots | `0` |
| 3 screenshots pending | `3` |
| Analyzing | `3...` |
| Answer received (single) | `0B` |
| Answer received (multi) | `0ABC` |
| Error | `0!` |

State transitions:
- After answer shown (`0B`), next capture changes display to `1` (answer clears)
- After clear, display resets to `0`
- After error (`0!`), next capture or clear resets

Properties:
- Position: configurable via `config.json` (default x=50, y=50)
- Size: auto-fit to content, as small as possible
- Semi-transparent dark background, white text
- Frameless, always on top, no taskbar/Dock presence
- Not draggable

## Claude CLI Call

```python
subprocess.run(
    [
        "claude", "-p", prompt,
        "--allowedTools", "Read",
        "--model", "opus",
        "--output-format", "text",
        "--thinking",
    ],
    capture_output=True, text=True, timeout=120,
    env={**os.environ, "CLAUDECODE": ""},
)
```

Prompt:
```
读取以下图片: {image_paths}
这是选择题的截图。只输出正确答案的选项字母（如A、B、C、D），不要输出任何解释。
```

## Send Flow

1. User presses `Ctrl+Shift+Enter`
2. If no pending images, do nothing
3. Overlay shows `{count}...`
4. Submit to ThreadPoolExecutor worker thread
5. Worker calls Claude CLI with all pending image paths
6. On completion, emit `pyqtSignal` back to main thread
7. Main thread updates overlay: delete only the sent images from pending list, update count to remaining pending, append answer (e.g., `0B`, `0ABC`, or `2B` if 2 new captures happened during send)
8. Delete only the sent temporary image files (not newly captured ones)

## Clear Flow

1. User presses `Ctrl+Shift+D`
2. Delete all pending screenshot temp files
3. Clear pending list
4. Overlay shows `0`

## Concurrency Rules

- Capture during send: allowed — new screenshots added to pending list for next send. Controller snapshots the image list at send time (`_sent_images`), so new captures are safe.
- Clear during send: allowed — clears pending list but does not cancel in-flight worker; worker result still updates overlay with answer
- Send during send: ignored — `on_send` is no-op if worker is in-flight (tracked via `_sending` flag)

## Thread Safety

```
Main Thread (Qt Event Loop)
  +-- Overlay: all widget updates
  +-- ScreenshotLayer: create/destroy transparent window
  +-- Controller._finish_send(): via result_signal
  +-- Hotkey signal handlers

Hotkey Thread (pynput listener)
  +-- Only emits pyqtSignal, never touches Qt widgets

Worker Thread (ThreadPoolExecutor, max_workers=1)
  +-- Runs Claude CLI subprocess
  +-- Emits result_signal, never touches Qt widgets
```

## config.json

```json
{
  "hotkeys": {
    "capture": "<ctrl>+<shift>+s",
    "send": "<ctrl>+<shift>+<enter>",
    "clear": "<ctrl>+<shift>+d"
  },
  "overlay": {
    "x": 50,
    "y": 50,
    "opacity": 0.85,
    "font_size": 14,
    "bg_color": "rgba(30, 30, 30, 200)",
    "text_color": "#ffffff"
  },
  "claude": {
    "model": "opus",
    "timeout": 120,
    "prompt_suffix": "只输出正确答案的选项字母（如A、B、C、D），不要输出任何解释。"
  }
}
```

## macOS Permissions Required

| Permission | Purpose | Path |
|------------|---------|------|
| Accessibility | pynput global hotkeys | System Settings > Privacy & Security > Accessibility |
| Screen Recording | QScreen.grabWindow() | System Settings > Privacy & Security > Screen Recording |

## Dependencies

```
PyQt6>=6.6
pynput>=1.7
```

Two third-party dependencies only. Claude CLI assumed pre-installed.
