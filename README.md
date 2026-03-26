# Screenshot QA Overlay

一个面向 macOS 的轻量级截图问答工具：

- 用全局快捷键框选截图
- 把截图发送给命令行 AI
- 把结果显示在一个始终置顶的小悬浮窗里
- 适合做题、快速看图问答、把图片里的结论压缩成极简答案

当前版本默认调用 **Claude CLI**，但下面也提供了把后端切换成 **Codex CLI** 的详细说明。

---

## 1. 功能概览

- 全局快捷键截图、发送、清空
- 截图文件默认保存在当前启动目录
- 悬浮窗始终置顶，可拖动位置
- 回答显示为“每页两个单词”
- 用键盘 `↑` / `↓` 翻页
- 支持在失去焦点后继续显示悬浮窗
- 支持 `Esc` 取消当前截图
- 支持后台运行和 LaunchAgent 常驻
- 内置调试输出，便于排查权限和 CLI 问题

---

## 2. 工作流

程序的工作方式很简单：

1. 按截图快捷键
2. 鼠标拖拽选择区域
3. 程序把截图暂存到本地目录
4. 按发送快捷键
5. 程序调用 CLI（默认是 Claude CLI）
6. CLI 返回文本答案
7. 悬浮窗显示答案，并按两个单词一页分页

---

## 3. 系统要求

- macOS
- Python 3.10+
- 一个可用的命令行 AI 工具
  - 默认：`claude`
  - 可改成：`codex`

---

## 4. 依赖安装

项目依赖写在 `requirements.txt`：

以下命令默认都在**项目根目录**执行。

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

`requirements.txt` 当前包含：

- `PyQt6`
- `pynput`
- `pytest`

如果你使用 Claude CLI 或 Codex CLI，也要确保对应命令已经装好并且能在终端里直接运行。

---

## 5. macOS 权限

这个项目是否正常工作，最常见的关键点就是系统权限。

### 5.1 全局快捷键权限

如果你希望在别的 App 里也能响应快捷键，需要打开：

- `System Settings -> Privacy & Security -> Accessibility`
- `System Settings -> Privacy & Security -> Input Monitoring`

给你用来启动程序的应用授权，例如：

- `Terminal`
- `iTerm`
- `VS Code`

改完后要**完全退出并重开**那个应用，再重新运行 `python main.py`。

### 5.2 屏幕录制权限

如果截图是空白图、保存失败、或者日志里提到 screen capture，需要打开：

- `System Settings -> Privacy & Security -> Screen Recording`

同样是给你启动程序的应用授权（通常不是 `python` 本身，而是 `Terminal` / `iTerm` / `VS Code`）。

---

## 6. 启动方式

### 6.1 前台运行

```bash
python main.py
```

默认会输出调试日志。

如果你想临时关闭调试日志：

```bash
SQA_DEBUG=0 python main.py
```

### 6.2 后台运行（nohup）

```bash
./scripts/run_background.sh
```

日志位置：

```bash
~/Library/Logs/screenshot_qa.log
```

停止后台进程：

```bash
pkill -f "python .*main.py"
```

### 6.3 用 LaunchAgent 常驻

安装并启动：

```bash
./scripts/install_launchagent.sh
```

卸载：

```bash
./scripts/uninstall_launchagent.sh
```

LaunchAgent 日志：

- `~/Library/Logs/screenshot_qa.launchagent.out.log`
- `~/Library/Logs/screenshot_qa.launchagent.err.log`

### 6.4 运行程序时，不让 Terminal 显示在 Dock / 任务栏

如果你的目标是：

- 程序继续运行
- 悬浮窗继续工作
- 但 `Terminal` 不一直挂在 Dock / 任务栏里

最稳的做法有两种。

#### 做法 A：先后台启动，再退出 Terminal

适合临时使用。

步骤：

```bash
./scripts/run_background.sh
```

看到启动成功后，直接**退出 Terminal 应用本身**即可。

这时：

- `python main.py` 会继续在后台运行
- 悬浮窗会继续工作
- `Terminal` 退出后就不会显示在 Dock / 任务栏

日志可以在这里看：

```bash
~/Library/Logs/screenshot_qa.log
```

停止程序：

```bash
pkill -f "python .*main.py"
```

#### 做法 B：使用 LaunchAgent

适合长期常驻，也是更推荐的方式。

步骤：

```bash
./scripts/install_launchagent.sh
```

安装完成后，你可以：

1. 关闭 Terminal 窗口
2. 直接退出 Terminal 应用

程序仍然会继续运行，因为它已经交给 macOS 的 `launchd` 管理了。

这个方式的好处是：

- 不依赖某个 Terminal 窗口
- 不需要一直开着 Terminal
- Terminal 不会一直显示在 Dock / 任务栏
- 更适合开机自启或长期后台使用

如果要停止：

```bash
./scripts/uninstall_launchagent.sh
```

#### 权限提醒

如果你改成后台或 LaunchAgent 运行后，热键/截图突然失效，通常不是程序坏了，而是**权限授权对象变了**。

要检查这几个权限：

- `Accessibility`
- `Input Monitoring`
- `Screen Recording`

并且要授权给**实际启动程序的那个主体**：

- 如果你是直接在 Terminal 里跑：授权 `Terminal` / `iTerm`
- 如果你是通过 LaunchAgent 跑：通常要授权脚本里实际使用的 `python`

一个简单判断方法：

- 用 `./scripts/install_launchagent.sh` 时，脚本会打印它实际使用的 `python` 路径
- 如果 LaunchAgent 模式下权限不生效，就去系统设置里找这个 `python` 路径对应的项

#### 最简建议

如果你只是想“别让 Terminal 一直挂着”，直接用：

```bash
./scripts/run_background.sh
```

如果你想“以后都常驻，而且完全不依赖 Terminal”，直接用：

```bash
./scripts/install_launchagent.sh
```

---

## 7. 默认快捷键

配置文件在 `config.json`。

默认快捷键：

- 截图：`Ctrl + Shift + S`
- 发送：`Ctrl + Shift + Command`
- 清空：`Ctrl + Shift + D`

回答分页：

- 上一页：`↑`
- 下一页：`↓`

截图过程中：

- 取消截图：`Esc`

---

## 8. 悬浮窗行为

悬浮窗的设计目标是尽量轻、不抢焦点、一直可见。

- 默认显示待发送截图数量
- 发送时显示 `...`
- 收到答案后显示答案内容
- 一次只显示两个单词
- 用 `↑` / `↓` 查看前后页
- 可以用鼠标拖动改变位置

如果悬浮文字看起来太淡或太实，可以在 `config.json` 里调：

```json
"overlay": {
  "text_opacity": 0.65
}
```

---

## 9. 截图保存位置

当前代码默认把截图保存到**启动程序时的当前目录**。

例如你在这个目录运行：

```bash
python main.py
```

那么截图会保存到这个目录下，文件名类似：

```text
screenshot_qa_<uuid>.png
```

注意：

- 截图发送成功后，已发送图片会被删除
- 清空操作也会删除待发送图片

---

## 10. 配置说明

配置文件：`config.json`

当前示例：

```json
{
  "hotkeys": {
    "capture": "<ctrl>+<shift>+s",
    "send": "<ctrl>+<shift>+<cmd>",
    "clear": "<ctrl>+<shift>+d"
  },
  "overlay": {
    "x": 50,
    "y": 50,
    "opacity": 0.85,
    "font_size": 14,
    "bg_color": "rgba(30, 30, 30, 200)",
    "text_color": "#ffffff",
    "text_opacity": 0.65
  },
  "claude": {
    "model": "claude-opus-4-6",
    "timeout": 120,
    "prompt_suffix": "Output only the final answer. Do not include reasoning or explanation."
  }
}
```

说明：

- `hotkeys`：全局快捷键
- `overlay.x/y`：悬浮窗初始位置
- `overlay.opacity`：整个悬浮窗透明度
- `overlay.text_opacity`：文字透明度
- `claude.model`：传给 CLI 的模型名
- `claude.timeout`：CLI 超时时间（秒）
- `claude.prompt_suffix`：附加提示词

虽然配置段名字现在叫 `claude`，但它本质上是“AI CLI 的配置”。如果你切到 Codex CLI，也可以暂时继续沿用这个字段名。

---

## 11. 代码结构

### 11.1 核心文件

- `main.py`
  - 加载配置
  - 创建悬浮窗
  - 注册全局热键
  - 处理截图
  - 调用 CLI
  - 更新回答显示

### 11.2 脚本

- `scripts/run_background.sh`
  - 用 `nohup` 后台启动
- `scripts/install_launchagent.sh`
  - 注册并启动 macOS LaunchAgent
- `scripts/uninstall_launchagent.sh`
  - 卸载 LaunchAgent

### 11.3 测试

- `tests/test_overlay.py`
- `tests/test_hotkey.py`
- `tests/test_controller.py`
- `tests/test_claude.py`
- `tests/test_screenshot_layer.py`
- `tests/test_config.py`

### 11.4 辅助排查

- `test_pynput.py`
  - 用来检查全局按键监听是否可用

---

## 12. 测试

运行全部测试：

```bash
pytest -q
```

运行单个测试文件：

```bash
pytest -q tests/test_overlay.py
pytest -q tests/test_hotkey.py
```

如果只是想确认 `pynput` 有没有权限抓到键盘：

```bash
python test_pynput.py
```

---

## 13. 常见问题排查

### 13.1 热键按了没反应

先看有没有这些日志：

- `This process is not trusted!`
- `Input event monitoring will not be possible...`

如果有，说明没有开：

- `Accessibility`
- `Input Monitoring`

并且要重启你启动程序的终端应用。

### 13.2 截图是空白

通常是没开 `Screen Recording`。

### 13.3 发送后显示 `!`

通常说明 CLI 调用失败、超时、没登录、命令不存在，或者输出格式不符合当前解析逻辑。

先看日志里是否出现：

- `Claude returncode=...`
- `Claude CLI not found in PATH`
- `Claude subprocess timeout`

### 13.4 关闭 Terminal 后程序也退出

不要直接把前台终端进程当常驻服务用。

推荐两种方式：

- `./scripts/run_background.sh`
- `./scripts/install_launchagent.sh`

### 13.5 `Ctrl + C` 退不掉

新版本已经处理了 `SIGINT`，正常应可退出。

如果老进程卡住：

```bash
pkill -f "python .*main.py"
```

---

## 14. 当前默认 CLI：Claude CLI

`main.py` 当前通过 `subprocess.run(...)` 调用：

- 命令：`claude`
- 输入方式：把本地图片完整路径写进 prompt
- 输出方式：读取 stdout 文本

这段逻辑在 `main.py` 的 `ask_claude()` 函数里。

---

## 15. 如何把后端从 Claude CLI 换成 Codex CLI

这一节给的是**最实用的迁移方式**：保留项目其余逻辑不动，只替换 `ask_claude()` 里面的 CLI 调用。

### 15.1 先确认本机 Codex CLI 可用

先在终端执行：

```bash
codex --help
codex exec --help
```

当前本机 `codex` 支持：

- `codex exec [PROMPT]`
- `-i, --image <FILE>...`
- `-m, --model <MODEL>`
- `-o, --output-last-message <FILE>`

也就是说，Codex CLI **可以直接附带图片输入**，这比当前 Claude CLI 的“把图片路径写到 prompt 里”更自然。

### 15.2 最小改法

在 `main.py` 的 `ask_claude()` 里，把 `subprocess.run([...])` 从 `claude ...` 改成 `codex exec ...`。

推荐改法如下：

```python
import tempfile

with tempfile.NamedTemporaryFile(delete=False) as tmp:
    output_path = tmp.name

cmd = [
    "codex",
    "exec",
    prompt,
    "--skip-git-repo-check",
    "--sandbox", "read-only",
    "--ask-for-approval", "never",
    "--model", model,
    "--output-last-message", output_path,
]

for image_path in image_paths:
    cmd.extend(["--image", image_path])

result = subprocess.run(
    cmd,
    capture_output=True,
    text=True,
    timeout=timeout,
    env=os.environ.copy(),
)

with open(output_path, "r", encoding="utf-8") as f:
    raw = f.read().strip()
```

然后把后面的解析逻辑继续复用即可。

### 15.3 为什么推荐 `--output-last-message`

因为当前项目的目标很明确：只要拿到“最终那句答案”。

如果你直接解析 `codex exec` 的控制台输出，后续有可能混入：

- 进度信息
- 辅助输出
- JSON 事件

而 `--output-last-message <FILE>` 更适合这个项目：它直接把最后一条回答写到文件里，拿来显示最省心。

### 15.4 Prompt 应该怎么改

如果切到 Codex CLI，建议把当前 prompt 从“读取本地图片路径”改成“分析附带图片”。

例如：

```python
prompt = (
    "Analyze the attached image files and output only the most concise possible final answer "
    "in plain text. No bold, no markdown, no bullet points, no labels, no repeated question.\n"
    f"{prompt_suffix}"
)
```

这样更符合 `codex exec --image` 的输入方式。

### 15.5 模型字段怎么处理

当前 `config.json` 里是：

```json
"claude": {
  "model": "claude-opus-4-6"
}
```

切到 Codex CLI 后，你有两种做法：

#### 做法 A：只改值，不改字段名

优点：代码改动最少。

例如把：

```json
"model": "claude-opus-4-6"
```

改成你平时给 `codex exec --model` 使用的模型名。

#### 做法 B：把配置段改名

例如从：

```json
"claude": { ... }
```

改成：

```json
"ai_cli": { ... }
```

优点：语义更准确。

缺点：要同步修改 `DEFAULT_CONFIG`、`load_config()`、`main()` 里的读取位置。

如果你只是想快速切换，优先推荐 **做法 A**。

### 15.6 一个更完整的迁移思路

如果你之后打算在多个 CLI 之间切换，建议把 `ask_claude()` 重构成更通用的接口，比如：

```python
def ask_model(image_paths: list[str], provider: str, model: str, timeout: int, prompt_suffix: str) -> str:
    ...
```

然后按 `provider` 分流：

- `claude`
- `codex`

这样以后切换就不需要再改主逻辑。

### 15.7 切换到 Codex CLI 后建议做的验证

完成替换后，建议按顺序验证：

1. `codex exec --help` 正常
2. CLI 已登录
3. 单独手动运行一条带图命令能返回结果
4. 再运行本项目
5. 测试“截图 -> 发送 -> overlay 显示”

可以先单独做一个最小实验：

```bash
codex exec "Describe the attached image in one short line." \
  --image "/absolute/path/to/test.png" \
  --skip-git-repo-check \
  --sandbox read-only \
  --ask-for-approval never
```

如果这一步通了，再接到项目里会更稳。

---

## 16. 后续可扩展方向

如果你准备继续迭代，这个项目很适合往下面几个方向发展：

- 支持 `claude` / `codex` 双后端切换
- 把 provider / model 放到配置文件
- 把 overlay 拖动后的位置写回配置
- 给回答加自动循环翻页
- 把截图历史改成可选保留
- 增加“发送最近一次截图”与“发送全部截图”两种模式

---

## 17. 一句话总结

这是一个“截图 -> 命令行 AI -> 极简悬浮答案”的 macOS 工具。

如果你只想直接用，装好权限后运行 `python main.py` 即可。  
如果你想切换到 Codex CLI，最省事的做法就是：**保留项目主流程不变，只替换 `ask_claude()` 里的 subprocess 调用。**
