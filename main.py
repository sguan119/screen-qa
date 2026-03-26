"""Stealth Screenshot Q&A Tool — fully invisible macOS background tool."""

import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from pynput import keyboard
from PyQt6.QtCore import QObject, QRect, QTimer, Qt, pyqtSignal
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
    # If output is purely uppercase letters A-E, use directly
    if re.fullmatch(r"[A-E]+", raw):
        return raw
    # Otherwise try to extract answer letters from the last line
    last_line = raw.strip().split("\n")[-1].strip()
    if re.fullmatch(r"[A-E]+", last_line):
        return last_line
    return "!"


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
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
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
        ratio = screen.devicePixelRatio()
        full = screen.grabWindow(0)
        scaled_rect = QRect(
            int(self._grab_rect.x() * ratio),
            int(self._grab_rect.y() * ratio),
            int(self._grab_rect.width() * ratio),
            int(self._grab_rect.height() * ratio),
        )
        cropped = full.copy(scaled_rect)

        filename = f"screenshot_qa_{uuid4()}.png"
        filepath = os.path.join(TEMP_DIR, filename)
        cropped.save(filepath, "PNG")

        if os.path.exists(filepath):
            self._on_captured(filepath)

        self.close()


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
        if hasattr(self, '_active_layer') and self._active_layer and self._active_layer.isVisible():
            return
        self._active_layer = ScreenshotLayer(self._add_image)
        self._active_layer.show()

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
