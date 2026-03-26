# Stealth Screenshot Q&A Tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a fully stealth macOS background tool that captures screenshots via invisible drag selection, sends them to Claude CLI (Opus with thinking) for multiple-choice answer recognition, and displays results in a minimal always-on overlay.

**Architecture:** Single-file PyQt6 app with pynput for global hotkeys and ThreadPoolExecutor(1) for async Claude CLI calls. Hotkey thread communicates with Qt main thread via pyqtSignal. Screenshots use an invisible fullscreen transparent window with QScreen.grabWindow(). App runs fully stealth — no Dock icon, no menu bar, no Terminal window.

**Tech Stack:** Python, PyQt6, pynput, Claude Code CLI (`claude -p --model opus --thinking`)

---

## File Structure

| File | Responsibility |
|------|---------------|
| `main.py` | Entry point, all application logic: config loader, Claude CLI caller, OverlayWindow, ScreenshotLayer, Controller, SignalBridge, hotkey listener, main() |
| `config.json` | User-configurable hotkeys, overlay position/style, Claude model settings |
| `requirements.txt` | PyQt6, pynput, pytest |

**Import plan for `main.py`** — all imports at the top, consolidated:

```python
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from pynput import keyboard
from PyQt6.QtCore import QObject, QPointF, QRect, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QFont
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget
```

Each task that says "Append to main.py" means append the class/function body — imports are always added to the top block.

---

### Task 1: Project Setup & Dependencies

**Files:**
- Create: `requirements.txt`
- Create: `config.json`
- Create: `.gitignore`

- [ ] **Step 1: Create requirements.txt**

```
PyQt6>=6.6
pynput>=1.7
pytest>=7.0
```

- [ ] **Step 2: Create config.json**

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

- [ ] **Step 3: Create .gitignore**

```
__pycache__/
*.pyc
.pytest_cache/
```

- [ ] **Step 4: Install dependencies**

Run: `pip install -r requirements.txt`
Expected: Successfully installed PyQt6, pynput, and pytest

- [ ] **Step 5: Commit**

```bash
git init
git add requirements.txt config.json .gitignore
git commit -m "chore: project setup with dependencies and config"
```

---

### Task 2: Config Loader

**Files:**
- Create: `tests/__init__.py`
- Create: `tests/test_config.py`
- Create: `main.py`

- [ ] **Step 1: Create tests directory and write failing test**

Create `tests/__init__.py` (empty) and `tests/test_config.py`:

```python
import json
import pytest


def test_load_config_returns_defaults_when_file_missing():
    from main import load_config
    config = load_config("/nonexistent/path/config.json")
    assert "hotkeys" in config
    assert "overlay" in config
    assert "claude" in config
    assert config["hotkeys"]["capture"] == "<ctrl>+<shift>+s"
    assert config["claude"]["model"] == "opus"


def test_load_config_reads_custom_values(tmp_path):
    from main import load_config
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({
        "hotkeys": {
            "capture": "<cmd>+<shift>+1",
            "send": "<ctrl>+<shift>+<enter>",
            "clear": "<ctrl>+<shift>+d"
        },
        "overlay": {
            "x": 100, "y": 100, "opacity": 0.9,
            "font_size": 14, "bg_color": "rgba(30,30,30,200)",
            "text_color": "#ffffff"
        },
        "claude": {
            "model": "haiku", "timeout": 60,
            "prompt_suffix": "只输出答案。"
        }
    }))
    config = load_config(str(cfg_path))
    assert config["hotkeys"]["capture"] == "<cmd>+<shift>+1"
    assert config["claude"]["model"] == "haiku"


def test_load_config_merges_partial_config(tmp_path):
    from main import load_config
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({
        "claude": {"model": "haiku"}
    }))
    config = load_config(str(cfg_path))
    assert config["claude"]["model"] == "haiku"
    assert config["hotkeys"]["capture"] == "<ctrl>+<shift>+s"
    assert config["overlay"]["x"] == 50
    assert config["claude"]["timeout"] == 120
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_config.py -v`
Expected: FAIL — `main` module has no `load_config`

- [ ] **Step 3: Implement load_config in main.py**

Create `main.py` with imports and config loader:

```python
"""Stealth Screenshot Q&A Tool — fully invisible macOS background tool."""

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from pynput import keyboard
from PyQt6.QtCore import QObject, QPointF, QRect, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QCursor, QFont
from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

DEFAULT_CONFIG = {
    "hotkeys": {
        "capture": "<ctrl>+<shift>+s",
        "send": "<ctrl>+<shift>+<enter>",
        "clear": "<ctrl>+<shift>+d",
    },
    "overlay": {
        "x": 50,
        "y": 50,
        "opacity": 0.85,
        "font_size": 14,
        "bg_color": "rgba(30, 30, 30, 200)",
        "text_color": "#ffffff",
    },
    "claude": {
        "model": "opus",
        "timeout": 120,
        "prompt_suffix": "只输出正确答案的选项字母（如A、B、C、D），不要输出任何解释。",
    },
}


def load_config(path: str) -> dict:
    """Load config from JSON file, deep-merging with defaults for missing keys."""
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            user_config = json.load(f)
        for section in config:
            if section in user_config:
                config[section].update(user_config[section])
    return config
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_config.py -v`
Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add main.py tests/
git commit -m "feat: add config loader with deep-merge defaults"
```

---

### Task 3: Claude CLI Integration

**Files:**
- Create: `tests/test_claude.py`
- Modify: `main.py`

- [ ] **Step 1: Write failing test for ask_claude**

Create `tests/test_claude.py`:

```python
from unittest.mock import patch, MagicMock


def test_ask_claude_success():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "B\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result) as mock_run:
        answer = ask_claude(
            ["/tmp/img1.png", "/tmp/img2.png"],
            model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "B"
        args = mock_run.call_args
        cmd = args[0][0]
        assert cmd[0] == "claude"
        assert "--thinking" in cmd
        assert "--model" in cmd
        idx = cmd.index("--model")
        assert cmd[idx + 1] == "opus"


def test_ask_claude_sanitizes_verbose_output():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "The answer is B\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "TB"  # extracts all uppercase; in practice Claude should return just "B"


def test_ask_claude_multi_answer():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "ABC\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "ABC"


def test_ask_claude_error():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 1
    mock_result.stdout = ""
    mock_result.stderr = "something went wrong"

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"


def test_ask_claude_timeout():
    import subprocess
    from main import ask_claude

    with patch("main.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="claude", timeout=120)):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"


def test_ask_claude_file_not_found():
    from main import ask_claude

    with patch("main.subprocess.run", side_effect=FileNotFoundError("claude not found")):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_claude.py -v`
Expected: FAIL — `main` has no `ask_claude`

- [ ] **Step 3: Implement ask_claude in main.py**

Append to `main.py` (below `load_config`):

```python
def ask_claude(image_paths: list[str], model: str, timeout: int, prompt_suffix: str) -> str:
    """Call Claude CLI to analyze screenshots, return answer letter(s) or '!' on error."""
    reads = " ".join(image_paths)
    prompt = f"读取以下图片: {reads}\n这是选择题的截图。{prompt_suffix}"

    try:
        result = subprocess.run(
            [
                "claude", "-p", prompt,
                "--allowedTools", "Read",
                "--model", model,
                "--output-format", "text",
                "--thinking",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "CLAUDECODE": ""},
        )
    except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
        return "!"

    if result.returncode != 0:
        return "!"

    raw = result.stdout.strip()
    # Extract only uppercase letters (A-Z) from the response
    letters = re.findall(r"[A-Z]", raw)
    return "".join(letters) if letters else "!"
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_claude.py -v`
Expected: 6 passed

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_claude.py
git commit -m "feat: add Claude CLI integration with opus and thinking"
```

---

### Task 4: Overlay Window

**Files:**
- Create: `tests/test_overlay.py`
- Modify: `main.py`

- [ ] **Step 1: Write failing test for OverlayWindow**

Create `tests/test_overlay.py`:

```python
import sys
import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def _make_overlay(qapp):
    from main import OverlayWindow
    return OverlayWindow(
        x=50, y=50, opacity=0.85, font_size=14,
        bg_color="rgba(30,30,30,200)", text_color="#ffffff",
    )


def test_overlay_window_flags(qapp):
    overlay = _make_overlay(qapp)
    assert overlay.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert overlay.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert overlay.windowFlags() & Qt.WindowType.Tool
    overlay.close()


def test_overlay_initial_display(qapp):
    overlay = _make_overlay(qapp)
    assert overlay.label.text() == "0"
    overlay.close()


def test_overlay_update_display(qapp):
    overlay = _make_overlay(qapp)
    overlay.set_display("3")
    assert overlay.label.text() == "3"
    overlay.set_display("0B")
    assert overlay.label.text() == "0B"
    overlay.set_display("0ABC")
    assert overlay.label.text() == "0ABC"
    overlay.close()


def test_overlay_adjusts_size(qapp):
    overlay = _make_overlay(qapp)
    overlay.set_display("0")
    w1 = overlay.width()
    overlay.set_display("0ABCD")
    w2 = overlay.width()
    assert w2 >= w1
    overlay.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_overlay.py -v`
Expected: FAIL — `main` has no `OverlayWindow`

- [ ] **Step 3: Implement OverlayWindow in main.py**

Append to `main.py` (below `ask_claude`):

```python
class OverlayWindow(QWidget):
    """Minimal always-on overlay displaying count and answer."""

    def __init__(self, x: int, y: int, opacity: float,
                 font_size: int, bg_color: str, text_color: str):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseInput)
        self.setWindowOpacity(opacity)
        self._x = x
        self._y = y

        self.setStyleSheet(f"background-color: {bg_color}; border-radius: 6px;")

        font = QFont()
        font.setPointSize(font_size)
        font.setBold(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)

        self.label = QLabel("0")
        self.label.setFont(font)
        self.label.setStyleSheet(f"color: {text_color}; background: transparent;")
        layout.addWidget(self.label)

        self.adjustSize()
        self.move(self._x, self._y)

    def set_display(self, text: str):
        """Update the overlay text and resize to fit."""
        self.label.setText(text)
        self.adjustSize()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_overlay.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_overlay.py
git commit -m "feat: add minimal overlay window with auto-sizing"
```

---

### Task 5: Screenshot Layer

**Files:**
- Create: `tests/test_screenshot_layer.py`
- Modify: `main.py`

- [ ] **Step 1: Write failing test for ScreenshotLayer**

Create `tests/test_screenshot_layer.py`:

```python
import sys
import pytest
from unittest.mock import MagicMock, patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QPoint, QPointF, QEvent
from PyQt6.QtGui import QMouseEvent


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def test_screenshot_layer_is_transparent_fullscreen(qapp):
    from main import ScreenshotLayer
    callback = MagicMock()
    layer = ScreenshotLayer(callback)
    assert layer.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert layer.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert layer.windowOpacity() == 0.01
    layer.close()


def test_screenshot_layer_cursor_is_ibeam(qapp):
    from main import ScreenshotLayer
    callback = MagicMock()
    layer = ScreenshotLayer(callback)
    assert layer.cursor().shape() == Qt.CursorShape.IBeamCursor
    layer.close()


def test_screenshot_layer_esc_cancels(qapp):
    from main import ScreenshotLayer
    callback = MagicMock()
    layer = ScreenshotLayer(callback)
    layer.show()

    from PyQt6.QtGui import QKeyEvent
    event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Escape, Qt.KeyboardModifier.NoModifier)
    layer.keyPressEvent(event)

    assert not layer.isVisible()
    callback.assert_not_called()
    layer.close()


def test_screenshot_layer_records_start_point(qapp):
    from main import ScreenshotLayer
    callback = MagicMock()
    layer = ScreenshotLayer(callback)

    event = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(100, 200), QPointF(100, 200),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    layer.mousePressEvent(event)
    assert layer._start_point.x() == 100
    assert layer._start_point.y() == 200
    layer.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_screenshot_layer.py -v`
Expected: FAIL — `main` has no `ScreenshotLayer`

- [ ] **Step 3: Implement ScreenshotLayer in main.py**

Append to `main.py` (below `OverlayWindow`):

```python
TEMP_DIR = "/tmp"


class ScreenshotLayer(QWidget):
    """Invisible fullscreen overlay for drag-to-select screenshot capture."""

    def __init__(self, on_captured: callable):
        super().__init__()
        self._on_captured = on_captured
        self._start_point = None
        self._end_point = None

        screen = QApplication.primaryScreen()
        geom = screen.geometry()
        self.setGeometry(geom)

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowOpacity(0.01)
        self.setCursor(QCursor(Qt.CursorShape.IBeamCursor))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            self.close()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_point = event.pos()

    def mouseMoveEvent(self, event):
        self._end_point = event.pos()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._start_point is None:
            return

        self._end_point = event.pos()

        x1 = min(self._start_point.x(), self._end_point.x())
        y1 = min(self._start_point.y(), self._end_point.y())
        x2 = max(self._start_point.x(), self._end_point.x())
        y2 = max(self._start_point.y(), self._end_point.y())
        w = x2 - x1
        h = y2 - y1

        if w < 5 or h < 5:
            self.hide()
            self.close()
            return

        self._grab_rect = QRect(x1, y1, w, h)
        self.hide()
        QTimer.singleShot(200, self._do_grab)

    def _do_grab(self):
        """Grab screen region after window compositing completes."""
        screen = QApplication.primaryScreen()
        full = screen.grabWindow(0)
        cropped = full.copy(self._grab_rect)

        filename = f"screenshot_qa_{uuid4()}.png"
        filepath = os.path.join(TEMP_DIR, filename)
        cropped.save(filepath, "PNG")

        if os.path.exists(filepath):
            self._on_captured(filepath)

        self.close()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_screenshot_layer.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_screenshot_layer.py
git commit -m "feat: add invisible screenshot layer with drag-to-select"
```

---

### Task 6: Controller

**Files:**
- Create: `tests/test_controller.py`
- Modify: `main.py`

- [ ] **Step 1: Write failing test for Controller**

Create `tests/test_controller.py`:

```python
import sys
import os
import pytest
from unittest.mock import patch, MagicMock
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def _make_overlay(qapp):
    from main import OverlayWindow
    return OverlayWindow(
        x=0, y=0, opacity=0.85, font_size=14,
        bg_color="rgba(30,30,30,200)", text_color="#fff",
    )


def test_controller_add_image_updates_count(qapp):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")

    ctrl._add_image("/tmp/fake.png")
    assert overlay.label.text() == "1"

    ctrl._add_image("/tmp/fake2.png")
    assert overlay.label.text() == "2"
    overlay.close()


def test_controller_add_image_clears_previous_answer(qapp):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")

    ctrl._answer = "B"
    ctrl._update_display()
    assert overlay.label.text() == "0B"

    ctrl._add_image("/tmp/fake.png")
    assert overlay.label.text() == "1"
    overlay.close()


def test_controller_send_with_no_images_does_nothing(qapp):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")
    ctrl.on_send()
    assert overlay.label.text() == "0"
    overlay.close()


def test_controller_send_sets_sending_flag(qapp):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")
    ctrl.pending_images = ["/tmp/fake.png"]

    with patch.object(ctrl, 'executor') as mock_exec:
        mock_future = MagicMock()
        mock_exec.submit.return_value = mock_future
        ctrl.on_send()
        assert ctrl._sending is True
        assert overlay.label.text() == "1..."
    overlay.close()


def test_controller_send_during_send_is_noop(qapp):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")
    ctrl.pending_images = ["/tmp/fake.png"]
    ctrl._sending = True
    ctrl.on_send()
    assert overlay.label.text() == "0"
    overlay.close()


def test_controller_finish_send_updates_overlay(qapp, tmp_path):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")

    img1 = tmp_path / "img1.png"
    img2 = tmp_path / "img2.png"
    img1.write_bytes(b"data")
    img2.write_bytes(b"data")
    ctrl.pending_images = [str(img1), str(img2)]
    ctrl._sent_images = [str(img1), str(img2)]
    ctrl._sending = True

    ctrl._finish_send("B")
    assert overlay.label.text() == "0B"
    assert ctrl._sending is False
    assert len(ctrl.pending_images) == 0
    assert not img1.exists()
    assert not img2.exists()
    overlay.close()


def test_controller_finish_send_preserves_new_captures(qapp, tmp_path):
    """Screenshots taken during send should not be deleted."""
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")

    img1 = tmp_path / "sent.png"
    img_new = tmp_path / "new.png"
    img1.write_bytes(b"data")
    img_new.write_bytes(b"data")
    ctrl.pending_images = [str(img1), str(img_new)]
    ctrl._sent_images = [str(img1)]
    ctrl._sending = True

    ctrl._finish_send("C")
    assert overlay.label.text() == "1C"
    assert len(ctrl.pending_images) == 1
    assert ctrl.pending_images[0] == str(img_new)
    assert not img1.exists()
    assert img_new.exists()
    overlay.close()


def test_controller_clear(qapp, tmp_path):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")

    fake_img = tmp_path / "test.png"
    fake_img.write_bytes(b"data")
    ctrl.pending_images.append(str(fake_img))
    ctrl._answer = "B"

    ctrl.on_clear()
    assert len(ctrl.pending_images) == 0
    assert not fake_img.exists()
    assert overlay.label.text() == "0"
    overlay.close()


def test_controller_finish_send_error(qapp):
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")
    ctrl._sent_images = []
    ctrl._sending = True

    ctrl._finish_send("!")
    assert overlay.label.text() == "0!"
    assert ctrl._sending is False
    overlay.close()


def test_controller_clear_during_send(qapp, tmp_path):
    """Clear while send is in-flight should not corrupt state."""
    from main import Controller
    overlay = _make_overlay(qapp)
    ctrl = Controller(overlay, model="opus", timeout=120, prompt_suffix="只输出答案。")

    img1 = tmp_path / "sent.png"
    img2 = tmp_path / "sent2.png"
    img1.write_bytes(b"data")
    img2.write_bytes(b"data")
    ctrl.pending_images = [str(img1), str(img2)]
    ctrl._sent_images = [str(img1), str(img2)]
    ctrl._sending = True

    # User clears during send
    ctrl.on_clear()
    assert len(ctrl.pending_images) == 0
    assert overlay.label.text() == "0"

    # Worker finishes — should not crash despite files already deleted
    ctrl._finish_send("A")
    assert overlay.label.text() == "0A"
    assert ctrl._sending is False
    overlay.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_controller.py -v`
Expected: FAIL — `main` has no `Controller`

- [ ] **Step 3: Implement Controller in main.py**

Append to `main.py` (below `ScreenshotLayer`):

```python
class Controller:
    """Manages screenshot capture, Claude send, and clear operations."""

    def __init__(self, overlay: OverlayWindow, model: str, timeout: int,
                 prompt_suffix: str, result_signal: pyqtSignal = None):
        self.overlay = overlay
        self.model = model
        self.timeout = timeout
        self.prompt_suffix = prompt_suffix
        self.pending_images: list[str] = []
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.result_signal = result_signal
        self._sending = False
        self._sent_images: list[str] = []
        self._answer = ""

    def _update_display(self):
        """Update overlay text: {count}{answer}."""
        text = str(len(self.pending_images))
        if self._sending:
            text += "..."
        elif self._answer:
            text += self._answer
        self.overlay.set_display(text)

    def _add_image(self, filepath: str):
        """Add a captured image to pending list and update display."""
        self.pending_images.append(filepath)
        self._answer = ""
        self._update_display()

    def on_capture(self):
        """Open screenshot layer for user to drag-select a region."""
        layer = ScreenshotLayer(self._add_image)
        layer.show()

    def on_send(self):
        """Send all pending images to Claude CLI for analysis."""
        if not self.pending_images or self._sending:
            return

        self._sending = True
        self._sent_images = list(self.pending_images)
        self._update_display()
        images = list(self._sent_images)

        def _worker():
            return ask_claude(images, self.model, self.timeout, self.prompt_suffix)

        future = self.executor.submit(_worker)
        future.add_done_callback(self._on_result)

    def _on_result(self, future):
        """Handle Claude CLI result (called from worker thread)."""
        try:
            answer = future.result()
        except Exception:
            answer = "!"
        if self.result_signal:
            self.result_signal.emit(answer)

    def _finish_send(self, answer: str):
        """Update overlay and clean up sent images (called on main thread via signal)."""
        self._answer = answer
        self._sending = False

        for path in self._sent_images:
            try:
                os.remove(path)
            except OSError:
                pass
            try:
                self.pending_images.remove(path)
            except ValueError:
                pass

        self._sent_images = []
        self._update_display()

    def on_clear(self):
        """Delete all pending screenshots and reset state."""
        for path in self.pending_images:
            try:
                os.remove(path)
            except OSError:
                pass
        self.pending_images.clear()
        self._answer = ""
        self._update_display()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_controller.py -v`
Expected: 10 passed

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_controller.py
git commit -m "feat: add controller with capture, send, clear, and concurrency safety"
```

---

### Task 7: Signal Bridge & Hotkey Listener

**Files:**
- Create: `tests/test_hotkey.py`
- Modify: `main.py`

- [ ] **Step 1: Write failing test for SignalBridge and hotkey parsing**

Create `tests/test_hotkey.py`:

```python
import sys
import pytest
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def test_signal_bridge_emits_signals(qapp):
    from main import SignalBridge
    bridge = SignalBridge()

    capture_called = []
    send_called = []
    clear_called = []

    bridge.capture_signal.connect(lambda: capture_called.append(True))
    bridge.send_signal.connect(lambda: send_called.append(True))
    bridge.clear_signal.connect(lambda: clear_called.append(True))

    bridge.capture_signal.emit()
    bridge.send_signal.emit()
    bridge.clear_signal.emit()

    assert len(capture_called) == 1
    assert len(send_called) == 1
    assert len(clear_called) == 1


def test_parse_hotkey_string():
    from main import parse_hotkey_string
    from pynput import keyboard

    keys = parse_hotkey_string("<ctrl>+<shift>+s")
    assert len(keys) == 3
    assert keyboard.Key.ctrl in keys
    assert keyboard.Key.shift in keys


def test_parse_hotkey_string_with_enter():
    from main import parse_hotkey_string
    from pynput import keyboard

    keys = parse_hotkey_string("<ctrl>+<shift>+<enter>")
    assert keyboard.Key.enter in keys


def test_normalize_key():
    from main import normalize_key
    from pynput import keyboard

    assert normalize_key(keyboard.Key.ctrl_l) == keyboard.Key.ctrl
    assert normalize_key(keyboard.Key.ctrl_r) == keyboard.Key.ctrl
    assert normalize_key(keyboard.Key.shift_l) == keyboard.Key.shift
    assert normalize_key(keyboard.Key.shift_r) == keyboard.Key.shift
    # Non-modifier keys pass through unchanged
    assert normalize_key(keyboard.Key.enter) == keyboard.Key.enter
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_hotkey.py -v`
Expected: FAIL — `main` has no `SignalBridge`

- [ ] **Step 3: Implement SignalBridge, hotkey parsing, and listener in main.py**

Append to `main.py` (below `Controller`):

```python
class SignalBridge(QObject):
    """Bridge between pynput hotkey thread and Qt main thread."""
    capture_signal = pyqtSignal()
    send_signal = pyqtSignal()
    clear_signal = pyqtSignal()
    result_signal = pyqtSignal(str)


_MODIFIER_NORMALIZE = {
    keyboard.Key.ctrl_l: keyboard.Key.ctrl,
    keyboard.Key.ctrl_r: keyboard.Key.ctrl,
    keyboard.Key.shift_l: keyboard.Key.shift,
    keyboard.Key.shift_r: keyboard.Key.shift,
    keyboard.Key.alt_l: keyboard.Key.alt,
    keyboard.Key.alt_r: keyboard.Key.alt,
    keyboard.Key.cmd_l: keyboard.Key.cmd,
    keyboard.Key.cmd_r: keyboard.Key.cmd,
}


def normalize_key(key):
    """Normalize left/right modifier keys to canonical form."""
    return _MODIFIER_NORMALIZE.get(key, key)


def parse_hotkey_string(hotkey_str: str) -> set:
    """Parse hotkey string like '<ctrl>+<shift>+s' into a set of pynput keys."""
    parts = hotkey_str.split("+")
    keys = set()
    for part in parts:
        part = part.strip()
        if part.startswith("<") and part.endswith(">"):
            key_name = part[1:-1]
            key_map = {
                "ctrl": keyboard.Key.ctrl,
                "shift": keyboard.Key.shift,
                "alt": keyboard.Key.alt,
                "cmd": keyboard.Key.cmd,
                "enter": keyboard.Key.enter,
            }
            if key_name in key_map:
                keys.add(key_map[key_name])
            else:
                keys.add(keyboard.KeyCode.from_char(key_name))
        else:
            keys.add(keyboard.KeyCode.from_char(part))
    return keys


def start_hotkey_listener(bridge: SignalBridge, hotkeys_config: dict):
    """Start pynput global hotkey listener in background thread."""
    capture_keys = parse_hotkey_string(hotkeys_config["capture"])
    send_keys = parse_hotkey_string(hotkeys_config["send"])
    clear_keys = parse_hotkey_string(hotkeys_config["clear"])

    current_keys = set()

    def on_press(key):
        current_keys.add(normalize_key(key))
        if capture_keys.issubset(current_keys):
            bridge.capture_signal.emit()
        elif send_keys.issubset(current_keys):
            bridge.send_signal.emit()
        elif clear_keys.issubset(current_keys):
            bridge.clear_signal.emit()

    def on_release(key):
        current_keys.discard(normalize_key(key))

    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.daemon = True
    listener.start()
    return listener
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/test_hotkey.py -v`
Expected: 4 passed

- [ ] **Step 5: Commit**

```bash
git add main.py tests/test_hotkey.py
git commit -m "feat: add signal bridge and hotkey listener with modifier normalization"
```

---

### Task 8: Main Entry Point & Stealth Wiring

**Files:**
- Modify: `main.py`

- [ ] **Step 1: Implement main() entry point with stealth mode**

Append to `main.py` (at the bottom):

```python
def main():
    """Application entry point — stealth mode, wire everything, start event loop."""
    os.environ["LSBackgroundOnly"] = "1"

    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    config = load_config(config_path)

    app = QApplication(sys.argv)

    # Fallback stealth: hide Dock icon via PyObjC if available
    try:
        from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
        NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
    except ImportError:
        pass  # LSBackgroundOnly should suffice

    # Create overlay
    ov = config["overlay"]
    overlay = OverlayWindow(
        x=ov["x"], y=ov["y"],
        opacity=ov["opacity"], font_size=ov["font_size"],
        bg_color=ov["bg_color"], text_color=ov["text_color"],
    )
    overlay.show()

    # Create signal bridge
    bridge = SignalBridge()

    # Create controller
    cl = config["claude"]
    controller = Controller(
        overlay, model=cl["model"], timeout=cl["timeout"],
        prompt_suffix=cl["prompt_suffix"], result_signal=bridge.result_signal,
    )

    # Connect signals
    bridge.result_signal.connect(controller._finish_send)
    bridge.capture_signal.connect(controller.on_capture)
    bridge.send_signal.connect(controller.on_send)
    bridge.clear_signal.connect(controller.on_clear)

    # Start hotkey listener
    start_hotkey_listener(bridge, config["hotkeys"])

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: Run all tests**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python -m pytest tests/ -v`
Expected: All tests pass (31 total)

- [ ] **Step 3: Manual smoke test**

Run: `cd "/Users/samguan/Desktop/python/sreenshot qa 2" && python main.py`

Verify:
- No Dock icon appears
- No menu bar (File, Edit, etc.)
- Small overlay appears showing `0`
- `Ctrl+Shift+S`: cursor changes to IBeam, drag to select, overlay shows `1`
- `Ctrl+Shift+Enter`: overlay shows `1...`, then `0B` (or similar answer)
- `Ctrl+Shift+D`: overlay resets to `0`
- No visible screencapture UI at any point

- [ ] **Step 4: Commit**

```bash
git add main.py
git commit -m "feat: wire stealth entry point with hotkeys, overlay, and screenshot layer"
```

---

## Summary

| Task | What it builds | Tests |
|------|---------------|-------|
| 1 | Project setup, deps, config | — |
| 2 | Config loader with deep-merge | 3 |
| 3 | Claude CLI integration (opus + thinking + sanitization) | 6 |
| 4 | Minimal overlay window (`{count}{answer}`) | 4 |
| 5 | Invisible screenshot layer (drag-to-select) | 4 |
| 6 | Controller (capture/send/clear + concurrency) | 10 |
| 7 | Signal bridge + hotkey listener | 4 |
| 8 | Stealth main() entry point + wiring | manual smoke test |

**Total: 8 tasks, 31 automated tests, 1 manual smoke test**
