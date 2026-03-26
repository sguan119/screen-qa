import sys
import pytest
from unittest.mock import MagicMock, patch
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import Qt, QPoint, QPointF, QEvent, QRect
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
    assert layer.windowFlags() & Qt.WindowType.Tool
    assert layer.windowOpacity() == pytest.approx(1.0, abs=0.01)
    layer.close()


def test_screenshot_layer_cursor_is_ibeam(qapp):
    from main import ScreenshotLayer
    callback = MagicMock()
    layer = ScreenshotLayer(callback)
    assert layer.cursor().shape() == Qt.CursorShape.CrossCursor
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


def test_screenshot_layer_reports_failed_grab(qapp):
    from main import ScreenshotLayer
    callback = MagicMock()
    failed = MagicMock()
    layer = ScreenshotLayer(callback, on_failed=failed)
    layer._start_global = QPoint(0, 0)
    layer._end_global = QPoint(20, 20)

    failed_run = MagicMock()
    failed_run.returncode = 1
    failed_run.stderr = "permission denied"

    with patch("main.subprocess.run", return_value=failed_run):
        layer._do_grab()

    failed.assert_called_once()
    callback.assert_not_called()
