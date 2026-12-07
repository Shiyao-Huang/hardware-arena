# Hardware Arena

**LMArena for Edge AI Silicon** — an open, zero-dependency leaderboard, blind side-by-side latency arena, and acceleration recipe registry for **Edge Chips × Small LLMs**.

端侧芯片 × 小模型推理天梯榜、盲测实感对战与开源加速方案竞技场。

🌐 **Live Web Demo (GitHub Pages)**: https://shiyao-huang.github.io/hardware-arena/

## Why Hardware Arena?

Choosing an edge SoC for small LLMs (`0.3B–7B`) is notoriously opaque: marketing TOPS numbers rarely translate to real autoregressive decode speed, and NPU toolchains frequently fall back to CPU.

**Hardware Arena** brings the **LMArena + Papers With Code** model to edge hardware:

- **Arena Leaderboard (Elo ± 95% CI)**: Rank **55 edge SoCs & desktop accelerators** across **9 small LLMs** (`0.3B → 7B`), with category tabs (`Overall`, `≤$10 Ultra-Budget`, `≤5W Low-Power`, `MP Ready`) and strict separation between **Lab-Verified / Vendor-Reported / Community-PR** runs vs. **Roofline Theoretical Baselines** (calibrated to `2.00% MAPE` on live RK3562 hardware).
- **Side-by-Side Blind Battle**: Hide chip identities and watch **Chip A vs Chip B** stream tokens live at their real physical TTFT and Decode tok/s. Vote on responsiveness to reveal hardware specs, price, SOTA recipe, and update live **Bradley-Terry Elo** ratings.
- **Per-Cell Optimization Ladder**: Click any `(Chip, Model)` cell to inspect its full acceleration progression (e.g., `RK3562 × 0.3B`: `6.0 → 24.2 → 26.2 → 43.4 tok/s`, `7.23×` speedup breaking the `32.7 tok/s` AR bandwidth Roofline via lossless Spec3) with copyable reproduction commands.
- **Visual Analytics**:
  - **Pareto Frontier Scatter Plot** (Price / TDP / Bandwidth vs. Decode tok/s / Elo / `tok/s/$` / `tok/s/W`)
  - **55 × 9 Full-Matrix Heatmap** (sticky header, OOM & verified indicators)
  - **8 × 8 Pairwise Predicted Win-Rate Matrix** & **Multi-Chip 5-Axis Radar PK**
- **Open Community Submissions**: Submit your own benchmark or acceleration kernel via the Web UI (`POST /api/arena/submit`) or PR to `db/arena_submissions.json` — automatically sanity-checked against the hardware Roofline ceiling.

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
│   ├── chips.json             # 55 chips (specs, bandwidth, TDP, price, packaging, MP status, official URLs)
│   ├── models.json            # 9 benchmark models (0.3B -> 7B)
│   ├── calibration.json       # Live hardware Roofline calibration anchors
│   ├── arena_submissions.json # Verified & community Chip x Model acceleration recipes
│   └── arena_votes.json       # Pairwise Blind Battle votes & Elo deltas
├── tests/
│   └── test_arena.py          # Automated API & physics unit tests
├── CONTRIBUTING.md            # How to submit new chips or acceleration recipes
└── docs/                      # Static GitHub Pages build (shiyao-huang.github.io/hardware-arena)
```

## Contributing a Benchmark or Acceleration Recipe

See [CONTRIBUTING.md](CONTRIBUTING.md) for the JSON schema, reproducibility requirements, and Roofline physics audit rules. PRs from silicon vendors, inference engine maintainers (`llama.cpp`, `MNN`, `RKLLM`, `ExecuTorch`, `MLC`), and independent hackers are warmly welcome!

## License

All Rights Reserved. This repository is **not** licensed under MIT. Please contact the repository maintainers for licensing and commercial usage permissions.
