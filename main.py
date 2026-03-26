"""Stealth Screenshot Q&A Tool — fully invisible macOS background tool."""

import json
import os
import re
import subprocess
import sys
import signal
from concurrent.futures import ThreadPoolExecutor
from typing import Callable
from uuid import uuid4

from pynput import keyboard
from PyQt6.QtCore import QObject, QPoint, QRect, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QWidget,
)

DEFAULT_CONFIG = {
    "hotkeys": {
        "capture": "<ctrl>+<shift>+s",
        "send": "<ctrl>+<shift>+<cmd>",
        "clear": "<ctrl>+<shift>+d",
    },
    "storage": {
        # Where to save captured screenshots.
        # "." means the current working directory you launched `python main.py` from.
        "dir": ".",
        # Fallback if the chosen dir isn't writable/creatable.
        "fallback_dir": "/tmp",
    },
    "overlay": {
        "x": 50,
        "y": 50,
        "opacity": 0.85,
        "font_size": 14,
        "bg_color": "rgba(30, 30, 30, 200)",
        "text_color": "#ffffff",
        "text_opacity": 0.65,
    },
    "claude": {
        "model": "claude-opus-4-6",
        "timeout": 120,
        "prompt_suffix": "Output only the final answer. Do not include reasoning or explanation.",
    },
}

# Debug logging is on by default for easier troubleshooting.
# Set `SQA_DEBUG=0` to silence it if needed.
DEBUG = os.environ.get("SQA_DEBUG", "1").strip() != "0"


def safe_print(*args, **kwargs):
    try:
        print(*args, **kwargs)
    except (BrokenPipeError, OSError):
        # If the launching terminal closes, stdout/stderr may break; keep running.
        pass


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
    """Call Claude CLI to analyze screenshots and return a concise final answer."""
    reads = "\n".join(f"- `{path}`" for path in image_paths)
    prompt = (
        "Read the following local image files exactly by their full paths (paths may contain spaces):\n"
        f"{reads}\n"
        "Output only the most concise possible final answer in plain text. No bold, no markdown, no bullet points, no labels, no repeated question.\n"
        f"{prompt_suffix}"
    )

    try:
        if DEBUG:
            safe_print(f"[DEBUG] Claude prompt image_count={len(image_paths)} model={model}", flush=True)
        result = subprocess.run(
            [
                "claude", "-p", prompt,
                "--allowedTools", "Read",
                "--model", model,
                "--output-format", "text",
                "--effort", "medium",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, "CLAUDECODE": ""},
        )
    except subprocess.TimeoutExpired:
        if DEBUG:
            safe_print("[DEBUG] Claude subprocess timeout", flush=True)
        return "!"
    except FileNotFoundError:
        if DEBUG:
            safe_print("[DEBUG] Claude CLI not found in PATH", flush=True)
        return "!"
    except OSError as exc:
        if DEBUG:
            safe_print(f"[DEBUG] Claude subprocess OS error: {exc}", flush=True)
        return "!"

    if DEBUG:
        stdout_preview = result.stdout.strip().replace("\n", "\\n")[:300]
        stderr_preview = result.stderr.strip().replace("\n", "\\n")[:300]
        safe_print(
            f"[DEBUG] Claude returncode={result.returncode} stdout={stdout_preview!r} stderr={stderr_preview!r}",
            flush=True,
        )

    if result.returncode != 0:
        return "!"

    raw = result.stdout.strip()
    return raw or "!"


class OverlayWindow(QWidget):
    """Minimal always-on overlay displaying count and answer."""

    def __init__(self, x: int, y: int, opacity: float,
                 font_size: int, bg_color: str, text_color: str, text_opacity: float = 1.0):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )
        # macOS: `Qt.Tool` windows may hide when the app deactivates (clicking other apps).
        # Keep the overlay visible even when inactive.
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow, True)
        # Avoid stealing focus on show (also helps with "stealth" behavior).
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowOpacity(opacity)
        self._x = x
        self._y = y
        self._drag_offset: QPoint | None = None

        self.setStyleSheet(f"background-color: {bg_color}; border-radius: 6px;")

        font = QFont()
        font.setPointSize(font_size)
        font.setBold(True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(6)

        self.label = QLabel("0")
        self.label.setFont(font)
        self._text_css_color = self._css_color_with_opacity(text_color, text_opacity)
        self.label.setStyleSheet(f"color: {self._text_css_color}; background: transparent;")
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.label)

        self._answer_pages: list[str] = []
        self._page_index = 0

        self.adjustSize()
        self.move(self._x, self._y)

    @staticmethod
    def _css_color_with_opacity(color: str, opacity: float) -> str:
        alpha = max(0.0, min(1.0, opacity))
        qcolor = QColor(color)
        if not qcolor.isValid():
            qcolor = QColor("#ffffff")
        qcolor.setAlphaF(alpha)
        return qcolor.name(QColor.NameFormat.HexArgb)

    def showEvent(self, event):
        """After window is shown, set native macOS window level to stay above everything."""
        super().showEvent(event)
        QTimer.singleShot(100, self._set_native_level)

    def _set_native_level(self):
        try:
            from AppKit import NSApp
            for w in NSApp.windows():
                if w.frame().origin.x == self._x and w.frame().origin.y >= 0:
                    w.setLevel_(1000)  # kCGMaximumWindowLevelKey
                    w.setCollectionBehavior_(1 << 0 | 1 << 1)  # canJoinAllSpaces | fullScreenAuxiliary
                    break
        except Exception:
            pass

    def set_display(self, text: str):
        """Update the overlay text and resize to fit."""
        self._answer_pages = []
        self._page_index = 0
        self.label.setText(text)
        self.adjustSize()

    def set_answer_display(self, text: str):
        """Display the answer in two-word pages."""
        words = re.findall(r"\S+", text)
        if not words:
            self.set_display("")
            return
        self._answer_pages = [" ".join(words[i:i + 2]) for i in range(0, len(words), 2)]
        self._page_index = 0
        self._render_current_page()

    def _render_current_page(self):
        if not self._answer_pages:
            self.label.setText("")
            self.adjustSize()
            return
        self.label.setText(self._answer_pages[self._page_index])
        self.adjustSize()

    def show_previous_page(self):
        if self._answer_pages and self._page_index > 0:
            self._page_index -= 1
            self._render_current_page()

    def show_next_page(self):
        if self._answer_pages and self._page_index < len(self._answer_pages) - 1:
            self._page_index += 1
            self._render_current_page()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            new_pos = event.globalPosition().toPoint() - self._drag_offset
            self.move(new_pos)
            self._x = new_pos.x()
            self._y = new_pos.y()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = None
            self._x = self.x()
            self._y = self.y()
            event.accept()
            return
        super().mouseReleaseEvent(event)


def resolve_screenshot_dir(storage_dir: str, fallback_dir: str) -> str:
    storage_dir = (storage_dir or ".").strip()
    fallback_dir = (fallback_dir or "/tmp").strip()

    def _abs(path: str) -> str:
        expanded = os.path.expanduser(path)
        if os.path.isabs(expanded):
            return expanded
        return os.path.abspath(os.path.join(os.getcwd(), expanded))

    target = _abs(storage_dir)
    try:
        os.makedirs(target, exist_ok=True)
        test_path = os.path.join(target, ".codex_write_test")
        with open(test_path, "w", encoding="utf-8") as f:
            f.write("ok")
        os.remove(test_path)
        return target
    except Exception:
        target = _abs(fallback_dir)
        try:
            os.makedirs(target, exist_ok=True)
        except Exception:
            pass
        return target


class ScreenshotLayer(QWidget):
    """Invisible fullscreen overlay for drag-to-select screenshot capture."""

    def __init__(self, on_captured: Callable[[str], None], output_dir: str | None = None,
                 on_failed: Callable[[], None] | None = None):
        super().__init__()
        self._on_captured = on_captured
        self._on_failed = on_failed
        self._output_dir = output_dir or os.getcwd()
        self._start_point = None
        self._end_point = None
        self._start_global = None
        self._end_global = None

        screen = QApplication.primaryScreen()
        geom = screen.virtualGeometry() if screen else QRect(0, 0, 800, 600)
        self.setGeometry(geom)

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, False)  # need focus for mouse events
        self.setWindowOpacity(1.0)
        self.setCursor(QCursor(Qt.CursorShape.CrossCursor))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._cancel_shortcut = QShortcut(QKeySequence("Escape"), self)
        self._cancel_shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
        self._cancel_shortcut.activated.connect(self._cancel_capture)
        if DEBUG:
            safe_print(f"[DEBUG] ScreenshotLayer created, geom={geom}, visible={self.isVisible()}", flush=True)

    @staticmethod
    def _restore_background():
        try:
            from AppKit import NSApplication, NSApplicationActivationPolicyAccessory
            NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        except ImportError:
            pass

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self._take_focus)

    def _take_focus(self):
        try:
            self.raise_()
            self.activateWindow()
            self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        except Exception:
            pass

    def _cancel_capture(self):
        self.hide()
        self._restore_background()
        self.close()

    def _report_failure(self, message: str):
        safe_print(message, file=sys.stderr, flush=True)
        if self._on_failed:
            try:
                self._on_failed()
            except Exception:
                pass

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self._cancel_capture()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if DEBUG:
            safe_print(f"[DEBUG] mousePressEvent pos={event.pos()}", flush=True)
        if event.button() == Qt.MouseButton.LeftButton:
            self._start_point = event.pos()
            self._end_point = self._start_point
            self._start_global = event.globalPosition().toPoint()
            self._end_global = self._start_global
            self.update()

    def mouseMoveEvent(self, event):
        self._end_point = event.pos()
        self._end_global = event.globalPosition().toPoint()
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._start_point is None:
            return

        self._end_point = event.pos()
        self._end_global = event.globalPosition().toPoint()

        x1 = min(self._start_point.x(), self._end_point.x())
        y1 = min(self._start_point.y(), self._end_point.y())
        x2 = max(self._start_point.x(), self._end_point.x())
        y2 = max(self._start_point.y(), self._end_point.y())
        w = x2 - x1
        h = y2 - y1

        if DEBUG:
            safe_print(f"[DEBUG] mouseReleaseEvent rect=({x1}, {y1}, {w}, {h})", flush=True)

        if w < 5 or h < 5:
            self._cancel_capture()
            return

        self._grab_rect = QRect(x1, y1, w, h)
        self.hide()
        QTimer.singleShot(200, self._do_grab)

    def paintEvent(self, event):
        # Keep the capture layer visually transparent; mouse drag still defines the grab area.
        return

    def _do_grab(self):
        """Grab screen region after window compositing completes."""
        filepath = os.path.join(self._output_dir, f"screenshot_qa_{uuid4()}.png")
        try:
            if self._start_global and self._end_global:
                gx1 = min(self._start_global.x(), self._end_global.x())
                gy1 = min(self._start_global.y(), self._end_global.y())
                gx2 = max(self._start_global.x(), self._end_global.x())
                gy2 = max(self._start_global.y(), self._end_global.y())
                grab_global = QRect(gx1, gy1, gx2 - gx1, gy2 - gy1)
            else:
                grab_global = QRect(self.mapToGlobal(self._grab_rect.topLeft()), self._grab_rect.size())

            if sys.platform == "darwin":
                result = subprocess.run(
                    [
                        "screencapture",
                        "-x",
                        f"-R{grab_global.x()},{grab_global.y()},{grab_global.width()},{grab_global.height()}",
                        filepath,
                    ],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if result.returncode != 0 or not os.path.exists(filepath) or os.path.getsize(filepath) == 0:
                    stderr = result.stderr.strip() if result.stderr else "unknown error"
                    self._report_failure(
                        f"[ERROR] screencapture failed: {stderr} (check Screen Recording permission)."
                    )
                    return
            else:
                screen = QApplication.screenAt(grab_global.center()) or QApplication.primaryScreen()
                if screen is None:
                    self._report_failure("[ERROR] No screen found for selected capture region.")
                    return

                screen_geom = screen.geometry()
                local_rect = QRect(
                    grab_global.x() - screen_geom.x(),
                    grab_global.y() - screen_geom.y(),
                    grab_global.width(),
                    grab_global.height(),
                )

                ratio = screen.devicePixelRatio()
                full = screen.grabWindow(0)
                if full.isNull():
                    self._report_failure(
                        "[ERROR] Screen grab returned empty image (likely missing Screen Recording permission)."
                    )
                    return

                scaled_rect = QRect(
                    int(local_rect.x() * ratio),
                    int(local_rect.y() * ratio),
                    int(local_rect.width() * ratio),
                    int(local_rect.height() * ratio),
                )
                cropped = full.copy(scaled_rect)
                if cropped.isNull():
                    self._report_failure(
                        "[ERROR] Cropped screenshot is empty (likely missing Screen Recording permission)."
                    )
                    return

                ok = cropped.save(filepath, "PNG")
                if not ok:
                    self._report_failure(
                        "[ERROR] Screenshot save failed. If screenshots are blank, enable Screen Recording permission for the app you run this from."
                    )
                    return
        except Exception as exc:
            self._report_failure(f"[ERROR] Screenshot capture failed: {exc}")
            return
        try:
            if os.path.exists(filepath):
                if DEBUG:
                    safe_print(f"[DEBUG] screenshot saved: {filepath}", flush=True)
                self._on_captured(filepath)
        finally:
            self._restore_background()
            self.close()


class Controller:
    """Manages screenshot capture, Claude send, and clear operations."""

    def __init__(self, overlay: OverlayWindow, model: str, timeout: int,
                 prompt_suffix: str, result_signal: pyqtSignal = None,
                 screenshot_dir: str | None = None):
        self.overlay = overlay
        self.model = model
        self.timeout = timeout
        self.prompt_suffix = prompt_suffix
        self.screenshot_dir = screenshot_dir or os.getcwd()
        self.pending_images: list[str] = []
        self.executor = ThreadPoolExecutor(max_workers=1)
        self.result_signal = result_signal
        self._sending = False
        self._sent_images: list[str] = []
        self._answer = ""

    def _update_display(self):
        """Update overlay text: {count}{answer}."""
        if self._sending:
            self.overlay.set_display(f"{len(self.pending_images)}...")
        elif self._answer:
            self.overlay.set_answer_display(self._answer)
        else:
            self.overlay.set_display(str(len(self.pending_images)))

    def _add_image(self, filepath: str):
        """Add a captured image to pending list and update display."""
        self.pending_images.append(filepath)
        self._answer = ""
        self._update_display()
        if DEBUG:
            safe_print(f"[DEBUG] queued screenshot count={len(self.pending_images)} path={filepath}", flush=True)

    def _on_capture_failed(self):
        self._answer = "!"
        self._update_display()
        if DEBUG:
            safe_print("[DEBUG] capture failed; display set to '!'", flush=True)

    def on_capture(self):
        """Open screenshot layer for user to drag-select a region."""
        if DEBUG:
            safe_print("[DEBUG] on_capture slot called!", flush=True)

        active_layer = getattr(self, "_active_layer", None)
        if active_layer is not None:
            try:
                if active_layer.isVisible():
                    if DEBUG:
                        safe_print("[DEBUG] capture ignored: screenshot layer already visible", flush=True)
                    active_layer.raise_()
                    active_layer.activateWindow()
                    return
            except RuntimeError:
                # The underlying Qt object may have been deleted (WA_DeleteOnClose).
                self._active_layer = None
        # Temporarily activate app so the layer can receive mouse events
        try:
            from AppKit import NSApplication, NSApplicationActivationPolicyRegular
            NSApplication.sharedApplication().setActivationPolicy_(NSApplicationActivationPolicyRegular)
            NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        except ImportError:
            pass
        self._active_layer = ScreenshotLayer(
            self._add_image,
            output_dir=self.screenshot_dir,
            on_failed=self._on_capture_failed,
        )
        try:
            self._active_layer.destroyed.connect(lambda *_: setattr(self, "_active_layer", None))
        except Exception:
            pass
        self._active_layer.show()
        self._active_layer.raise_()
        self._active_layer.activateWindow()
        if DEBUG:
            try:
                safe_print(f"[DEBUG] layer shown, visible={self._active_layer.isVisible()}", flush=True)
            except RuntimeError:
                self._active_layer = None

    def on_send(self):
        """Send all pending images to Claude CLI for analysis."""
        if not self.pending_images:
            if DEBUG:
                safe_print("[DEBUG] on_send ignored: no pending images", flush=True)
            return
        if self._sending:
            if DEBUG:
                safe_print("[DEBUG] on_send ignored: already sending", flush=True)
            return

        self._sending = True
        self._sent_images = list(self.pending_images)
        self._update_display()
        images = list(self._sent_images)
        if DEBUG:
            safe_print(f"[DEBUG] sending {len(images)} image(s) to Claude", flush=True)

        def _worker():
            if DEBUG:
                safe_print("[DEBUG] Claude subprocess started", flush=True)
            return ask_claude(images, self.model, self.timeout, self.prompt_suffix)

        future = self.executor.submit(_worker)
        future.add_done_callback(self._on_result)

    def _on_result(self, future):
        """Handle Claude CLI result (called from worker thread)."""
        try:
            answer = future.result()
        except Exception:
            answer = "!"
        if DEBUG:
            safe_print(f"[DEBUG] Claude subprocess finished answer={answer!r}", flush=True)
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
        if DEBUG:
            safe_print(f"[DEBUG] display updated answer={answer!r} pending={len(self.pending_images)}", flush=True)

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
    page_up_signal = pyqtSignal()
    page_down_signal = pyqtSignal()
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
    normalized = _MODIFIER_NORMALIZE.get(key, key)
    # When Shift is held, pynput may report letters as uppercase KeyCode chars (e.g. "S").
    # Our hotkey config uses lowercase letters, so normalize to lowercase for matching.
    try:
        if isinstance(normalized, keyboard.KeyCode) and normalized.char:
            return keyboard.KeyCode.from_char(normalized.char.lower())
    except Exception:
        pass
    return normalized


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
                keys.add(keyboard.KeyCode.from_char(key_name.lower()))
        else:
            keys.add(keyboard.KeyCode.from_char(part.lower()))
    return keys


def start_hotkey_listener(bridge: SignalBridge, hotkeys_config: dict):
    """Start pynput global hotkey listener in background thread."""
    capture_keys = parse_hotkey_string(hotkeys_config["capture"])
    send_keys = parse_hotkey_string(hotkeys_config["send"])
    clear_keys = parse_hotkey_string(hotkeys_config["clear"])

    current_keys = set()

    def on_press(key):
        normalized_key = normalize_key(key)
        current_keys.add(normalized_key)
        if DEBUG:
            safe_print(f"[DEBUG] key={key} current={current_keys}", flush=True)
        if normalized_key == keyboard.Key.up:
            if DEBUG:
                safe_print("[DEBUG] PAGE UP key matched!", flush=True)
            bridge.page_up_signal.emit()
        elif normalized_key == keyboard.Key.down:
            if DEBUG:
                safe_print("[DEBUG] PAGE DOWN key matched!", flush=True)
            bridge.page_down_signal.emit()
        elif capture_keys.issubset(current_keys):
            if DEBUG:
                safe_print("[DEBUG] CAPTURE hotkey matched!", flush=True)
            bridge.capture_signal.emit()
        elif send_keys.issubset(current_keys):
            if DEBUG:
                safe_print("[DEBUG] SEND hotkey matched!", flush=True)
            bridge.send_signal.emit()
        elif clear_keys.issubset(current_keys):
            if DEBUG:
                safe_print("[DEBUG] CLEAR hotkey matched!", flush=True)
            bridge.clear_signal.emit()

    def on_release(key):
        current_keys.discard(normalize_key(key))

    listener = keyboard.Listener(on_press=on_press, on_release=on_release)
    listener.daemon = True
    listener.start()
    return listener


def install_process_signal_handlers(app: QApplication):
    """Allow Ctrl+C / SIGTERM to stop the Qt event loop cleanly."""

    def _handle_exit_signal(signum, _frame):
        if DEBUG:
            safe_print(f"[DEBUG] received signal={signum}, quitting app", flush=True)
        app.quit()

    if hasattr(signal, "SIGINT"):
        signal.signal(signal.SIGINT, _handle_exit_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_exit_signal)

    # Keep Python waking up often enough to process signal handlers while Qt owns the main loop.
    signal_timer = QTimer()
    signal_timer.setInterval(200)
    signal_timer.timeout.connect(lambda: None)
    signal_timer.start()
    return signal_timer


def main():
    """Application entry point — stealth mode, wire everything, start event loop."""
    os.environ["LSBackgroundOnly"] = "1"

    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    config = load_config(config_path)

    # If you close Terminal, the process may receive SIGHUP; ignore so it can keep running.
    try:
        if hasattr(signal, "SIGHUP"):
            signal.signal(signal.SIGHUP, signal.SIG_IGN)
    except Exception:
        pass

    # macOS permissions: global hotkeys need Accessibility/Input Monitoring; screenshots need Screen Recording.
    if sys.platform == "darwin":
        try:
            import ApplicationServices as AS

            if not AS.AXIsProcessTrusted():
                safe_print(
                    "This process is not trusted! Global hotkeys won't work in other apps until enabled.\n"
                    "Fix: System Settings → Privacy & Security → Accessibility (and Input Monitoring) → enable your Terminal/iTerm/IDE.\n"
                    "Then fully quit and reopen that app, and rerun `python main.py`.\n",
                    file=sys.stderr,
                    flush=True,
                )

            try:
                if hasattr(AS, "CGPreflightScreenCaptureAccess") and not AS.CGPreflightScreenCaptureAccess():
                    safe_print(
                        "Screen Recording permission is not granted. Captured screenshots may be blank.\n"
                        "Fix: System Settings → Privacy & Security → Screen Recording → enable your Terminal/iTerm/IDE.\n",
                        file=sys.stderr,
                        flush=True,
                    )
                    if hasattr(AS, "CGRequestScreenCaptureAccess"):
                        try:
                            AS.CGRequestScreenCaptureAccess()
                        except Exception:
                            pass
            except Exception:
                pass
        except Exception:
            pass

    app = QApplication(sys.argv)
    app._signal_timer = install_process_signal_handlers(app)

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
        text_opacity=ov.get("text_opacity", 1.0),
    )
    overlay.show()

    # Create signal bridge
    bridge = SignalBridge()

    # Create controller
    cl = config["claude"]
    st = config.get("storage", {})
    screenshot_dir = resolve_screenshot_dir(st.get("dir", "."), st.get("fallback_dir", "/tmp"))
    if DEBUG:
        safe_print(f"[DEBUG] screenshot_dir={screenshot_dir}", flush=True)
    controller = Controller(
        overlay, model=cl["model"], timeout=cl["timeout"],
        prompt_suffix=cl["prompt_suffix"], result_signal=bridge.result_signal,
        screenshot_dir=screenshot_dir,
    )

    # Connect signals
    bridge.result_signal.connect(controller._finish_send)
    bridge.capture_signal.connect(controller.on_capture)
    bridge.send_signal.connect(controller.on_send)
    bridge.clear_signal.connect(controller.on_clear)
    bridge.page_up_signal.connect(overlay.show_previous_page)
    bridge.page_down_signal.connect(overlay.show_next_page)

    # Start hotkey listener
    start_hotkey_listener(bridge, config["hotkeys"])

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
