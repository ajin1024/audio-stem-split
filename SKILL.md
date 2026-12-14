---
name: audio-stem-split
description: 一句话拆分音轨（本地离线，不上传云端）：输入任意本地音视频文件（wav/mp3/m4a/flac/mp4/mov/mkv），一句话自动路由完成「去歌声只留口播」「提取歌手/纯伴奏（2轨）」「按乐器拆单轨（4轨：人声/鼓/贝斯/其他；6轨：额外估计吉他/钢琴）」。支持自动等长对齐、统一防削峰、逐轨电平体检与空轨/串轨复听提醒。用户说“一句话拆音轨”“去掉歌声只留口播”“去掉背景歌提取口播”“拆人声和伴奏”“把这首歌按乐器拆成单轨/拆鼓贝斯钢琴”时使用。
---

# audio-stem-split（一句话拆分音轨）

完全本地离线的音轨分离技能。不联网、不上传音视频、不执行安装、不修改原输入文件，固定输出 `44.1 kHz / PCM 24-bit WAV` 与结构化自检 JSON。

## 一、一句话意图路由规则

收到用户的自然语言需求后，按以下规则直接映射到 `--mode` 与可选参数：

| 用户一句话典型表达 | 目标 `--mode` | 默认模型 / 参数 | 产出音轨 | 交付与复听提醒 |
|---|---|---|---|---|
| 只说「提取人声」，说唱并存或素材内容未知 | **先确认再跑** | — | — | 先问「要保留说话口播，还是演唱人声？」确认后再用 `speech` 或 `stems-2` |
| 「去掉视频/录音里的歌声和伴奏，只留说话声/口播/解说」 | `speech` | `MossFormer2_SE_48K`，默认 `--profile context`（12s 窗 / 6s 步进 / Hann 重叠相加，无手工静音） | `speech.wav`、`removed.wav`（单声道） | 必须对照 `removed.wav` 复听数字、否定词、换气和句尾轻声；若尾字/轻声偏虚，可加 `--profile protect` 另跑一份对照 |
| 「提取歌手人声 / 去掉原唱留纯伴奏 / 拆人声和伴奏」 | `stems-2` | `htdemucs_ft`（`shifts=1, overlap=0.25, seed=428`） | `vocals.wav`、`accompaniment.wav` | `accompaniment` 为输入减去 `vocals`，含分离残差；适合取人声或常规消原唱 |
| 「把这首歌拆成单轨 / 拆人声、鼓、贝斯和其他乐器」 | `stems-4` | `htdemucs_ft`（默认推荐） | `vocals.wav`、`drums.wav`、`bass.wav`、`other.wav` | 常规剪辑最稳；键盘与吉他归入 `other.wav` |
| 「把钢琴和吉他也要单独拆出来 / 拆六轨」 | `stems-6` | `htdemucs_6s`（仅按需启用） | `vocals`、`drums`、`bass`、`other`、`guitar`、`piano` | **必须展示弱轨/错分提醒**：合成键盘常落入 `other` 或 `bass` 而非 `piano`；无论是否触发告警，都要提醒连听 `piano / other / guitar / bass` |

## 二、标准执行流程

设 `<SKILL_DIR>` 为本技能所在目录（即本 `SKILL.md` 所在文件夹）：
- **Windows 入口**：`<SKILL_DIR>/split.ps1`
- **macOS / Linux 入口**：`<SKILL_DIR>/split.sh`

### 第 1 步：环境与权重预检（首次调用或怀疑异常时先执行）

Windows PowerShell：
```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
& '<SKILL_DIR>\split.ps1' --check
```

macOS / Linux：
```bash
bash '<SKILL_DIR>/split.sh' --check
```

- 校验项：只读 Python 解释器、核心包版本、`ffmpeg`/`ffprobe`、GPU/CPU 设备、以及 `weights.json` 中 6 个离线权重文件的完整 SHA-256。
- **严禁**在运行技能时擅自联网下载或对已有环境执行 `pip install`。如尚未准备好环境或离线权重，请引导用户先按 `README.md` 完成本地配置（创建 `.venv` 并运行 `download_models.py`）。

### 第 2 步：运行音轨分离（仅需一条命令）

Windows PowerShell 示例（macOS / Linux 将 `split.ps1` 换为 `split.sh`）：
```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# 去歌声只留口播（默认 context）
& '<SKILL_DIR>\split.ps1' '<输入音视频绝对路径>' --mode speech

# 口播尾字/轻声有损时，另跑一份 protect 复听对照
& '<SKILL_DIR>\split.ps1' '<输入音视频绝对路径>' --mode speech --profile protect

# 歌曲拆 2 轨 / 4 轨 / 6 轨
& '<SKILL_DIR>\split.ps1' '<输入音视频绝对路径>' --mode stems-2
& '<SKILL_DIR>\split.ps1' '<输入音视频绝对路径>' --mode stems-4
& '<SKILL_DIR>\split.ps1' '<输入音视频绝对路径>' --mode stems-6

# 仅解码检查（不推理）
& '<SKILL_DIR>\split.ps1' '<输入音视频绝对路径>' --mode speech --decode-only
```

- 兼容输入：本地磁盘上的 `.wav`、`.mp3`、`.m4a`、`.flac`、`.mp4`、`.mov`、`.mkv`，支持中文名、超长路径、单声道与多声道（音乐模式保单/双声道，多声道由 FFmpeg 折双；口播统一单声道）。
- 一次只跑一个任务（多请求逐个串行执行）；不要传入网络路径或 UNC 共享路径。

### 第 3 步：严格解析 JSON 结果（禁止猜“最新目录”）

完整分离请严格解析 stdout 返回的纯 UTF-8 JSON（诊断信息在 stderr）：
- **验收前置条件**：必须同时满足 `退出码 == 0`、`ok == true`、存在 `summary` 文件路径、且 `tracks` 轨数与模式一致（`speech`=2、`stems-2`=2、`stems-4`=4、`stems-6`=6）。
- **严禁**按“最新修改目录”猜测输出文件，必须严格读取本次 JSON 返回的 `tracks.<name>.path`、`sha256`、`frames`、`flags` 与 `summary`。
- 若退出码非 0 或 `ok == false`，原样汇报 JSON 里的 `error`、`detail` 与 stderr，忽略没有 `summary.json` 的残缺目录。

### 第 4 步：按需交付与诚实汇报

- 产物默认安全落盘于技能目录下的 `runs/<mode>-<16位随机ID>/`，绝不覆盖用户原文件。若用户指定了目标输出目录，可按 `tracks.<name>.path` 将校验通过的 WAV 复制过去（不得覆盖原输入，不得逐轨单独归一化破坏轨间相对电平）。
- 向用户回报时必须包含：
  1. 使用的模式、模型、设备、耗时（`total_s`）与统一防削峰增益（`common_gain`）；
  2. 每条输出轨的**绝对路径**、`frames`、声道、`rms_dbfs`、`relative_db`、`peak4_dbtp`、`sha256`；
  3. 全部 `warnings` 与逐轨 `flags` 的中文解释：
     - `possible_empty`：绝对 RMS ≤ −60 dBFS 或相对混音 ≤ −35 dB，疑似空轨；
     - `weak_check_other`：相对混音 ≤ −20 dB，弱轨，建议对照其他轨复听；
     - `check_shared_signal:<轨名>`：两轨零延迟余弦绝对值 ≥ 0.25，提示可能存在共享能量或同相成分，需人耳复听（不可直接自动判为串轨）；
     - `compare_other_bass_by_ear` 提醒四轨对听其他与贝斯，`compare_piano_other_guitar_bass_by_ear` 提醒六轨连听钢琴、其他、吉他与贝斯，`listen_for_lost_speech_and_breaths` 提醒核听移除轨里的口播和换气。

## 三、能力边界与不可违背的红线

1. **禁止过度承诺**：不得声称“100% 去净歌词”“口播绝对无损”“自然换气完全保留”或“六轨每轨都一定拆干净”。所有结论均需经人耳复听确认。
2. **禁止篡改真实性**：本技能不做手工静音门控、不切短原片长度、不逐轨单独抬升归一化、不自动删除弱轨或空轨。
3. **长文件与硬件边界**：整段音频解码进内存，当前验证以短视频/音频片段为主，超长素材请先评估内存与显存；本机默认走 GPU（CUDA），无 GPU 时可显式传 `--device cpu`（速度较慢）。
4. **离线与安全约束**：`isolate.py` 在运行时屏蔽 Python 网络连接与域名解析，媒体解码仅放行 `file,pipe`，且仅允许写入技能自身目录，保证不污染工作区。
