# XChips (`xchips.org`) Database Schema v2.0

> **Schema Version**: `2.0`  
> **Canonical Matrix**: `83` Chips × `18` Models (`1,494` cells)  
> **Last Updated**: `2026-12-21`  
> **Files Covered**: `db/chips.json`, `db/models.json`, `db/arena_submissions.json`, and compiled static bundle `docs/data/arena_bundle.json`.

Schema v2.0 standardizes **100% verifiable external link provenance (`LinkRef`)**, **four model-architecture paradigms** (Dense GQA, Hybrid `GatedDeltaNet`, Multimodal PLE, and Sparse MoE Hybrid), and **explicit `Qwen3.5` (`GatedDeltaNet`) NPU readiness** across all chips, models, and benchmark submissions while keeping `sim.py` dense-model calibration **bit-identical (`MAPE = 2.00%`)**.

---

## 1. Shared Primitives

### 1.1 Unified `LinkRef` Object

Every external link list (`chips[*].usage.links`, `models[*].links`, `submissions[*].links`) uses the unified `LinkRef` structure:

```json
{
  "kind": "modelscope",
  "label": "ModelScope RKNNAI (Qwen3.5)",
  "url": "https://www.modelscope.cn/organization/RKNNAI"
}
```

| Field | Type | Required | Rules |
| :--- | :--- | :---: | :--- |
| `kind` | `string` (enum) | Yes | Must be one of `VALID_LINK_KINDS`: `modelscope`, `huggingface`, `github`, `benchmark`, `docs`, `paper`, `modelers`, `gitee`. |
| `label` | `string` | Yes | Non-empty concise label shown on UI link pills (e.g., `"ModelScope AXERA-TECH"`, `"RKNN3 v1.2.0 Benchmark"`). |
| `url` | `string` | Yes | **Strictly `https://` ONLY with a valid non-empty netloc/hostname** (`"." in host` or `localhost`, no whitespace; rejects `http://`, `javascript:`, `data:`, `https://`, `https:///etc/passwd`), live-verified (`HTTP 200`), and never pointing to dead `404` repos, placeholder directories, or wrong vendors. Canonicalize ModelScope URLs to `https://www.modelscope.cn/...`. |

**Normalization (`arena.normalize_links`)**:
- Auto-infers `kind` from hostname when omitted during API submission (`modelscope.cn` → `modelscope`, `huggingface.co` → `huggingface`, `github.com` → `github`, `modelers.cn` → `modelers`, `gitee.com` → `gitee`, `arxiv.org` → `paper`, otherwise `docs` / `benchmark`).
- Parses via `urlparse` (`https://` scheme + valid hostname required), lowercases scheme/host, and canonicalizes bare `modelscope.cn` hosts to `www.modelscope.cn` before deduplicating by `url` while preserving order.
- Drops any URL failing strict `https://` + valid hostname validation (identically in Python `arena.py` and JS `safeHttpsUrl()`).
- External portals hosted on GitCode (e.g., `https://gitcode.com/cann`, `https://gitcode.com/Ascend`) map to `kind: "docs"` with explicit labels (`"GitCode CANN"`, `"GitCode Ascend"`).

---

## 2. `db/chips.json` (`schema_version: "2.0"`)

### 2.1 Top-Level Structure

```json
{
  "schema_version": "2.0",
  "updated_at": "2026-12-16",
  "notes": "Curated 82 edge AI SoCs, NPU coprocessors & desktop unified-memory accelerators ...",
  "chips": [ /* Chip[] */ ]
}
```

### 2.2 `Chip` Object

| Field | Type | Required | Description / Constraints |
| :--- | :--- | :---: | :--- |
| `id` | `string` | Yes | Unique snake_case canonical chip ID (e.g., `rk3562`, `ax8860`, `apple_m6`, `rdk_s600`). |
| `name` | `string` | Yes | Display name (distinguish NDA aliases explicitly, e.g., `Guangyu TC1000 (NDA: WD1)`). |
| `vendor` | `string` | Yes | Silicon vendor name (20 vendors in baseline). |
| `category` | `string` (enum) | Yes | `desktop_unified` \| `edge_ai_box` \| `edge_soc` \| `mcu_ipc` \| `mobile_soc` \| `npu_coprocessor` \| `sbc` \| `x86_mini`. |
| `process_nm` | `int` | Yes | Process node in nm (approximate class documented in `notes` when foundry node is undisclosed). |
| `cpu_clusters` | `Cluster[]` | Yes | Non-empty list of `{"arch": str, "cores": int, "ghz": float}`. Every `arch` MUST exist in `sim.ARCH_PERF`. |
| `isa` | `object` | Yes | Boolean ISA capability flags (`sdot`, `fp16`, `i8mm`, `sve2`, optional `avx2`, `avx512`, `vnni`, `amx`). |
| `mem_type` | `string` | Yes | DRAM technology & speed grade (e.g., `LPDDR5X-9600`, `3D-Stacked DRAM (5GB)`). |
| `mem_bus_bits` | `int` | Yes | Memory bus width in bits. |
| `mem_bw_peak_gbs` | `float` | Yes | Theoretical peak memory bandwidth (GB/s). |
| `mem_bw_eff_gbs` | `float` | Yes | Effective sustained CPU read bandwidth (GB/s). **Do not alter measured calibration anchors** (e.g., `rk3562`: `5.147`, `bw_measured: true`). |
| `bw_measured` | `bool` | Yes | `true` only when empirically measured on target silicon. |
| `ram_gb_default` | `float` | Yes | Default RAM configuration (GB) used for OOM evaluation in `sim.py`. |
| `ram_gb_options` | `number[]` | Yes | Available RAM SKUs (GB). |
| `npu_tops_int8` | `float` | Yes | Headline NPU/TPU INT8 TOPS (specify sparse vs. dense clearly in `notes` / `gotchas`). |
| `npu_tops_int4` | `float` | Yes | Headline INT4 / FP4 TOPS (`0.0` when NPU lacks 4-bit support, e.g., `rdk_x5`). |
| `gpu_tflops_fp16` | `float` | Yes | GPU FP16 TFLOPS (for discrete-GPU-less TPU/NPU boxes like `bm1684x`/`ascend_310p`, explicitly document in `notes` that this represents NPU/TPU FP16). |
| `accel_bw_eff_gbs` | `float` | Yes | Effective sustained memory bandwidth (GB/s) seen by the primary accelerator (GPU/NPU/3D-DRAM). |
| `tdp_w` | `float` | Yes | Typical sustained TDP (Watts). |
| `price_usd` | `float` | No | Public bare-chip, SOM, dev-kit, or base-system USD price (omit when undisclosed; always pair with `price_basis`). |
| `price_basis` | `string` (enum) | **Yes** | Explicit pricing unit: `soc_bare` (bare chip volume ref) \| `module_som` (SOM / M.2 / PCIe card / HAT) \| `devkit_sbc` (dev kit / SBC board) \| `full_system` (retail mini-PC / laptop / desktop box) \| `undisclosed`. |
| `price_status` | `string` (enum) | **Yes** | Provenance status: `official_verified` \| `channel_est` \| `vendor_bom_est` \| `unverified_removed` (NDA/unverifiable quotes removed from `price_usd`) \| `undisclosed`. |
| `price_source_url` | `string` | Cond. | Required `https://` reference URL whenever `price_usd > 0`. |
| `price_source_label` | `string` | Cond. | Concise link label for the price source reference. |
| `price_checked_at` | `string` | Cond. | ISO date (`YYYY-MM-DD`) when the price reference was last audited. |
| `price_note` | `string` | No | Optional street-price, SKU, or MSRP-vs-promo context (e.g., `"Retail 48GB box (~$1,859 list; promos near $1,550)"`). |
| `source` | `string` (enum) | No | `public_vendor_spec` \| `nda_vendor_briefing`. **Never** label NDA-only or pre-announcement briefing specs as `public_vendor_spec`. |
| `official_url` | `string` | Yes | Live-verified vendor/product reference URL (`https://...`). |
| `supply` | `Supply` | Yes | `status` (`MP` \| `ES_Sample` \| `Roadmap`), `mp_date`, `lead_time_weeks`, `som_available`, `min_volume_direct`, `yield_risk`, `supply_note`. |
| `packaging` | `object` | No | Physical package code, dimensions, ball pitch, `memory_architecture`, PCB layers, thermals. |
| `usage` | `ChipUsage` | **Yes (`82/82`)** | SDK, runtimes, quantization formats, quickstart, gotchas, **`links`**, and **`qwen35_npu_status`**. Every chip (`82/82`) MUST provide a complete `usage` block. |

### 2.3 `ChipUsage` Object (Schema v2.0 Extensions)

```json
"usage": {
  "sdk_name": "RKNN3 SDK (rknn3-toolkit + rknn3-model-zoo)",
  "sdk_repo": "https://github.com/airockchip/rknn3-toolkit",
  "supported_runtimes": ["RKNN3 (rkllm3-server)", "rknn3_session_test"],
  "os_support": ["Linux aarch64/x86_64 host (PCIe/USB/Ethernet)"],
  "quant_formats": ["W4A16_G32 (GRQ, native 4-bit)", "W4BF16", "W8A8"],
  "quickstart_cmd": "...",
  "qwen35_npu_status": "verified_native",
  "links": [
    {"kind": "github", "label": "RKNN3 Toolkit", "url": "https://github.com/airockchip/rknn3-toolkit"},
    {"kind": "github", "label": "RKNN3 Model Zoo", "url": "https://github.com/airockchip/rknn3-model-zoo"},
    {"kind": "modelscope", "label": "ModelScope RKNNAI", "url": "https://www.modelscope.cn/organization/RKNNAI"}
  ],
  "gotchas": ["..."]
}
```

#### `usage.qwen35_npu_status` Enum (Code-/Log-Verified `GatedDeltaNet` Readiness)

`Qwen3.5` replaces 75% of attention layers with recurrent `GatedDeltaNet` linear attention (`full_attention_interval=4`, `CausalConv1d`). Never extrapolate `Qwen3.5` NPU readiness from dense `Qwen2.5`/`Qwen3` support.

| Enum Value | Exact Criteria | Representative Chips |
| :--- | :--- | :--- |
| `verified_native` | Code-, log-, or first-party benchmark-verified native NPU / GPU accelerator execution of `Qwen3.5` `GatedDeltaNet` layers. | Apple M1–M6 (`mlx-lm`), NVIDIA Orin/Thor/GB10 (`TensorRT-Edge-LLM`), Rockchip RK3588/3576/3562/RV1126B (`rknn-llm >= v1.3.1`) & RK1820/1828/3572 (`rknn3 v1.2.0`), Axera AX650N/8850 (`Pulsar2 v5.0`) & AX8860 (`ggml-axera`), AMD HX 370 / Max+ 395 (`ROCm/FastFlowLM`), D-Robotics RDK S600 (`OELLM 2.0`), MediaTek Genio 720 / Pro 5100 (`NeuroPilot`), Sophgo BM1684X/BM1688/CV84X6 (`LLM-TPU --dynamic`), Huawei Ascend 310P / Atlas 300I Duo (`vllm-ascend`). |
| `partial_constrained` | Hybrid `GatedDeltaNet` runs on CPU/iGPU or wrapper runtime, while static NPU execution is constrained or unavailable. | Qualcomm QCS6490/8550/IQ9/Snapdragon 8 Gen 3/8 Elite Gen 5/X2 Elite (`GENIEX_LLAMACPP` GGUF wrapper only; no static QAIRT binary & `ggml-hexagon` lacks `GATED_DELTA_NET`), Intel Lunar Lake / Panther Lake (OpenVINO GenAI GA on CPU & Xe2/Xe3 iGPU; NPU 4/5 constrained by `--sym`/static shapes). |
| `cpu_gpu_only` | Capable of running `Qwen3.5` on CPU/GPU (`>= 1 GB` RAM via `llama.cpp` / `MNN` / `OpenVINO`), while having either no NPU or a CV/audio/fixed-shape NPU/BPU that does not decode LLMs. | CIX P1, D-Robotics RDK X5 (`hobot_llamacpp`), Raspberry Pi 4/5, Intel N100, RK3566/3568/3399/3326, Allwinner A527/MR536/T736/A733, Amlogic S928X/A311D2, UNISOC UIS7885, MediaTek Genio 700/1200. |
| `unsupported` | Either (a) a dedicated LLM/NPU accelerator/coprocessor stack supporting dense `Qwen2.5`/`Qwen3` that explicitly lacks `Qwen3.5` (`GatedDeltaNet`) NPU support as of `2026-12`, or (b) an ultra-constrained MCU/IPC chip (`< 1 GB` RAM or Cortex-A7 vision-only) that cannot fit/run `Qwen3.5`. | D-Robotics RDK S100/S100P (`OELLM 1.0`), Hailo-10H (`MODELS.rst` Qwen3 only), Axera AX630C, Amlogic A311Y3 (`ADLA3` Qwen3 only), Huawei Ascend 310B (`vllm-ascend` `unplanned yet`), MediaTek MT8875/8883/8893 (dense Qwen3 only on IoT AI Hub), RK3506 (`256 MB` RAM), RV1106, SigmaStar SSU9361. |
| `nda_unverified` | Pre-silicon `Roadmap` or closed-NDA chips (`source: "nda_vendor_briefing"`) with zero public `Qwen3.5` SDK/runtime evidence. **Invariant**: no chip with `source: "public_vendor_spec"` may use `nda_unverified`. | `rk3668`, `rk3688`, `rk1860`, `cix_p2`, `guangyu_wd1`, `amicro_am810x`, `amicro_am710x`, `sigmastar_ssu9588`, `unisoc_n02`. |

---

## 3. `db/models.json` (`schema_version: "2.0"`)

### 3.1 Top-Level Structure

```json
{
  "schema_version": "2.0",
  "models": [ /* Model[] — 15 canonical models */ ]
}
```

### 3.2 Model Paradigm Taxonomy & Fields

| Field | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `id` | `string` | Yes | Unique model ID (`15` canonical IDs: 12 baseline + `qwen3_4b`, `gemma4_e2b`, `qwen35_35b_a3b`). |
| `name` | `string` | Yes | Human-readable model & quant label. |
| `paradigm` | `string` (enum) | Yes | UI & analytics paradigm tag: `dense_gqa` \| `hybrid_deltanet` \| `multimodal_omni` \| `sparse_moe_hybrid`. |
| `architecture` | `string` (enum) | Yes | Physics dispatcher in `sim.py`: `dense_gqa` \| `hybrid_gated_deltanet` \| `multimodal_ple` \| `sparse_moe_hybrid`. |
| `family` | `string` | Yes | Model family string (e.g., `Qwen3.5`, `Qwen3`, `Gemma 4`, `Edge-v2.3`). |
| `modalities` | `string[]` | Yes | Supported I/O modalities, e.g., `["text"]`, `["text", "vision"]`, `["text", "vision", "audio"]`. |
| `total_params_b` | `float` | Yes | Total stored parameters in billions (determines RAM footprint & OOM). |
| `active_params_b` | `float` | Yes | Per-token active decode parameters in billions (determines 1-token bandwidth read). |
| `links` | `LinkRef[]` | Yes | Non-empty verified links (canonical ModelScope & HuggingFace repos, papers/cards). |
| Geometry | `int` / `bool` | Yes | `n_layers`, `d_model`, `ff_dim`, `n_heads`, `n_kv_heads`, `head_dim`, `vocab_size`, `tied_embeddings`, `weight_bits`, `group_size`, `extra_ram_mb`, `default_prefill_tokens`, `default_kv_len`. |

### 3.3 Architecture-Specific Physics Extensions (`sim.py`)

1. **`dense_gqa`**: Standard Transformer (`L` full GQA layers + SwiGLU MLP). All dense calibration anchors (`rk3562 × edge_v23_03b_dualffn`) remain bit-identical (`MAPE = 2.00%`).
2. **`hybrid_gated_deltanet`** (`qwen35_08b`, `qwen35_2b`, `qwen35_4b`):
   - Fields: `full_attention_interval` (`4`), `linear_num_key_heads`, `linear_num_value_heads`, `linear_key_head_dim`, `linear_value_head_dim`, `linear_conv_kernel_dim`.
   - Physics: Only `L_full = L // interval` layers scale KV cache with sequence length; the remaining `L_lin = L - L_full` layers allocate fixed recurrent state (`nv * kd * vd * 4 B`) + causal conv state (`conv_k * conv_dim * 2 B`).
3. **`multimodal_ple`** (`gemma4_e2b`):
   - Fields: `ple_config` (`vocab_per_layer`, `dim`, multimodal vision/audio encoder weights), `full_attention_interval`, `sliding_window`, `num_kv_shared_layers`, `use_double_wide_mlp`.
   - Physics: Separates total stored weights (`total_weights_mb`, including Per-Layer Embeddings & W8 vision/audio encoders for `rss_mb` / OOM) from per-token active decode bytes (`weights_mb`), and tracks KV cache only on non-KV-shared layers (capping sliding-window layers at `sliding_window`).
4. **`sparse_moe_hybrid`** (`qwen35_35b_a3b`):
   - Fields: total routed experts (`num_experts`), active routed experts per token (`num_experts_per_tok`), `moe_intermediate_size`, `shared_expert_intermediate_size`, plus hybrid `GatedDeltaNet` fields.
   - Physics: `total_weights_mb` includes **all** experts (`total_params`) for `rss_mb` & OOM checks (cleanly OOMing on `<=16 GB` edge boards while fitting on `>=32–128 GB` systems); 1-token AR decode reads only `active_params` (~3B, `<25%` of `total_weights_mb`); `M=4` speculative verification applies an expert-union multiplier (`~2.6×`) to routed active FFN bytes (`moe_active_ffn_mb`) so multi-token MoE verification bandwidth is realistic.

---

## 4. `db/arena_submissions.json` (`schema_version: "2.0"`)

### 4.1 Top-Level Structure

```json
{
  "schema_version": "2.0",
  "updated_at": "2026-12-16",
  "description": "XChips verified & community benchmark submissions (Chip x Model x Acceleration Recipe).",
  "submissions": [ /* Submission[] */ ]
}
```

### 4.2 `Submission` Object

| Field | Type | Required | Rules |
| :--- | :--- | :---: | :--- |
| `id` | `string` | Yes | Unique submission ID (`sub_<chip_id>_<model_id>_<tag>`). |
| `chip_id` | `string` | Yes | Foreign key into `db/chips.json` (`82` canonical IDs). |
| `model_id` | `string` | Yes | Foreign key into `db/models.json` (`15` canonical IDs). |
| `model_reported` | `string` | Yes | Exact checkpoint name benchmarked (e.g., `Qwen3.5-4B (MXFP4 + MTP)`). |
| `verification_tier` | `string` (enum) | Yes | One of the 6 verified tiers (`lab_verified`, `vendor_reported`, `vendor_repo`, `community_verified`, `community_pr`, `community_repo`) — see §4.3 below (`sim_baseline` is reserved for unverified Roofline entries). |
| `chip_count` | `int` | No | Optional positive integer (`>= 1`, default `1`) for multi-chip cascade runs (e.g., `5` for `5x RK1828` running `qwen35_35b_a3b`). In `arena.py` & `web/arena.html`, `chip_count` scales effective price (`effective_price_usd = price_usd * chip_count`), power (`power_w` or `tdp_w * chip_count`), roofline ceiling (`roofline_upper_tps * chip_count`), and RAM capacity (`effective_ram_gb = round(ram_gb_default * chip_count, 2)`). Effective OOM is computed genuinely from `rss_mb > effective_ram_gb * 1024 * 0.85`; when multi-chip RAM fits (`not eff_oom`) on a single-chip-OOM model, `bottleneck` becomes `"MEMORY (Multi-Chip)"` (never `oom: false` with `bottleneck: "OOM"`). Multi-chip cascades (`chip_count > 1`) are excluded from the single-chip Pareto frontier. On `POST /api/arena/submit`, non-integer or `<= 0` `chip_count` and impossible OOM runs (`rss_mb > effective_ram_gb * 1024 * 0.85`, matching the exact `0.85` display OOM threshold across `sim.py`, `arena.py`, and `web/arena.html`) are rejected with HTTP `400`. |
| `engine` | `string` | Yes | Runtime/backend string (explicitly note CPU fallback or multi-card cascade, e.g., `5x RK1828`, `GENIEX_LLAMACPP q4_0`). |
| `quant` | `string` | Yes | Exact quantization & KV format (e.g., `W4A16_G32 + INT4 KV`, `Q4_0`, `MXFP4`). |
| `techniques` | `string[]` | Yes | List of acceleration techniques (e.g., `["MTP-4", "Zero-Replay Tap"]`). |
| `decode_tps` | `float` | Yes | Positive steady-state decode tokens/sec (`> 0`). Use honest multi-prompt mean where measured (place single-prompt peaks in `decode_tps_range` / `notes`); never substitute prompt prefill tok/s! |
| `decode_tps_range` | `[float, float]` | No | Min–max range across prompt categories where measured. |
| `ttft_ms` | `float \| null` | No | Time-to-first-token in milliseconds (set `null` or omit when not measured under the same protocol as `decode_tps`). |
| `rss_mb` | `float \| null` | No | Peak resident memory / CMM footprint (MB). |
| `power_w` | `float \| null` | No | Measured total system/card power draw during decode (W; reflect aggregate power when `chip_count > 1`). |
| `parity` | `string` | **Yes (non-empty)** | Exact parity / accuracy check (e.g., `GSM8K 92.04% vs 93.63% FP32`, `18/18 Bit-Exact`). |
| `author` | `string` | Yes | Lab, vendor, or contributor handle (label NDA briefings explicitly, e.g., `CIX (NDA Vendor Briefing)`). |
| `repro_cmd` | `string` | **Yes (non-empty)** | Reproducible CLI invocation or SDK steps (note `sim.py` baseline command uses `python3 sim.py run --chip <id> --model <id>`). |
| `code_url` | `string` | **Yes (non-empty)** | Primary `https://...` reference URL (backward-compatible primary link; **empty strings and non-`https://` schemes are forbidden in v2.0**). |
| `links` | `LinkRef[]` | **Yes (non-empty)** | One or more live-verified `https://` `LinkRef` objects (include ModelScope, HuggingFace, GitHub, and official benchmark links whenever available). |
| `bench_protocol` | `BenchProtocol` | No | Structured measurement protocol (`prompt_tokens`, `gen_tokens`, `ctx_len`, `batch_size`, `speculative`). **Strict honesty rule**: *Only record measured values explicitly stated in the primary source; omit unmeasured fields — never stamp boilerplate defaults (such as `128/128/4096`).* |
| `date` | `string` | Yes | ISO date `YYYY-MM-DD`. |
| `notes` | `string` | Yes | Hardware revision, OS/SDK version, governor settings, and caveats. |

### 4.3 `verification_tier` Priority, Labels & Elo CI Semantics

All 6 verified submission tiers (plus `sim_baseline`) are wired identically across `arena.py` (`TIER_PRIORITY`, `TIER_LABELS`) and `web/arena.html` (`TIER_PRI`, `TIER_LBL`, `tierBadge()`), and the 6 per-tier counts in `/api/arena/overview` sum **exactly** to `total_submissions`:

| `verification_tier` | Priority | API `tier_label` | UI Pill Badge | Elo Base CI | Meaning |
| :--- | :---: | :--- | :--- | :---: | :--- |
| `lab_verified` | `4` | `实机实测` | `Lab Verified` | `14` | Directly measured in-house on physical hardware with full logs & parity audit. |
| `vendor_reported` | `3` | `厂商实测` | `Vendor Reported` | `19` | First-party benchmark published in official vendor docs, release notes, or benchmark tables. |
| `vendor_repo` | `3` | `厂商仓库` | `Vendor Repo` | `20` | Official vendor model repository / README measurement (ModelScope, HuggingFace, GitHub). |
| `community_verified` | `2` | `社区实测` | `Community Verified` | `21` | Independently reproduced community benchmark with public methodology & logs. |
| `community_pr` | `1` | `社区提交` | `Community PR` | `22` | Developer-submitted PR / Web UI benchmark passing physics & link checks. |
| `community_repo` | `1` | `社区仓库` | `Community Repo` | `23` | Public third-party community repository benchmark (e.g., open-source SBC benchmark repos). |
| `sim_baseline` | `0` | `理论仿真` | `Sim Baseline` | `32` | Analytical roofline estimate from `sim.py` (no hardware submission yet). |

---

## 5. Ingestion & Validation Checklist

Before merging any update to `db/chips.json`, `db/models.json`, or `db/arena_submissions.json`:

1. **Calibration Invariant**:
   ```bash
   python3 sim.py --calibrate
   ```
   Must remain `MAPE <= 2.00%` (never alter `rk3562` measured fields or dense roofline constants).
2. **Full Unit & Schema v2.0 Regression Suite**:
   ```bash
   python3 -m unittest discover -s tests -v
   ```
   Verifies canonical counts (`82` chips × `15` models = `1,230` cells), `82/82` chip `usage` coverage, zero duplicate IDs, zero dangling FKs, 100% non-empty `parity`/`repro_cmd`/`code_url` + valid `https://` `links[]`, 6-tier overview sum == `total_submissions`, zero `public_vendor_spec` + `nda_unverified` mismatches, MoE OOM & multi-chip `chip_count` physics, and URL/prefill regression guards.
3. **Static Bundle Rebuild**:
   ```bash
   python3 build_pages.py
   ```
   Regenerates `docs/index.html` and `docs/data/arena_bundle.json` (`schema_version: "2.0"`).
4. **Evidence Hygiene**:
   - Every new URL must return `HTTP 200` (no `404` repos, no unverified guesses).
   - Never conflate prompt prefill tok/s with decode tok/s, sparse TOPS with dense TOPS, or `Qwen3` dense NPU support with `Qwen3.5` `GatedDeltaNet` NPU support.
   - Closed-NDA specs must use `source: "nda_vendor_briefing"` and `qwen35_npu_status: "nda_unverified"` rather than inventing public repos.
