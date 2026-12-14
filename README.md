# audio-stem-split（一句话拆分音轨）

> **完全本地离线、不上传云端**的音轨分离 AI Skill：把本地音视频文件交给支持 Skill 的 AI 助手（**推荐配合 GPT-6.3 Astra（Codex）运行**，同时兼容 Claude Code / Cursor / OpenClaw / Antigravity 等），**一句话自动路由**完成「去歌声只留口播」与「歌曲按乐器拆 2 / 4 / 6 轨」，并附带自动等长对齐、统一防削峰、逐轨电平体检与空轨 / 串轨复听提醒。

---

## 能做什么（两类高频场景）

| 你直接跟 AI 说的一句话 | 自动执行模式 | 底层离线模型 | 输出结果与提醒 |
|---|---|---|---|
| 「去掉背景歌，只留口播」 | `--mode speech` | `MossFormer2_SE_48K`（12s 重叠窗，不做手工静音门控） | `speech.wav` + `removed.wav`（单声道），提醒对照 `removed.wav` 复听换气与尾字 |
| 「提取歌手人声 / 留纯伴奏」 | `--mode stems-2` | `htdemucs_ft` | `vocals.wav` + `accompaniment.wav` |
| 「把这首歌按乐器拆成单轨」 | `--mode stems-4`（默认） | `htdemucs_ft` | `vocals` / `drums` / `bass` / `other` 四轨 |
| 「拆成六轨，钢琴和吉他单独给我」 | `--mode stems-6` | `htdemucs_6s` | 额外估计 `guitar` / `piano`，**自动检测极弱轨与共享能量并提醒对照 `other` / `bass` 复听** |

核心工程特性：
- **100% 离线沙箱运行**：`isolate.py` 在推理运行时屏蔽 Python 网络连接与域名解析，媒体解码仅放行 `file,pipe`，所有输出严格落在技能目录 `runs/` 下，**绝不覆盖原文件**。
- **不造假、不手工静音**：输出固定 `44.1 kHz / PCM 24-bit WAV`，统一防削峰增益保留轨间相对电平，不自动删弱轨，不伪造“100% 纯净”。
- **结构化自检 JSON**：返回每条输出轨路径、帧数、RMS 电平、相对混音 dB、4× 过采样真峰值、SHA-256 及弱轨 / 共享信号复听标记（`possible_empty`、`weak_check_other`、`check_shared_signal`）。

---

## 推荐搭配模型

- **推荐模型**：**GPT-6.3 Astra（Codex）** — 本 Skill 的整套路由协议、异常排查与多轨自检流程均在 GPT-6.3 Astra 实测跑通，指令遵循和 JSON 结构化结果校验表现最稳。
- 同时兼容支持标准 SKILL.md 的其他 Agent / 客户端（Claude Code / Cursor / OpenClaw / Antigravity 等）。

## 一、安装到你的 AI 助手

### 方式 A：一行命令安装（支持 `skills.sh` 生态）

```bash
npx skills add ajin1024/audio-stem-split
```

### 方式 B：直接克隆到技能目录

```bash
# 通用 Agent 技能目录（或改为 ~/.claude/skills/audio-stem-split）
git clone https://github.com/ajin1024/audio-stem-split.git ~/.agents/skills/audio-stem-split
```

---

## 二、3 步准备本机离线环境（只需配置一次）

> 本 Skill 的推理引擎故意设计为**运行时不联网、不自动装包**，请先按下面 3 步把本机依赖和模型权重准备好。

### 第 1 步：确保本机已安装 FFmpeg

确认终端里可以执行 `ffmpeg -version` 与 `ffprobe -version`：
- Windows：`winget install Gyan.FFmpeg`
- macOS：`brew install ffmpeg`
- Ubuntu / Debian：`sudo apt install ffmpeg`

### 第 2 步：在技能目录内创建独立 Python 虚拟环境

推荐使用 Python `3.10 ~ 3.12`（以下以 Windows PowerShell 为例，macOS / Linux 改用 `python3` 与 `.venv/bin/pip`）：

```powershell
cd <你的技能目录>/audio-stem-split
python -m venv .venv

# 1）先按你的显卡安装 PyTorch（示例为 NVIDIA CUDA 12.8；无独显请去掉 --index-url 装 CPU 版）
.\.venv\Scripts\pip.exe install torch torchaudio --index-url https://download.pytorch.org/whl/cu128

# 2）安装分离依赖
.\.venv\Scripts\pip.exe install -r requirements.txt
```

> 若需要与作者实测环境严格一致，可参考同目录下的 `environment.lock`（实测于 Windows + RTX 4060 Ti）。

### 第 3 步：下载并校验 6 个离线模型权重

```powershell
# 默认从官方源下载并逐一核对 weights.json 中的 SHA-256
.\.venv\Scripts\python.exe download_models.py

# 如需加速 HuggingFace（MossFormer2_SE_48K），可指定镜像：
$env:HF_ENDPOINT = 'https://hf-mirror.com'
.\.venv\Scripts\python.exe download_models.py
```

完成后跑一次预检，返回 `"ok": true` 即大功告成：

```powershell
# Windows
.\split.ps1 --check

# macOS / Linux
bash ./split.sh --check
```

---

## 三、命令行直接调用（不通过 AI 助手也能用）

```powershell
# 去歌声只留口播（默认 context 窗）
.\split.ps1 'D:\path\to\clip.mp4' --mode speech

# 口播尾字/轻声偏虚时，跑 protect 保护档对照
.\split.ps1 'D:\path\to\clip.mp4' --mode speech --profile protect

# 歌曲拆 2 轨 / 4 轨 / 6 轨
.\split.ps1 'D:\path\to\song.wav' --mode stems-2
.\split.ps1 'D:\path\to\song.wav' --mode stems-4
.\split.ps1 'D:\path\to\song.wav' --mode stems-6

# 无独显时显式指定 CPU
.\split.ps1 'D:\path\to\song.wav' --mode stems-4 --device cpu
```

兼容输入格式：`.wav` / `.mp3` / `.m4a` / `.flac` / `.mp4` / `.mov` / `.mkv`。

---

## 四、使用边界与实测提醒

1. **六轨里的乐器名只是模型估计**：实测中，合成键盘/电钢音色经常会分进 `other.wav` 或混进 `bass.wav`，而 `piano.wav` 反而几乎没声。看到 `possible_empty` 或 `weak_check_other` 提醒时，别急着删，先对照 `other` 和 `bass` 逐条听。
2. **去歌声留口播务必对照 `removed.wav`**：遇到背景歌声和说话声强烈重叠时，数字、否定词、换气和句尾轻声可能受损，可叠加 `--profile protect` 再跑一版对照复听。
3. **不承诺每段素材 100% 分净**：开源分离模型效果取决于原始录音信噪比与编曲密度，所有产出都建议最终经人耳复听确认。
4. **整段解码进内存**：主要针对短视频与常规歌曲片段实测；超长录音（数十分钟以上）请先评估本机内存与显存。

---

## 目录结构

```text
audio-stem-split/
├── SKILL.md             # AI 助手读取的一句话路由协议与交付规范
├── split.ps1            # Windows PowerShell 离线入口
├── split.sh             # macOS / Linux Bash 离线入口
├── split.py             # 统一分离引擎（PCM24 导出 + 电平/相关性体检）
├── isolate.py           # 离线网络屏蔽与本目录写入沙箱
├── download_models.py   # 首次配置用：下载并校验 6 个模型权重
├── weights.json         # 6 个离线权重 SHA-256 清单
├── requirements.txt     # 核心运行依赖
├── environment.lock     # 实测验证的完整依赖锁定清单
└── LICENSE              # MIT License
```

## 致谢与上游模型

本 Skill 仅封装本地路由、离线隔离与质量自检协议，底层分离能力来自以下开源项目（使用模型权重请同时遵守各自开源协议）：
- [ClearerVoice-Studio / MossFormer2_SE_48K](https://github.com/modelscope/ClearerVoice-Studio)
- [Meta Research / Demucs (HTDemucs)](https://github.com/facebookresearch/demucs)

---

由 **阿锦AI** 整理开源 · 专注分享好用的 AI 效率工具与实战经验。
