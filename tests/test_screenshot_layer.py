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
    assert layer.windowOpacity() == pytest.approx(0.01, abs=0.005)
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
