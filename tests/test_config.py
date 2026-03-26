import json
import pytest


def test_load_config_returns_defaults_when_file_missing():
    from main import load_config
    config = load_config("/nonexistent/path/config.json")
    assert "hotkeys" in config
    assert "overlay" in config
    assert "claude" in config
    assert config["hotkeys"]["capture"] == "<ctrl>+<shift>+s"
    assert config["hotkeys"]["send"] == "<ctrl>+<shift>+<cmd>"
    assert config["claude"]["model"] == "claude-opus-4-6"


def test_load_config_reads_custom_values(tmp_path):
    from main import load_config
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({
        "hotkeys": {
            "capture": "<cmd>+<shift>+1",
            "send": "<ctrl>+<shift>+<cmd>",
            "clear": "<ctrl>+<shift>+d"
        },
        "overlay": {
            "x": 100, "y": 100, "opacity": 0.9,
            "font_size": 14, "bg_color": "rgba(30,30,30,200)",
            "text_color": "#ffffff", "text_opacity": 0.5
        },
        "claude": {
            "model": "haiku", "timeout": 60,
            "prompt_suffix": "只输出答案。"
        }
    }))
    config = load_config(str(cfg_path))
    assert config["hotkeys"]["capture"] == "<cmd>+<shift>+1"
    assert config["hotkeys"]["send"] == "<ctrl>+<shift>+<cmd>"
    assert config["claude"]["model"] == "haiku"
    assert config["overlay"]["text_opacity"] == 0.5


def test_load_config_merges_partial_config(tmp_path):
    from main import load_config
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({
        "claude": {"model": "haiku"}
    }))
    config = load_config(str(cfg_path))
    assert config["claude"]["model"] == "haiku"
    assert config["hotkeys"]["capture"] == "<ctrl>+<shift>+s"
    assert config["hotkeys"]["send"] == "<ctrl>+<shift>+<cmd>"
    assert config["overlay"]["x"] == 50
    assert config["overlay"]["text_opacity"] == 0.65
    assert config["claude"]["timeout"] == 120
