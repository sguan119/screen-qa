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
