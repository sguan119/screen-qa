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
    page_up_called = []
    page_down_called = []

    bridge.capture_signal.connect(lambda: capture_called.append(True))
    bridge.send_signal.connect(lambda: send_called.append(True))
    bridge.clear_signal.connect(lambda: clear_called.append(True))
    bridge.page_up_signal.connect(lambda: page_up_called.append(True))
    bridge.page_down_signal.connect(lambda: page_down_called.append(True))

    bridge.capture_signal.emit()
    bridge.send_signal.emit()
    bridge.clear_signal.emit()
    bridge.page_up_signal.emit()
    bridge.page_down_signal.emit()

    assert len(capture_called) == 1
    assert len(send_called) == 1
    assert len(clear_called) == 1
    assert len(page_up_called) == 1
    assert len(page_down_called) == 1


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


def test_parse_hotkey_string_with_command():
    from main import parse_hotkey_string
    from pynput import keyboard

    keys = parse_hotkey_string("<ctrl>+<shift>+<cmd>")
    assert keyboard.Key.ctrl in keys
    assert keyboard.Key.shift in keys
    assert keyboard.Key.cmd in keys


def test_normalize_key():
    from main import normalize_key
    from pynput import keyboard

    assert normalize_key(keyboard.Key.ctrl_l) == keyboard.Key.ctrl
    assert normalize_key(keyboard.Key.ctrl_r) == keyboard.Key.ctrl
    assert normalize_key(keyboard.Key.shift_l) == keyboard.Key.shift
    assert normalize_key(keyboard.Key.shift_r) == keyboard.Key.shift
    # Non-modifier keys pass through unchanged
    assert normalize_key(keyboard.Key.enter) == keyboard.Key.enter


def test_normalize_key_lowercases_keycode():
    from main import normalize_key
    from pynput import keyboard

    assert normalize_key(keyboard.KeyCode.from_char("S")).char == "s"
