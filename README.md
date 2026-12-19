# XChips (`xchips.org`)

<p align="center">
  <a href="https://xchips.org/"><img src="docs/og-card.png" alt="XChips — Edge AI Chip Speed & Score Benchmark" width="760" /></a>
</p>

<p align="center">
  <a href="https://xchips.org/"><img src="https://img.shields.io/badge/Live-xchips.org-059669?style=flat-square" alt="Live Site" /></a>
  <a href="https://xchips.org/chips/"><img src="https://img.shields.io/badge/82%20SoCs%20%C3%97%2015%20LLMs-163%20Verified%20Runs-2563eb?style=flat-square" alt="Coverage" /></a>
  <a href="https://xchips.org/models/qwen35_2b/"><img src="https://img.shields.io/badge/Roofline%20MAPE-2.00%25-111827?style=flat-square" alt="Roofline MAPE" /></a>
  <a href="https://xchips.org/llms.txt"><img src="https://img.shields.io/badge/GEO-llms.txt-7c3aed?style=flat-square" alt="llms.txt" /></a>
</p>

**Open Edge AI Chip Speed & Score Benchmark** — a zero-dependency, physics-calibrated visual leaderboard (**ChipSpeed**), pairwise blind latency test (**ChipScore**), and reproducible acceleration recipe registry for **82 Edge Chips × 15 Small LLMs**.

端侧 AI 芯片 × 小模型开源实测速度与跑分基准站（实测 Decode `tok/s` / 物理 Roofline 校准 / `Qwen3.5 GatedDeltaNet` NPU 真实支持矩阵 / 多仓库活链索引）。

🌐 **Live Site**: **[English](https://xchips.org/)** · **[简体中文](https://xchips.org/zh/)** · **[日本語](https://xchips.org/ja/)** · **[한국어](https://xchips.org/ko/)** · **[82 Chips](https://xchips.org/chips/)** · **[15 Models](https://xchips.org/models/)** · **[VS Comparisons](https://xchips.org/vs/)** · **[llms.txt](https://xchips.org/llms.txt)** · **[JSON API](https://xchips.org/data/arena_bundle.json)**

## Why XChips?

Choosing an edge SoC for small LLMs (`0.3B–35B MoE`) is notoriously opaque: marketing TOPS numbers rarely translate to real autoregressive decode speed, and NPU toolchains frequently fall back to CPU (especially on hybrid linear-attention architectures like `Qwen3.5 GatedDeltaNet`).

**XChips** combines **calibrated Roofline hardware physics + reproducible open-source benchmarks + multi-hub weight provenance** into one open standard:

- **ChipSpeed & ChipScore Leaderboard (Elo ± 95% CI)**: Rank **82 edge SoCs & desktop accelerators** across **15 benchmark models** spanning **4 model paradigms** — **Dense GQA** (`0.3B → 7B`, incl. `Qwen3-4B`), **Hybrid `GatedDeltaNet`** (`Qwen3.5-0.8B / 2B / 4B`), **Multimodal PLE** (`Gemma 4 E2B`), and **Sparse MoE + DeltaNet** (`Qwen3.5-35B-A3B`) — with category tabs (`Overall`, `≤$10 Ultra-Budget`, `≤5W Low-Power`, `MP Ready`) and strict separation across all **6 verified tiers (Lab-Verified / Vendor-Reported / Vendor-Repo / Community-Verified / Community-PR / Community-Repo)** vs. **Roofline Theoretical Baselines** (calibrated to `2.00% MAPE` on live RK3562 hardware).
- **Side-by-Side Blind Battle**: Hide chip identities and watch **Chip A vs Chip B** stream tokens live at their real physical TTFT and Decode tok/s. Vote on responsiveness to reveal hardware specs, price, SOTA recipe, and update live **Bradley-Terry Elo** ratings.
- **Per-Cell Optimization Ladder & Schema v2.0 Multi-Link Provenance**: Click any `(Chip, Model)` cell to inspect its full acceleration progression (e.g., `RK3562 × 0.3B`: `6.0 → 24.2 → 26.2 → 43.4 tok/s`, `7.23×` speedup via lossless Spec3; `Apple M6 × Qwen3.5-2B`: `57.64 → 63.89 → 84.55 → 85.59 tok/s` 6-prompt mean, single-prompt peak `100.55 tok/s` via Zero-Replay DeltaNet Tap + Bit-Exact MTP-3/4) with copyable reproduction commands, structured `bench_protocol` tags, `Qwen3.5 GatedDeltaNet` NPU readiness badges, and clickable multi-hub link pills (**ModelScope**, **HuggingFace**, **GitHub**, **Official Benchmarks**, **Modelers**, **Gitee**). See [db/SCHEMA.md](db/SCHEMA.md) for the full **Schema v2.0** provenance contract.
- **Visual Analytics**:
  - **Pareto Frontier Scatter Plot** (Price / TDP / Bandwidth vs. Decode tok/s / Elo / `tok/s/$` / `tok/s/W`)
  - **82 × 15 Full-Matrix Heatmap** (`1,230` cells; sticky header, MoE/RAM OOM & verified indicators)
  - **8 × 8 Pairwise Predicted Win-Rate Matrix** & **Multi-Chip 5-Axis Radar PK**
- **Open Community Submissions**: Submit your own benchmark or acceleration kernel via the Web UI (`POST /api/arena/submit`, with structured Code, ModelScope/Weights, and Official Benchmark URLs) or PR to `db/arena_submissions.json` — automatically sanity-checked against the hardware Roofline ceiling.

## Quickstart (Zero Dependencies)

Requires **Python 3.9+** only (no `pip install`, no Node build step):

```bash
git clone https://github.com/Shiyao-Huang/hardware-arena.git
cd hardware-arena
python3 server.py --host 127.0.0.1 --port 18765
```

Open **http://127.0.0.1:18765/** in your browser.

## Run Tests & Calibration Check

```bash
python3 -m unittest discover -s tests -v
python3 sim.py --calibrate
```

## Project Structure

```
hardware-arena/
├── server.py                  # Zero-dependency HTTP & REST API server
├── arena.py                   # Elo rating, Blind Battle matchmaker, Pareto, Win-Rate & submission validator
├── sim.py                     # Calibrated Roofline inference physics engine (MAPE = 2.00%)
├── web/
│   └── arena.html             # Self-contained interactive UI + inline SVG visualizations
├── db/
│   ├── SCHEMA.md              # Authoritative Schema v2.0 contract (LinkRef, paradigms, qwen35_npu_status)
│   ├── chips.json             # 82 chips (specs, bandwidth, TDP, price, packaging, MP/NDA status, usage.links, qwen35_npu_status)
│   ├── models.json            # 15 benchmark models across 4 paradigms (Dense GQA, Hybrid DeltaNet, Multimodal PLE, Sparse MoE)
│   ├── calibration.json       # Live hardware Roofline calibration anchors
│   ├── arena_submissions.json # Verified & community recipes (100% multi-link provenance + bench_protocol)
│   └── arena_votes.json       # Pairwise Blind Battle votes & Elo deltas
├── tests/
│   └── test_arena.py          # Automated API & physics unit tests
├── CONTRIBUTING.md            # How to submit new chips or acceleration recipes
└── docs/                      # Static site build for https://xchips.org/ (CNAME, 82 chip + 15 model + vs SEO pages, sitemap.xml, llms.txt)
```

## Contributing a Benchmark or Acceleration Recipe

See [CONTRIBUTING.md](CONTRIBUTING.md) for the JSON schema, reproducibility requirements, and Roofline physics audit rules. PRs from silicon vendors, inference engine maintainers (`llama.cpp`, `MNN`, `RKLLM`, `ExecuTorch`, `MLC`), and independent hackers are warmly welcome!

## Sibling Edge-AI Project — Rush-Omni-2B (100% Apache-2.0)

> **[Rush-Omni-2B & Rush Live](https://shiyao-huang.github.io/rush/)** ([GitHub](https://github.com/Shiyao-Huang/rush) · [Hugging Face Collection](https://huggingface.co/collections/swmt/rush-6b0ba4b69a8f4ab29e8cf9d5)): 100% **Apache-2.0** local full-duplex Audio+Vision+Text 2B model (plus 0.3B / 0.8B / 4B) engineered for the exact edge silicon benchmarked on **XChips** — **175ms TTFA** offline on Apple Silicon MLX, **66.24%** VoiceBench Core-3 Macro (+2.39pp vs EdgeIn-Omni-2B), **47.55%** VoiceAgentBench-EN-Core (n=765), zero text/vision drift (`0.0`), and **1.7–2.7ms** acoustic barge-in (`Fast-Head v10.2`).

## License

All Rights Reserved. This repository is **not** licensed under MIT. Please contact the repository maintainers for licensing and commercial usage permissions.
