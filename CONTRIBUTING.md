# Contributing to Hardware Arena

We welcome benchmark submissions, faster inference kernels, and new edge SoC profiles from developers, open-source engine authors, and silicon vendors!

## 1. Submitting a New Acceleration Recipe / Benchmark

You can submit via the Web UI (`+ 提交加速方案`) or open a Pull Request editing `db/arena_submissions.json`:

```json
{
  "id": "sub_<chip_id>_<model_id>_<short_tag>",
  "chip_id": "rk3576",
  "model_id": "qwen25_15b",
  "model_reported": "Qwen2.5-1.5B-Instruct",
  "verification_tier": "community_pr",
  "engine": "llama.cpp + NEON SDOT",
  "quant": "Q4_0",
  "techniques": ["NEON SDOT", "RoPE LUT"],
  "decode_tps": 18.5,
  "ttft_ms": 420.0,
  "rss_mb": 1180.0,
  "power_w": 5.0,
  "parity": "Greedy token parity verified",
  "author": "@your-github-handle",
  "repro_cmd": "./llama-bench -m qwen2.5-1.5b-q4_0.gguf -t 8 -p 64 -n 128",
  "code_url": "https://github.com/...",
  "date": "2026-12-06",
  "notes": "Board revision, OS kernel, CPU/NPU governor, ambient temp."
}
```

### Verification Rules
1. **Reproducibility**: Include exact `repro_cmd`, quantization format, and engine commit/version.
2. **Parity / Quality**: Speculative decoding or quantization speedups must state output parity or perplexity impact.
3. **Roofline Physics Sanity Check**: Any single-token autoregressive claim exceeding `2.5×` the hardware memory-bandwidth ceiling without speculative/MTP decoding is flagged for reproduction audit.

## 2. Adding a New Chip

Add an entry to `db/chips.json` with `id`, `name`, `vendor`, `cpu_clusters`, `mem_bw_eff_gbs`, `ram_gb_default`, `tdp_w`, `price_usd`, `official_url`, and `supply.status` (`MP` / `ES_Sample` / `Roadmap`), then run:

```bash
python3 -m unittest discover -s tests -v
```
