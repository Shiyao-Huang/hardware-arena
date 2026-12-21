# Contributing to XChips (`xchips.org`)

We welcome benchmark submissions, faster inference kernels, new model paradigms, and new edge SoC profiles from developers, open-source engine authors, and silicon vendors!

> **Authoritative Schema Reference**: All database files (`db/chips.json`, `db/models.json`, `db/arena_submissions.json`) follow **Schema v2.0** documented in [db/SCHEMA.md](db/SCHEMA.md).

---

## 0. Quickest Way: Paste `llama-bench` / Board Output (No JSON PR Required)

Own an edge SBC, NPU card, or mini-PC (Strix Halo, T5 Max-388, Mac mini, Jetson, RK3588, CIX P1, RDK, Orange Pi, etc.) and don't want to hand-edit JSON? Just open a **[GitHub Issue](https://github.com/Shiyao-Huang/hardware-arena/issues/new?title=%5BBenchmark%5D+Chip+%C3%97+Model)** and paste:

1. **Board / Mini-PC + RAM + OS**
2. **Model + Exact Quantization** (e.g., `Q4_K_M`, `Q4_0`, `NVFP4`, `W4A16_G32`) and **Pure AR vs. MTP/Speculative**
3. **Raw `llama-bench` / NPU CLI output** (prefill + decode `tok/s`, memory if available)

We will sanity-check against the Roofline model and ingest it into `db/arena_submissions.json` with full credit!

---

## 1. Submitting a New Acceleration Recipe / Benchmark (PR Flow)

You can submit via the Web UI (`Submit Benchmark` in the sidebar or `+ Submit Recipe` inside any cell drawer, supporting structured `Code / PR URL`, `ModelScope / Weight Repo URL`, and `Official Benchmark / Docs URL` fields) or open a Pull Request editing `db/arena_submissions.json`:

```json
{
  "id": "sub_<chip_id>_<model_id>_<short_tag>",
  "chip_id": "rk3576",
  "model_id": "qwen35_2b",
  "model_reported": "Qwen3.5-2B",
  "verification_tier": "community_pr",
  "engine": "RKLLM v1.3.1 (NPU W4A16)",
  "quant": "W4A16",
  "techniques": ["Linear Attention Cache Reuse", "Fixed Freq Lock"],
  "decode_tps": 11.03,
  "ttft_ms": 1661.0,
  "rss_mb": 1236.0,
  "power_w": 7.0,
  "parity": "Vendor official benchmark.md verified",
  "author": "@your-github-handle",
  "repro_cmd": "export RKLLM_LOG_LEVEL=1 && ./llm_demo Qwen3.5-2B_w4a16_rk3576.rkllm 64 128",
  "code_url": "https://github.com/airockchip/rknn-llm/blob/main/benchmark.md",
  "links": [
    {
      "kind": "benchmark",
      "label": "RKLLM v1.3.1 Benchmark",
      "url": "https://github.com/airockchip/rknn-llm/blob/main/benchmark.md"
    },
    {
      "kind": "github",
      "label": "airockchip/rknn-llm",
      "url": "https://github.com/airockchip/rknn-llm"
    },
    {
      "kind": "modelscope",
      "label": "ModelScope t-firefly",
      "url": "https://www.modelscope.cn/models/t-firefly/qwen3.5-2b-rkllm-rk3576"
    }
  ],
  "bench_protocol": {
    "prompt_tokens": 128,
    "gen_tokens": 64,
    "batch_size": 1,
    "speculative": false
  },
  "date": "2026-12-16",
  "notes": "Board revision, OS kernel, CPU/NPU/DDR governor, ambient temp."
}
```

### Mandatory Schema v2.0 Verification Rules
1. **100% Live `https://` External Link Provenance (`code_url` + `links[]`)**:
   - `code_url` **must** be a non-empty `https://` primary reference URL with a valid hostname (empty strings, `http://`, `javascript:`, `data:`, `https://`, and `https:///etc/passwd` are rejected with HTTP `400`).
   - `links` **must** be a non-empty array of `LinkRef` objects (`{"kind", "label", "url"}`) where `kind` is one of `modelscope`, `huggingface`, `github`, `benchmark`, `docs`, `paper`, `modelers`, `gitee`. Canonicalize ModelScope URLs to `https://www.modelscope.cn/...`.
   - Include ModelScope / HuggingFace pre-converted weight links alongside GitHub / official benchmark pages whenever available. Never fabricate repos for closed-NDA SDKs (use the vendor portal with `kind: "docs"` and an explicit NDA label).
2. **Reproducibility & Strict `bench_protocol` Honesty**:
   - `parity` and `repro_cmd` are **required and non-empty** on every submission (include exact quantization format and engine commit/version).
   - **Strict `bench_protocol` rule**: *Only record measured values (`prompt_tokens`, `gen_tokens`, `ctx_len`, `batch_size`, `speculative`) explicitly stated in the primary source; omit unmeasured fields — never stamp boilerplate defaults (such as `128/128/4096`).*
   - Use honest multi-prompt means for `decode_tps` (record single-prompt peaks in `decode_tps_range` / `notes`), and never report prompt-prefill throughput in `decode_tps`.
3. **Multi-Chip Cascades (`chip_count`) & Architecture Honesty**:
   - Multi-chip runs (e.g., `5x RK1828` running `qwen35_35b_a3b`) **must** set `"chip_count": N` (positive integer `>= 1`, default `1`; `<= 0` or non-integer rejected with HTTP `400`) and aggregate system `power_w` / `rss_mb` so `tps_per_dollar` scales by `price_usd * chip_count`, RAM capacity scales to `effective_ram_gb = ram_gb_default * chip_count` (impossible OOM runs exceeding `effective_ram_gb * 1024 * 0.85` are rejected with HTTP `400`), and multi-card cascades are excluded from the single-chip Pareto frontier.
   - Choose the exact `verification_tier` from the 6 verified tiers (`lab_verified`, `vendor_reported`, `vendor_repo`, `community_verified`, `community_pr`, `community_repo`; see [db/SCHEMA.md](db/SCHEMA.md#43-verification_tier-priority-labels--elo-ci-semantics)).
   - For hybrid `GatedDeltaNet` (`qwen35_*`) and sparse MoE (`qwen35_35b_a3b`) models, explicitly state whether execution runs natively on NPU/GPU, via CPU/GPU fallback, or across multi-card cascades.
4. **Roofline Physics Sanity Check**:
   - Any single-token autoregressive claim exceeding `2.5×` the hardware memory-bandwidth ceiling (`max(sim_ar_upper_tps, sim_accel_upper_tps)`) without speculative/MTP decoding is flagged for reproduction audit.

---

## 2. Adding or Updating a Chip (`db/chips.json`)

Follow the full `Chip` & `ChipUsage` contract in [db/SCHEMA.md](db/SCHEMA.md#2-dbchipsjson-schema_version-20):
1. Include `id`, `name`, `vendor`, `category`, `process_nm`, `cpu_clusters` (every `arch` must exist in `sim.ARCH_PERF`), `isa`, memory bandwidth (`mem_bw_peak_gbs`, `mem_bw_eff_gbs`, `accel_bw_eff_gbs`), RAM options, TOPS (clearly distinguish sparse vs. dense), `tdp_w`, `official_url`, `source` (`public_vendor_spec` vs. `nda_vendor_briefing`), and `supply.status` (`MP` / `ES_Sample` / `Roadmap`).
2. Populate `usage` with `links: LinkRef[]` (live-verified SDK, ModelScope/HF org, benchmark, and docs links) and `qwen35_npu_status` (`verified_native` | `partial_constrained` | `cpu_gpu_only` | `unsupported` | `nda_unverified`).
3. Do **not** alter calibration anchor hardware parameters (`rk3562`).

---

## 3. Adding a New Model (`db/models.json`)

Follow [db/SCHEMA.md](db/SCHEMA.md#3-dbmodelsjson-schema_version-20):
- Populate `paradigm` (`dense_gqa` | `hybrid_deltanet` | `multimodal_omni` | `sparse_moe_hybrid`), `architecture`, `family`, `modalities`, `total_params_b`, `active_params_b`, exact geometry from the official `config.json`, and live-verified `links[]` (ModelScope + HuggingFace).
- If adding a new architecture paradigm, extend `model_footprint()` / `simulate_strategies()` in `sim.py` without changing dense-model calibration.

---

## 4. Required Pre-PR Checks

Run all three verification commands before opening a Pull Request:

```bash
# 1. Verify calibration invariant (must remain MAPE <= 2.00%)
python3 sim.py --calibrate

# 2. Run full Schema v2.0, physics, and URL integrity test suite
python3 -m unittest discover -s tests -v

# 3. Rebuild static GitHub Pages bundle (docs/index.html + docs/data/arena_bundle.json)
python3 build_pages.py
```

---

## 5. Hardware Arena Neutrality & Vendor Collaboration

XChips aims to serve as an open, neutral, physics-calibrated **Hardware Arena** spanning edge SoCs/NPUs, SBCs/dev kits, and unified-memory mini-PCs/workstations — accumulating transparent bandwidth-utilization, prefill/decode, operator-fallback, and Pareto efficiency data to guide both deployment and future hardware-software co-design.

- **Strict neutrality**: Pure AR and MTP/speculative decoding are always separated; every disclosed price carries an explicit `price_basis` (`SoC` / `SOM/Card` / `DevKit/SBC` / `System`) and clickable `price_source_url`; unverified NDA quotes are omitted from public pricing.
- **Active vendor outreach**: We have already reached out directly to **Rockchip (RK)**, **CIX (此芯)**, **Orange Pi**, and **D-Robotics (地瓜)** to co-verify official NPU/SDK runs and quantization coverage, and we warmly welcome any silicon vendor, OEM, or community board owner to participate.
