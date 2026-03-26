from unittest.mock import MagicMock, patch


def test_ask_claude_success():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "B\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result) as mock_run:
        answer = ask_claude(
            ["/tmp/img1.png", "/tmp/img2.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "B"
        args = mock_run.call_args
        cmd = args[0][0]
        assert cmd[0] == "claude"
        assert "--effort" in cmd
        assert "--model" in cmd
        idx = cmd.index("--model")
        assert cmd[idx + 1] == "opus"
        prompt = cmd[2]
        assert "Output only the most concise possible final answer in plain text." in prompt
        assert "No bold, no markdown, no bullet points, no labels, no repeated question." in prompt


def test_ask_claude_returns_raw_verbose_output():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "The answer is B\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "The answer is B"


def test_ask_claude_preserves_multiline_output():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "Let me analyze...\nB\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "Let me analyze...\nB"


def test_ask_claude_preserves_answer_prefix():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "答案：2\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "答案：2"


def test_ask_claude_preserves_formatted_output():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "**4**\n\nFF = A ⋈ B（自然连接），合并后属性为 AID, AA, BID, BB，共 4 个。\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "**4**\n\nFF = A ⋈ B（自然连接），合并后属性为 AID, AA, BID, BB，共 4 个。"


def test_ask_claude_preserves_delimited_multi_answer():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "A, B, D\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "A, B, D"


def test_ask_claude_returns_bang_for_empty_stdout():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 0
    mock_result.stdout = "\n"
    mock_result.stderr = ""

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "!"


def test_ask_claude_error():
    from main import ask_claude

    mock_result = MagicMock()
    mock_result.returncode = 1
    mock_result.stdout = ""
    mock_result.stderr = "something went wrong"

    with patch("main.subprocess.run", return_value=mock_result):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "!"


def test_ask_claude_timeout():
    import subprocess

    from main import ask_claude

    with patch("main.subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="claude", timeout=120)):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "!"


def test_ask_claude_file_not_found():
    from main import ask_claude

    with patch("main.subprocess.run", side_effect=FileNotFoundError("claude not found")):
        answer = ask_claude(
            ["/tmp/img.png"],
            model="opus",
            timeout=120,
            prompt_suffix="Output only the answer.",
        )

        assert answer == "!"
