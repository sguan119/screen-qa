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
        bg_color="rgba(30,30,30,200)", text_color="#fff", text_opacity=0.65,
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
    assert overlay.label.text() == "B"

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
    assert overlay.label.text() == "B"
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
    assert overlay.label.text() == "C"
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
    assert overlay.label.text() == "!"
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

    # User clears during send — _sending stays True (worker still in flight)
    ctrl.on_clear()
    assert len(ctrl.pending_images) == 0
    assert ctrl._sending is True  # not reset by clear
    assert overlay.label.text() == "0..."  # still shows sending indicator

    # Worker finishes — should not crash despite files already deleted
    ctrl._finish_send("A")
    assert overlay.label.text() == "A"
    assert ctrl._sending is False
    overlay.close()
