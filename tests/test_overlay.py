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
