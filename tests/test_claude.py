from unittest.mock import patch, MagicMock


def test_ask_claude_success():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "B\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result) as mock_run:
        answer = ask_claude(
            ["/tmp/img1.png", "/tmp/img2.png"],
            model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "B"
        args = mock_run.call_args
        cmd = args[0][0]
        assert cmd[0] == "claude"
        assert "--thinking" in cmd
        assert "--model" in cmd
        idx = cmd.index("--model")
        assert cmd[idx + 1] == "opus"


def test_ask_claude_rejects_verbose_output():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "The answer is B\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"  # verbose output is rejected, only clean A-E letters accepted


def test_ask_claude_extracts_last_line_answer():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "Let me analyze...\nB\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "B"  # extracts clean answer from last line


def test_ask_claude_multi_answer():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "ABC\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "ABC"


def test_ask_claude_error():
    from main import ask_claude
    mock_result = MagicMock()
    mock_result.returncode = 1
    mock_result.stdout = ""
    mock_result.stderr = "something went wrong"

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"


def test_ask_claude_timeout():
    import subprocess
    from main import ask_claude

    with patch("main.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="claude", timeout=120)):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"


def test_ask_claude_file_not_found():
    from main import ask_claude

    with patch("main.subprocess.run", side_effect=FileNotFoundError("claude not found")):
        answer = ask_claude(
            ["/tmp/img.png"], model="opus", timeout=120,
            prompt_suffix="只输出答案。",
        )
        assert answer == "!"
