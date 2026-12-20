# XChips (`xchips.org`) 社区分发与真实 Star 破冰文案包

> **数据口径声明**：本文所有数字、价格、量化格式、运行时、来源层级（`verification_tier`）与 `Pure AR` vs `MTP / Speculative` 标记，均于 **2026-12-20** 直接审计自本仓 [`db/arena_submissions.json`](../db/arena_submissions.json)、[`db/chips.json`](../db/chips.json)、[`db/models.json`](../db/models.json)、[`db/calibration.json`](../db/calibration.json) 及 `python3 sim.py --calibrate` 输出。
>
> **合规红线（对齐 [`GROWTH_SOP.md`](GROWTH_SOP.md)）**：全部文案**透明披露维护者身份**、无虚假紧迫感、无马甲互推、无买号刷量、严禁将 MTP / 投机解码成绩与 Pure AR 混排不标。
>
> **发布前顺手检查（已同步）**：本仓根目录 [`LICENSE`](../LICENSE) 与 [`README.md`](../README.md) 底部许可说明均已统一为 **MIT License**。

---

## 0. 全局核验数据快照（100% 源自仓库文件）

| 指标 | 实测值 | 来源 |
| :--- | :--- | :--- |
| 覆盖规模 | **82 款芯片 × 15 个模型**（1,230 单元格），**163 条实测/收录提交**（覆盖 **39 款**独立芯片），**470 个**静态 SEO 页面 | `db/chips.json`、`db/models.json`、`db/arena_submissions.json`、`docs/sitemap.xml` |
| 来源层级分布（163 条） | `vendor_reported`: **124** · `vendor_repo`: **22** · `lab_verified`: **11** · `community_verified`: **4** · `community_repo`: **2** · `community_pr`: **0**（虚位以待） | `db/arena_submissions.json` |
| 解码口径分布（`bench_protocol.speculative`） | Pure AR（`false`）: **142** · MTP / Spec（`true`）: **8** · 未声明（`None`）: **13** | `db/arena_submissions.json` |
| Roofline 物理校准误差 | **MAPE = 2.00%**（基于 RK3562 `4×Cortex-A53 @ 2.016 GHz`、`5.147 GB/s` 实测 DDR4 带宽，4 个实机锚点） | `python3 sim.py --calibrate` |
| Roofline 自动越界审计阈值 | 非投机解码宣称速度若超过单 token Roofline 上限 **`2.5×`**，提交校验器自动标警要求复现 | `arena.py` (`L1070-1071`) |
| `Qwen3.5 GatedDeltaNet` NPU 状态（82 芯） | `verified_native`: **35**（42.7%） · `cpu_gpu_only`: **18**（22.0%） · `unsupported`: **12**（14.6%） · `partial_constrained`: **8**（9.8%） · `nda_unverified`: **9**（11.0%） | `db/chips.json` (`usage.qwen35_npu_status`) |

---

## 1. Discord Short Invites（3–5 行英文，直接复制粘贴）

> 发送前确认所在频道允许 `Share / Showcase / Benchmarks`；每人只发一次，不刷屏。

### 1.1 `LocalLLaMA` Discord

```text
Disclosure: I maintain XChips, an open-source (MIT) edge AI chip benchmark (82 SoCs × 15 small LLMs, 163 runs across 39 chips).
We just shipped a **Pure AR Only (No MTP/Spec)** toggle + inline quantization badges because mixing `GGUF+MTP` peaks with plain AR decode makes comparisons useless.
A few eye-openers from the DB: RK1828 (`W4A16_G32`) hits 109.53 tok/s Pure AR on Qwen3.5-2B; Hailo-10H (40 TOPS INT4) hits 5.47 tok/s on Gemma 4 E2B (`A16W4`); and 30/82 chips are `cpu_gpu_only` (18) or `unsupported` (12) for Qwen3.5 GatedDeltaNet on NPU.
Live leaderboard: https://xchips.org/ — Repo & PRs (missing your board?): https://github.com/Shiyao-Huang/hardware-arena
```

### 1.2 `llama.cpp` Discord（突出 `llama-bench` PR 与 Vulkan / CPU / CUDA 口径）

```text
Disclosure: I maintain XChips (MIT) — an open leaderboard tracking 82 edge chips × 15 LLMs with strict `quant`, runtime commit, and Pure AR vs MTP/Spec separation (142 Pure AR / 8 MTP-Spec / 13 unspecified).
We already log `llama.cpp` runs across Vulkan, CPU, and CUDA — e.g. Orange Pi 6 Plus (CIX P1 `Q4_0` Gemma 4 E2B): 12.55 tok/s Mali-G720 Vulkan vs 3.0 tok/s 12T CPU; Jetson Orin Nano 8GB (`Q4_K_M`): 21.3 tok/s; AGX Thor (`Q4_K_M`): 59.3 tok/s; AX8860 (`ggml-axera` Qwen3.5-2B): 76.2 Pure AR (vs 128.5 Adaptive MTP, flagged separately).
We currently have 0 `community_pr` entries and would genuinely love `llama-bench` submissions with full repro commands & commit hashes. Every non-spec claim >2.5× Roofline ceiling gets flagged for audit.
https://xchips.org/ · https://github.com/Shiyao-Huang/hardware-arena/blob/main/CONTRIBUTING.md
```

### 1.3 `MLX` / Apple Silicon Discord（突出 M6 Pure AR `63.89` vs MTP-3 `85.59` bit-exact）

```text
Disclosure: I maintain XChips (MIT, https://xchips.org/) and wanted to share our lab-verified Apple M6 (`$899`, 22W TDP, `mlx-lm 0.32.2`) Qwen3.5-2B ladder — Pure AR and speculative kept strictly separate:
- Baseline `INT8_g64 + 24/24 LoRA`: 57.64 tok/s Pure AR (38.34 ms TTFT, 3287 MB RSS)
- Fused LoRA `INT8_g64`: **63.89 tok/s Pure AR** (6-prompt OOD zh/en mean, range 63.77–63.96, 2252.8 MB RSS)
- Zero-Replay DeltaNet Tap + MTP-3 (`K=2`, `mtp4_v2`): **85.59 tok/s** (1.34×, range 80.95–98.68, `replay_ms=0.0`, **18/18 100% bit-exact** vs L=1 greedy AR; MTP-4 `K=3` averages 84.55 tok/s, peak 100.55)
Full entry & repro scripts: https://xchips.org/ · https://github.com/Shiyao-Huang/hardware-arena — happy to take M-series `mlx-lm` PRs with exact quant + parity logs!
```

---

## 2. 微信群 / 嵌入式 & 端侧 AI 开发者群短转发（2 个版本）

### 版本 A：技术挑刺版（适合编译器 / 算子 / NPU 工具链群）

```text
我是 XChips 的作者，最近把开源端侧芯片基准站 https://xchips.org/zh/ 补了一轮硬约束：加了「仅看 Pure AR（排除 MTP/投机解码）」开关和量化格式内联标签，省得各家拿投机峰值和纯自回归混着比。

当前收录 82 款芯片 × 15 个模型（163 条带溯源链接的数据，39 款有实测/官方值），几个方便大家挑刺的点：
1. Qwen3.5（GatedDeltaNet）NPU 真实支持率没宣传那么高：82 芯里 35 款 verified_native，18 款只能 CPU/GPU（比如 CIX P1 30T NPU），12 款明确不支持（比如 Hailo-10H、RDK S100），8 款部分受限（高通 X2 Elite 跑 Qwen3.5-2B 66.2 tok/s 实为 GENIEX_LLAMACPP，不是 Hexagon HTP）。
2. 我们用 RK3562 实机 4 个锚点把 Roofline 校准到了 MAPE = 2.00%，非投机数据超物理上限 2.5× 自动标警。
3. 苹果 M6 实机跑 Qwen3.5-2B（INT8_g64）：Pure AR 63.89 tok/s，Zero-Replay DeltaNet Tap + MTP-3 均速 85.59 tok/s（18/18 bit-exact）。

目前 163 条里 community_pr 还是 0——如果你手头有板子发现哪行口径不对、或者想用 llama-bench / RKLLM 提实测 PR，欢迎直接来怼：
GitHub（求顺手点个 Star 帮仓库破冰）：https://github.com/Shiyao-Huang/hardware-arena
```

### 版本 B：选型避坑版（适合硬件方案 / 机器人 / 嵌入式产品群）

```text
做端侧大模型选型经常被“40T / 45T / 80T”误导，我自己维护了个免费的开源对比站 XChips（MIT，零广告）：https://xchips.org/zh/ ，拉了 82 款常见端侧芯片 × 15 个小模型的真实解码 tok/s，并把「Pure AR 纯自回归」和「MTP 投机加速」、量化精度（W4A16 / W8A8 / Q4_K_M / A16W4）全拆开了。

直接抄几个查库里的典型对照（都是 Pure AR 口径）：
• RK3588（$50，RKNN-LLM v1.3.1，W8A8）：Qwen3.5-2B 13.59 tok/s，Gemma 4 E2B 11.12 tok/s
• CIX P1 / 香橙派 6 Plus（$148，Q4_0）：Gemma 4 E2B 走 Vulkan 12.55 tok/s，纯 CPU 只有 3.0 tok/s（NPU 暂不支持 LLM）
• Hailo-10H AI HAT+ 2（$130，40 TOPS INT4，A16W4 HEF）：Gemma 4 E2B 5.47 tok/s，Qwen3-4B 2.07 tok/s
• RK1828（$160，3D 堆叠 5GB DRAM，W4A16_G32）：Qwen3.5-2B 109.53 tok/s，Gemma 4 E2B 75.12 tok/s
• Apple M6（$899，mlx-lm 0.32.2，INT8_g64）：Qwen3.5-2B Pure AR 63.89 tok/s（MTP-3 85.59，bit-exact）

如果觉得有用，麻烦去 GitHub 点个 Star，或者把你手头板子的实测命令提个 PR 补进库里（社区提交目前刚起步）：https://github.com/Shiyao-Huang/hardware-arena
```

---

## 3. V2EX「分享创造」直接粘贴版

> 过完 Cloudflare 验证后，直接复制下面**标题**与**正文**即可 1 秒发布。节点选择：`分享创造`（`create`）。

**标题：**

```text
做了个开源端侧 AI 芯片 LLM 真实速度榜单 XChips（82 芯 × 15 模型，严格拆分 Pure AR / MTP 与量化格式）
```

**正文：**

```markdown
我是 XChips 的作者，最近一直在折腾端侧小模型部署，选型时最大的痛点是：**纸面 TOPS 和实际解码 tok/s 完全对不上，且各家基准经常把投机解码（MTP/Spec）、不同量化位宽、甚至预填充速度混在一起比。**

于是自己写了个零依赖（纯 Python 3.9+ 标准库）的开源基准站 + 物理 Roofline 校准器，MIT 协议开源，现已上线：

- 在线榜单（中文）：https://xchips.org/zh/
- 英文 / 日文 / 韩文：https://xchips.org/ · /ja/ · /ko/
- GitHub 源码与数据：https://github.com/Shiyao-Huang/hardware-arena

### 这次刚上线的新东西：Pure AR Only 开关 + 量化格式内联标签

目前库里收录了 **82 款芯片 × 15 个模型**（1,230 格），其中 **163 条**有可追溯外链的数据（覆盖 39 款芯片，含 142 条 Pure AR、8 条 MTP/Spec、13 条未声明投机状态），来源分成 `lab_verified`（11）/ `vendor_repo`（22）/ `vendor_reported`（124）/ `community_verified`（4）/ `community_repo`（2）。

点进任意榜单行都会直接标出量化格式和运行时，并支持一键勾选 **Pure AR Only (No MTP/Spec)**，避免拿 `GGUF + MTP` 的峰值去踩别人纯自回归。

### 几组容易反直觉的实测 / 官方公开数字

（下表严格区分 Pure AR 与 MTP/Spec，标注来源层级）

| 芯片（参考价 / TDP） | 模型与量化 | 运行时 / 硬件路径 | Pure AR (tok/s) | MTP / Spec (tok/s) | 来源层级 |
| :--- | :--- | :--- | ---: | ---: | :--- |
| Axera AX8860（售价未公开 / ~40W） | Qwen3.5-2B (`GGUF`) | `llama.cpp + ggml-axera` (NPU) | 76.2 | 128.5 (Adaptive MTP) | `vendor_reported` |
| Axera AX8860（售价未公开 / ~40W） | Qwen3.5-35B-A3B (`NVFP4`) | `llama.cpp + ggml-axera` (NPU) | 78.1 | 86.53 (4类均值, MTP) | `vendor_reported` |
| Rockchip RK1828（$160 / 11W, 5GB 3D-DRAM） | Qwen3.5-2B (`W4A16_G32`) | RKNN3 SDK v1.2.0 (NPU) | 109.53 | — | `vendor_reported` |
| Apple M6（$899 / 22W） | Qwen3.5-2B (`INT8_g64`) | `mlx-lm 0.32.2` Fused / MTP-3 | 63.89 | 85.59 (18/18 bit-exact) | `lab_verified` |
| Snapdragon X2 Elite（$999 / 35W） | Qwen3.5-2B (`Q4_0 GGUF`) | `GENIEX_LLAMACPP`（非 HTP） | 66.2 | — | `vendor_reported` |
| Snapdragon X2 Elite（$999 / 35W） | Qwen3-4B (`W4A16`) | GENIE QAIRT 2.51 (Hexagon HTP) | 30.27 | — | `vendor_reported` |
| Jetson AGX Thor（$3,499 / 130W） | Qwen3.5-35B-A3B (`NVFP4`) | vLLM (Blackwell) | 53.1 | 81.7 (vLLM+MTP) | `vendor_reported` |
| CIX P1 / 香橙派 6 Plus（$148 / 20W） | Gemma 4 E2B (`Q4_0`) | `llama.cpp 5788b51` (Vulkan / CPU) | 12.55 / 3.0 | — | `lab_verified` |
| Rockchip RK3588（$50 / 12W） | Qwen3.5-2B (`W8A8`) | RKNN-LLM v1.3.1 (NPU) | 13.59 | — | `vendor_reported` |
| Hailo-10H AI HAT+ 2（$130 / 8W） | Gemma 4 E2B (`A16W4` HEF) | `hailo-ollama` v5.5.0 (NPU) | 5.47 | — | `vendor_reported` |

另外统计了下 **Qwen3.5（GatedDeltaNet）** 的 NPU 真实支持度：82 款芯片里真正 `verified_native` 的只有 **35 款**，其余 **18 款 `cpu_gpu_only`**、**12 款 `unsupported`**、**8 款 `partial_constrained`**、**9 款 `nda_unverified`**。

### 本地跑起来很简单（零依赖）

```bash
git clone https://github.com/Shiyao-Huang/hardware-arena.git
cd hardware-arena
python3 sim.py --calibrate   # 校验 4 个 RK3562 实机锚点（MAPE = 2.00%）
python3 server.py --host 127.0.0.1 --port 18765
```

目前 163 条数据里 `community_pr` 还是 **0**，非常欢迎大家拍砖口径、补测手头开发板（RK / 树莓派 / Jetson / 核显 / M 系列 / NPU 都行）。觉得有帮助的话顺手给仓库点个 Star，谢谢！
```

---

## 4. 知乎 / 掘金 / 少数派 长文成稿（完整 Markdown）

> 可直接发布到知乎专栏、掘金、少数派。发布前可根据平台习惯微调首图（推荐直接使用仓库内 `docs/og-card.png`）。

# 别再被 45 TOPS 骗了：拆解 82 款端侧芯片跑 Qwen3.5 / Gemma 4 的真实 tok/s（附 Pure AR + 量化口径与开源榜单）

> 声明：本文作者是开源端侧 AI 芯片基准项目 **XChips**（`https://xchips.org/zh/`，GitHub: `Shiyao-Huang/hardware-arena`）的维护者。文中所有速度、量化、价格、来源层级与误差数据均提取自仓库公开 JSON 数据库与校准脚本（截至 **2026-12-20**），不掺杂任何厂商赞助。

在端侧部署小语言模型（`0.3B–35B MoE`）时，大家最容易掉进三个坑：

1. **拿纸面 TOPS 猜解码速度**：写着 `40 TOPS INT4` 或 `30T NPU（总算力 45T）` 的芯片，跑 `Gemma 4 E2B` 可能只有 **3.0–5.47 tok/s**。
2. **把投机解码 / MTP 峰值和纯自回归（Pure AR）混排**：同样是 `AX8860` 跑 `Qwen3.5-2B`，Pure AR 是 **76.2 tok/s**，开 Adaptive MTP 后最高可达 **128.5 tok/s**（`1.69×`）；不标清楚口径，横评表就失去了参考价值。
3. **默认“支持 Qwen2.5/Qwen3 的 NPU 就一定支持 Qwen3.5”**：`Qwen3.5` 把 75% 的注意力层换成了循环态的 `GatedDeltaNet`（混合线性注意力），大批老 NPU 工具链根本编不进去，只能回退 CPU/GPU 或直接不支持。

为了把这笔账算清楚，我整理并开源了 **XChips**（零依赖 Python 3.9+ + 静态站点）：覆盖 **82 款端侧/桌面芯片 × 15 个小模型（1,230 格）**，已沉淀 **163 条**带外链溯源的实测/官方记录（涉及 **39 款**芯片），并上线了 **Pure AR Only（排除 MTP/投机解码）** 筛选与量化位宽内联标签。

---

## 一、为什么单 token 解码不看 TOPS，而看有效带宽？

对 `batch_size = 1` 的自回归解码（Decode），每吐出一个 token，芯片都得把几乎全部激活权重从内存搬进计算单元一次。算术强度极低，瓶颈绝大多数时候是**有效内存带宽（Memory Bandwidth）**和**算子回退 / Launch 开销**，而不是峰值 INT8/INT4 TOPS。

用 **XChips** 库里三组实测与官方公开对照就能看得很直观：

| 芯片 | 标称 NPU 算力 | 峰值带宽 | 模型 / 量化 | 实测 Pure AR (tok/s) | 关键真相 |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **Hailo-10H (Pi AI HAT+ 2, $130)** | 40 TOPS INT4 / 20 TOPS INT8 | 17.1 GB/s（宿主机 PCIe 建模口径） | Gemma 4 E2B (`A16W4` HEF) | **5.47** | `vendor_reported` (`hailo-ollama` v5.5.0)，`Qwen3-4B` (`A16W4`) 仅 **2.07 tok/s**；且不支持 Qwen3.5 |
| **CIX P1 / 香橙派 6 Plus ($148)** | 30T NPU（45T 总算力） | 88.0 GB/s | Gemma 4 E2B (`Q4_0` QAT) | **3.0** (CPU) / **12.55** (Vulkan) | `lab_verified` (`llama.cpp 5788b51`)，**NPU 当前不支持 LLM**，切到 Mali-G720 Vulkan 快 **4.2×** |
| **Rockchip RK1828 ($160, 11W)** | 20 TOPS INT8 / 40 TOPS INT4 | **>1000 GB/s**（5GB 3D 堆叠 DRAM） | Gemma 4 E2B (`W4A16_G32`) | **75.12** | `vendor_reported` (RKNN3 v1.2.0)，同样是 40 TOPS INT4 级别，靠 3D 堆叠高带宽实现 **13.7×** 差距 |

> 注：表中 `Hailo-10H` 与 `RK1828` 使用的量化方案与运行时不同（`A16W4 HEF` vs `W4A16_G32 RKNN3`），仅用来说明“同样 40 TOPS INT4 营销数字下，真实部署体验可以差一个数量级”，并非同量化内核微基准。

---

## 二、核心实测与官方公开对比表（严格拆分 Pure AR vs MTP）

当前库内 **163 条**数据的解码口径分布为：Pure AR（`speculative: false`）**142 条**、MTP/Spec（`speculative: true`）**8 条**、原报告未明示投机状态（`None`）**13 条**。来源层级分布为：`vendor_reported` **124**、`vendor_repo` **22**、`lab_verified` **11**、`community_verified` **4**、`community_repo` **2**。

下面精选最具代表性的芯片（所有 `MTP/Spec` 均单独分列）：

| 芯片（参考价 / TDP） | 模型 | 量化格式 | 运行时 / 执行单元 | Pure AR (tok/s) | MTP / Spec (tok/s) | 来源层级 |
| :--- | :--- | :--- | :--- | ---: | ---: | :--- |
| **Axera AX8860**（未公开 / ~40W） | Qwen3.5-0.8B | `Q8_0` (GGUF) | `llama.cpp + ggml-axera` (NPU) | **144.6** | — | `vendor_reported` |
| **Axera AX8860**（未公开 / ~40W） | Qwen3.5-2B | `GGUF` | `llama.cpp + ggml-axera` (NPU) | **76.2** | **128.5**（Adaptive MTP 峰值） | `vendor_reported` |
| **Axera AX8860**（未公开 / ~40W） | Qwen3.5-4B | `MXFP4` | `llama.cpp + ggml-axera` (NPU) | **62.3** | **128.0**（MTP） | `vendor_reported` |
| **Axera AX8860**（未公开 / ~40W） | Qwen3.5-35B-A3B | `NVFP4` | `llama.cpp + ggml-axera` (NPU) | **78.1** | **86.53**（4 类均值，范围 `77.9–97.4`） | `vendor_reported` |
| **Rockchip RK1828**（$160 / 11W） | Qwen3.5-2B | `W4A16_G32` | RKNN3 SDK v1.2.0 (3D-DRAM NPU) | **109.53** | — | `vendor_reported` |
| **Rockchip RK1828 ×5 级联**（$800 / 55W） | Qwen3.5-35B-A3B | `W4A16_KV4` | RKNN3 SDK v1.2.0（5 卡 25GB） | **28.86** | — | `vendor_reported` |
| **Apple M6**（$899 / 22W） | Qwen3.5-2B | `INT8_g64` | `mlx-lm 0.32.2`（Fused LoRA / MTP-3） | **63.89** | **85.59**（`18/18` bit-exact） | `lab_verified` |
| **Snapdragon X2 Elite**（$999 / 35W） | Qwen3.5-2B | `Q4_0` (GGUF) | `GENIEX_LLAMACPP`（**非 HTP**） | **66.2** | — | `vendor_reported` |
| **Snapdragon X2 Elite**（$999 / 35W） | Qwen3-4B | `W4A16` | GENIE QAIRT 2.51（Hexagon HTP） | **30.27** | — | `vendor_reported` |
| **Jetson AGX Thor**（$3,499 / 130W） | Qwen3.5-35B-A3B | `NVFP4` | vLLM (Blackwell) | **53.1** | **81.7**（vLLM+MTP） | `vendor_reported` |
| **Jetson AGX Thor**（$3,499 / 130W） | Gemma 4 E2B | `Q4_K_M` | `llama.cpp` (CUDA Blackwell) | **59.3** | — | `vendor_reported` |
| **Jetson Orin Nano 8GB**（未填 / 15W） | Gemma 4 E2B | `Q4_K_M` | `llama.cpp` (CUDA Ampere) | **21.3** | — | `vendor_reported` |
| **Jetson Orin Nano Super**（$249 / 25W） | Qwen2.5-3B | `INT4 (q4f16_ft)` | MLC-LLM (CUDA / TVM) | **43.07** | — | `vendor_repo` |
| **AMD Ryzen AI Max+ 395**（$1,499 / 120W） | Qwen3.5-4B | `Q4NX` | ROCm/FastFlowLM v1.0.15（XDNA2 NPU） | **18.81** | — | `vendor_reported` |
| **CIX P1 / 香橙派 6 Plus**（$148 / 20W） | Qwen3.5-2B | `Q4_K_M` | `llama.cpp`（Mali-G720 Vulkan） | **22.52** | — | `lab_verified` |
| **Rockchip RK3588**（$50 / 12W） | Qwen3.5-2B | `W8A8` | RKNN-LLM v1.3.1 (NPU) | **13.59** | — | `vendor_reported` |
| **Rockchip RK3576**（$17 / 7W） | Qwen3.5-2B | `W4A16` | RKNN-LLM v1.3.1 (NPU) | **11.03** | — | `vendor_reported` |
| **Hailo-10H AI HAT+ 2**（$130 / 8W） | Gemma 4 E2B | `A16W4` (HEF) | `hailo-ollama` v5.5.0 (NPU) | **5.47** | — | `vendor_reported` |

> **Apple M6 实机加速阶梯（`lab_verified`，6 条 OOD 中英文本均值，`max_new=80`）**：
> - `INT8_g64 + 24/24 LoRA` 未融合：**57.64 tok/s** Pure AR（语音探针 `TTFT 38.34 ms`，RSS `3287.0 MB`）
> - `INT8_g64` 融合 LoRA（消除每 token 100+ 次 kernel launch）：**63.89 tok/s** Pure AR（区间 `63.77–63.96`，RSS `2252.8 MB`）
> - `Zero-Replay DeltaNet Tap + MTP-4 (K=3)`：**84.55 tok/s**（`1.32×`，`1.50 tok/step`，单 prompt 峰值 `100.55 tok/s`，`replay_ms=0.0`，`18/18` bit-exact）
> - `Zero-Replay DeltaNet Tap + MTP-3 (K=2)`：**85.59 tok/s**（`1.34×`，`1.47 tok/step`，区间 `80.95–98.68`，`replay_ms=0.0`，**`18/18` 100% bit-exact** vs L=1 贪心 AR）

---

## 三、Qwen3.5（GatedDeltaNet）NPU 回退统计：别默认“能跑 Qwen3 就能跑 Qwen3.5”

`Qwen3.5` 用循环态 `GatedDeltaNet` 线性注意力替换了 75% 的注意力层（`full_attention_interval=4`，含 `CausalConv1d`）。我们在 `db/chips.json` 中逐一核查了全部 **82 款芯片**的公开工具链与实测证据，结果如下：

| `qwen35_npu_status` | 芯片数 | 占比 | 典型代表 |
| :--- | ---: | ---: | :--- |
| `verified_native`（原生 NPU/GPU 已验证） | **35** | **42.7%** | RK3588 / RK3576 / RK3562 / RK1828、AX8860、Apple M1–M6、Jetson Orin/Thor、Strix Halo、BM1684X |
| `cpu_gpu_only`（NPU 不跑 LLM，只能退回 CPU/GPU） | **18** | **22.0%** | CIX P1（Sky1）、树莓派 4/5、RDK X5、RK3566/RK3568、MediaTek Genio 700/1200、Intel N100 |
| `unsupported`（明确不支持 Qwen3.5 或受限算力） | **12** | **14.6%** | Hailo-10H、RDK S100/S100P、AX630C、Ascend 310B、Amlogic A311Y3、MT8875/8883/8893 |
| `nda_unverified`（闭源 NDA / 流片前未验证） | **9** | **11.0%** | RK3668 / RK3688 / RK1860、CIX P2、AM810X 等 |
| `partial_constrained`（部分受限 / 混跑回退） | **8** | **9.8%** | 高通 Snapdragon X2 Elite / 8 Elite Gen 5 / QCS8550 / QCS6490、Intel Lunar Lake / Panther Lake |

换句话说：**82 款芯片中，只有 35 款（42.7%）有已验证的原生 Qwen3.5 加速路径；有 30 款（36.6%）直接落在 `cpu_gpu_only` 或 `unsupported`，另有 8 款（9.8%）处于部分受限状态**——比如高通 `Snapdragon X2 Elite` 官方卡片标注的 `Qwen3.5-2B` **66.2 tok/s**，审计其发布资产后确认实际走的是 `RUNTIME_GENIEX_LLAMACPP`（`Q4_0 GGUF`），而非静态 `Hexagon HTP` NPU 二进制（同平台的 `Qwen3-4B` `W4A16` 才走 `QAIRT 2.51` Hexagon HTP，实测 **30.27 tok/s**）。

> **选型避坑建议**：买板子前，先看该芯片的 `qwen35_npu_status`，再看提交记录里的 `engine` 字段，确认跑在 NPU、Vulkan/CUDA/Metal 还是纯 CPU 上——哪怕是同一块 `CIX P1`，`Q4_0`（官方 `21.78 CPU / 19.89 Vulkan`）和 `Q4_K_M`（实测 `16.47 CPU / 22.52 Vulkan`）也不能混为一谈。

---

## 四、Roofline `2.00% MAPE` 物理校准与纠偏防线

面对满天飞的“跑分截图”，我们没做拍脑袋榜单，而是用一块极便宜的 **RK3562**（`$5`、`3W`、`4×Cortex-A53 @ 2.016 GHz`、实测 DDR4 带宽 **`5.147 GB/s`**）跑 `edge_v23_03b_dualffn`（0.3B）作为物理校准锚点，把 `sim.py` 的 Roofline 模型压到了 **`MAPE = 2.00%`**：

| RK3562 优化阶梯锚点 | 实测 (tok/s) | Roofline 预测 (tok/s) | 误差 |
| :--- | ---: | ---: | ---: |
| Naive `Q4→FP32` 反量化基线 | **6.0** | **6.0** | `+0.0%` |
| `W4xA8 + FastBitHead`（pre-RoPE LUT） | **24.2** | **23.2** | `-4.1%` |
| Full Opt Pure AR（1-row SMLAL + RoPE LUT + Parallel SwiGLU + NEON FastBitHead） | **26.2** | **25.8** | `-1.5%` |
| Full Opt + Lossless `Spec3 (M=4 high hit)`（`en_ocean 43.4` / `zh_movie 42.0`） | **42.7** | **43.7** | `+2.3%` |

从这个校准案例里能看到两个反常识的工程结论：

- **优化前后的 4.37× 飞跃（`6.0 → 26.2 tok/s`）**：Pure AR 阶段已经吃到 `32.7 tok/s` DDR4 物理带宽天花板的 **~80%**；
- **再往上突破天花板靠无损投机（`26.2 → 43.4 tok/s`，`7.23×` 总加速）**：这正是为什么榜单必须把 `Speculative / MTP` 拆出来——**如果一条非投机解码记录宣称超过了单 token Roofline 上限的 `2.5×`，`arena.py` 的校验器会自动打出 `sanity_warning`，强制进入复现审计**，从根源上过滤掉“把 prefill 吞吐误写成 decode”或漏标投机解码的失真数据。

---

## 五、本地复现与参与共建（MIT 开源，零依赖）

整个仓库只依赖 **Python 3.9+** 标准库（无需 `pip install`，无需 Node 构建）：

```bash
# 1. 克隆仓库
git clone https://github.com/Shiyao-Huang/hardware-arena.git
cd hardware-arena

# 2. 验证 Roofline 物理校准误差（输出 MAPE: 2.00%）
python3 sim.py --calibrate

# 3. 跑全量 Schema v2.0 / 物理边界 / 外链完整性单测
python3 -m unittest discover -s tests -v

# 4. 本地启动交互式榜单与盲测站（打开 http://127.0.0.1:18765/）
python3 server.py --host 127.0.0.1 --port 18765
```

- **在线中文榜单**：https://xchips.org/zh/
- **英文 / 多语言入口**：https://xchips.org/ · `/ja/` · `/ko/`
- **开源仓库（MIT）**：https://github.com/Shiyao-Huang/hardware-arena
- **数据提交规范（Schema v2.0）**：https://github.com/Shiyao-Huang/hardware-arena/blob/main/CONTRIBUTING.md

目前库里 163 条数据中，`community_pr` 还是 **0**。如果你手头有 RK3588 / RK3576 / 树莓派 / Jetson / 核显 / M 系列 / NPU 开发板，欢迎按 `CONTRIBUTING.md` 提一个带量化格式、`engine` 版本、完整 `repro_cmd` 和活链溯源的 PR；哪怕只是来指出某条数据的口径瑕疵，也非常欢迎。

---

## 5. 真实社区 Star 破冰清单（0 买假号，5 个高 ROI 行动）

> 目标：在**零假号、零互刷**前提下，拿到首批 **25–100 个真实开发者 Star** 与首批 `community_pr`，从而自然解锁 [`GROWTH_SOP.md`](GROWTH_SOP.md) 中的高权重门禁（`≥25★ 且库龄 ≥30 天` 的 `awesome-opensource-ai` / `OpenAlternative`，`≥100★` 的 `awesome-selfhosted-ai`）。

| 优先级 | 渠道与目标 | 具体行动（怎么做最容易拿真 Star + 真 PR） | 预期产出 | 避坑红线 |
| :---: | :--- | :--- | :--- | :--- |
| **P0** | **`llama.cpp` 生态（Discord / GitHub Discussions）** | 挑 3 条最贴近社区痛点的实测对比（CIX P1 Vulkan `12.55` vs CPU `3.0`、AX8860 Pure AR `76.2` vs MTP `128.5`、AGX Thor `Q4_K_M` `59.3`），发一篇求 **`llama-bench` PR** 的短帖，并附带 `CONTRIBUTING.md` 最小 JSON 示例。 | 精准带来 `community_pr` 与高粘性开发者 Star | 绝不发到无关 Issue/PR 里硬广；只发 Showcase/Discussions |
| **P1** | **中文硬件 / 嵌入式圈（V2EX「分享创造」+ 知乎/掘金长文）** | 人工过 Cloudflare 盾粘贴本包第 3 节发 V2EX，**发布后 10 分钟内补一条作者技术回复**（放 `python3 sim.py --calibrate` 实跑截图与最想补测的 3 块板子名单）；同步发掘金/知乎长文，文末引导点 Star + 留言报板子型号帮测。 | 国内 RK / 香橙派 / 树莓派 / Jetson 玩家集中流量与首个中文板子 PR | 别挂“求一键三连/加群领资料”等营销话术；诚实披露 `vendor_reported` 占比 |
| **P2** | **GitHub `awesome-*` 精选列表合规 PR（已满足门槛的）** | 按 [`GROWTH_SOP.md`](GROWTH_SOP.md) 第 3 节，优先向**不卡 25★/100★ 门槛且近 6 个月有活跃 merge 记录**的 Edge AI / LLM Benchmark / `llms.txt` 仓库提 PR（第 1 周严格控制在 ~10 个以内），用 `python3 growth/ledger.py check-prs` 追踪合并状态。 | 持续的长尾开发者 Star 与高 DR 反向链接 | 跳过设了 Star/库龄门禁的仓，别硬提被关导致账号留污点 |
| **P3** | **精准垂直 Discord / Reddit 回复（而非群发主帖）** | 在 `LocalLLaMA` / `MLX` / `r/LocalLLaMA` / `r/JetsonNano` / `r/MiniPCs` 中，**只在别人真的问“RK3588 / Hailo-10H / Jetson Orin Nano / M4 跑 Qwen3.5 多少 tok/s”的帖子下**，先直接把数字和量化口径答完，末尾一句“数据整理在开源站 xchips.org，欢迎核对/纠错”并披露作者身份。 | 极高的 Star 转化率 + 口碑积累，顺便把 Reddit 主号养到稳定信誉 | 严守 9:1 原则，不跨子版短时间连发自荐主帖 |
| **P4** | **“缺口板子征集”定向私信/Issue 互动** | 在 `xchips.org` 当前 **0 实测/缺失 `lab_verified` 的热门板子**（如树莓派 5 纯 CPU、Intel Lunar Lake / Panther Lake、高通 8 Elite、最新 `mlx-lm` M4/M5）中选 5 位刚在 GitHub/Dev.to/Zenn 发过真实 `llama-bench` 或 `mlx-lm` 基准的作者，在其文章评论区诚恳致谢并询问是否愿意把其公开数据（保留署名与原链接）收录进 XChips，或顺手帮提个 PR。 | 直接激活首批 **`community_pr`** 贡献者，天然产生真实转发与 Star | 只引用对方公开数据并标明来源，不批量模板化群发私信 |

---

## 附录：同步校验记录（供 `@verifier` 复核）

- 唯一新增文件：[`growth/COMMUNITY_OUTREACH_KIT.md`](COMMUNITY_OUTREACH_KIT.md)
- 未修改文件：`web/arena.html`、`build_pages.py`、`docs/`、`tests/`、`growth/xchips_growth.db`、`README.md`
- 核对过的原始数据源：
  - `db/chips.json`（82 chips，`usage.qwen35_npu_status` 全量计数：`35 + 18 + 12 + 9 + 8 = 82`）
  - `db/models.json`（15 models）
  - `db/arena_submissions.json`（163 submissions，39 unique `chip_id`；tiers: `124 + 22 + 11 + 4 + 2 = 163`；speculative: `142 False + 8 True + 13 None = 163`）
  - `db/calibration.json` + `python3 sim.py --calibrate`（`MAPE: 2.00%`）
  - `arena.py` `L1070-1071`（`ratio > 2.5 and not has_spec` sanity guard）
  - `docs/sitemap.xml`（470 `<loc>` URLs）
  - `LICENSE`（MIT License）与 `README.md`（已同步统一为 MIT License）
