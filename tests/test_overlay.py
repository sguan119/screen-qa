import sys
import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QPointF, QEvent
from PyQt6.QtGui import QMouseEvent


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication(sys.argv)
    yield app


def _make_overlay(qapp):
    from main import OverlayWindow
    return OverlayWindow(
        x=50, y=50, opacity=0.85, font_size=14,
        bg_color="rgba(30,30,30,200)", text_color="#ffffff", text_opacity=0.65,
    )


def test_overlay_window_flags(qapp):
    overlay = _make_overlay(qapp)
    assert overlay.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert overlay.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert overlay.windowFlags() & Qt.WindowType.Tool
    assert overlay.testAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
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


def test_overlay_text_opacity(qapp):
    overlay = _make_overlay(qapp)
    assert overlay.label.graphicsEffect() is None
    assert "#a6ffffff" in overlay.label.styleSheet().lower()
    overlay.close()


def test_overlay_pages_answer_two_words_at_a_time(qapp):
    overlay = _make_overlay(qapp)
    overlay.set_answer_display("one two three four five")
    assert overlay.label.text() == "one two"
    assert not hasattr(overlay, "up_button")
    assert not hasattr(overlay, "down_button")

    overlay.show_next_page()
    assert overlay.label.text() == "three four"

    overlay.show_next_page()
    assert overlay.label.text() == "five"

    overlay.show_previous_page()
    assert overlay.label.text() == "three four"
    overlay.close()


def test_overlay_can_be_dragged(qapp):
    overlay = _make_overlay(qapp)
    overlay.move(50, 50)

    press = QMouseEvent(
        QEvent.Type.MouseButtonPress,
        QPointF(10, 10), QPointF(60, 60),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    overlay.mousePressEvent(press)

    move = QMouseEvent(
        QEvent.Type.MouseMove,
        QPointF(30, 20), QPointF(80, 70),
        Qt.MouseButton.NoButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    overlay.mouseMoveEvent(move)

    release = QMouseEvent(
        QEvent.Type.MouseButtonRelease,
        QPointF(30, 20), QPointF(80, 70),
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
    )
    overlay.mouseReleaseEvent(release)

    assert overlay.pos().x() == 70
    assert overlay.pos().y() == 60
    overlay.close()
