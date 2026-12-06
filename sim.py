#!/usr/bin/env python3
"""
edge-infer-sim: Calibrated Roofline + Microarchitecture Edge LLM Inference Simulator.
Zero external dependencies (Python 3.9+ stdlib only).
"""

import argparse
import json
import math
import pathlib
import sys
from typing import Any, Dict, List, Optional, Tuple

ROOT = pathlib.Path(__file__).resolve().parent
DB_DIR = ROOT / "db"

# Per-core sustained INT8/W4A8 MACs/cycle & FP32 FLOPs/cycle by microarchitecture
ARCH_PERF = {
    "Cortex-A7":       {"smlal": 4.0,  "sdot": 4.0,  "i8mm": 4.0,   "fp32": 2.0,  "scalar_scale": 1.6},
    "Cortex-A53":      {"smlal": 8.0,  "sdot": 8.0,  "i8mm": 8.0,   "fp32": 4.0,  "scalar_scale": 1.0},
    "Cortex-A55":      {"smlal": 8.0,  "sdot": 16.0, "i8mm": 16.0,  "fp32": 4.0,  "scalar_scale": 0.82},
    "Cortex-A72":      {"smlal": 16.0, "sdot": 16.0, "i8mm": 16.0,  "fp32": 8.0,  "scalar_scale": 0.55},
    "Cortex-A76":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.42},
    "Cortex-A78":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.38},
    "Cortex-A78AE":    {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.38},
    "Cortex-A510":     {"smlal": 8.0,  "sdot": 16.0, "i8mm": 32.0,  "fp32": 4.0,  "scalar_scale": 0.72},
    "Cortex-A520":     {"smlal": 8.0,  "sdot": 16.0, "i8mm": 32.0,  "fp32": 4.0,  "scalar_scale": 0.68},
    "Cortex-A715":     {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 8.0,  "scalar_scale": 0.34},
    "Cortex-A720":     {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 8.0,  "scalar_scale": 0.32},
    "Cortex-X3":       {"smlal": 24.0, "sdot": 48.0, "i8mm": 96.0,  "fp32": 16.0, "scalar_scale": 0.25},
    "Cortex-X4":       {"smlal": 24.0, "sdot": 48.0, "i8mm": 96.0,  "fp32": 16.0, "scalar_scale": 0.22},
    "Apple-Firestorm": {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 16.0, "scalar_scale": 0.18},
    "Apple-Icestorm":  {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.40},
    "Apple-M4-P":      {"smlal": 32.0, "sdot": 64.0, "i8mm": 192.0, "fp32": 32.0, "scalar_scale": 0.12},
    "Apple-M4-E":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 16.0, "scalar_scale": 0.30},
    "x86-Gracemont":   {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 16.0, "scalar_scale": 0.30},
    "x86-Zen5":        {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 32.0, "scalar_scale": 0.14},
    "x86-Zen5c":       {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 32.0, "scalar_scale": 0.16},
}


def load_json(path: pathlib.Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def bytes_per_weight(bits: int, group_size: int) -> float:
    if bits == 4:
        return (group_size * 0.5 + 2.0) / group_size  # FP16 scale per block
    if bits == 8:
        return (group_size * 1.0 + 2.0) / group_size
    if bits == 16:
        return 2.0
    if bits == 32:
        return 4.0
    return bits / 8.0


def model_footprint(model: Dict[str, Any], kv_len: Optional[int] = None) -> Dict[str, float]:
    L = model["n_layers"]
    d = model["d_model"]
    ff = model["ff_dim"]
    nh = model["n_heads"]
    nkv = model["n_kv_heads"]
    hd = model["head_dim"]
    vocab = model["vocab_size"]
    bpw = bytes_per_weight(model["weight_bits"], model.get("group_size", 64))
    kv = kv_len if kv_len is not None else model.get("default_kv_len", 128)

    attn_params = d * (nh * hd + 2 * nkv * hd) + (nh * hd) * d
    mlp_params = 3 * d * ff
    active_params = L * (attn_params + mlp_params)

    weights_bytes = active_params * bpw
    embed_bytes = vocab * d * bpw
    head_q4_bytes = embed_bytes
    head_1bit_bytes = vocab * (d / 8.0) + 512.0 * d * bpw
    kv_bytes = L * kv * 2.0 * (nkv * hd) * 4.0  # FP32 KV cache

    total_model_mb = (
        weights_bytes
        + embed_bytes * (1.0 if model.get("tied_embeddings", True) else 2.0)
        + head_1bit_bytes
        + kv_bytes
    ) / (1024.0 * 1024.0)
    rss_mb = total_model_mb + model.get("extra_ram_mb", 80.0)

    return {
        "active_params": float(active_params),
        "weights_mb": weights_bytes / 1e6,
        "head_q4_mb": head_q4_bytes / 1e6,
        "head_1bit_mb": head_1bit_bytes / 1e6,
        "kv_mb": kv_bytes / 1e6,
        "rss_mb": rss_mb,
    }


def chip_compute(chip: Dict[str, Any]) -> Dict[str, float]:
    isa = chip.get("isa", {})
    use_i8mm = bool(isa.get("i8mm") or isa.get("avx512") or isa.get("amx"))
    use_sdot = bool(isa.get("sdot") or isa.get("vnni"))
    int8_gmac = 0.0
    fp32_gflop = 0.0
    total_cores = 0
    best_scalar = 2.0

    for cl in chip["cpu_clusters"]:
        prof = ARCH_PERF.get(cl["arch"], ARCH_PERF["Cortex-A55"])
        c = cl["cores"]
        ghz = cl["ghz"]
        total_cores += c
        rate = prof["i8mm"] if use_i8mm else (prof["sdot"] if use_sdot else prof["smlal"])
        int8_gmac += c * ghz * rate
        fp32_gflop += c * ghz * prof["fp32"]
        # Scalar speed scales inversely with frequency relative to 2.0 GHz A53 anchor
        best_scalar = min(best_scalar, prof["scalar_scale"] * (2.016 / max(ghz, 0.5)))

    accel_tops = max(
        chip.get("npu_tops_int4", 0.0),
        chip.get("npu_tops_int8", 0.0),
        chip.get("gpu_tflops_fp16", 0.0) * 2.0,
    )
    return {
        "int8_gmac_s": int8_gmac,
        "fp32_gflop_s": fp32_gflop,
        "total_cores": float(total_cores),
        "scalar_factor": best_scalar,
        "accel_tops": float(accel_tops),
        "has_sdot": 1.0 if use_sdot else 0.0,
    }


def simulate_strategies(
    chip: Dict[str, Any],
    model: Dict[str, Any],
    kv_len: Optional[int] = None,
    prefill_tokens: Optional[int] = None,
) -> Dict[str, Any]:
    fp = model_footprint(model, kv_len)
    comp = chip_compute(chip)
    bw_eff = float(chip["mem_bw_eff_gbs"])
    bw_peak = float(chip.get("mem_bw_peak_gbs", bw_eff * 1.4))
    accel_bw = float(chip.get("accel_bw_eff_gbs", bw_eff))
    ram_gb = float(chip.get("ram_gb_default", 4.0))
    oom = fp["rss_mb"] > (ram_gb * 1024.0 * 0.85)

    L = model["n_layers"]
    ff = model["ff_dim"]
    nh = model["n_heads"]
    nkv = model["n_kv_heads"]
    # Calibrated scalar overhead anchored to RK3562 (28L, ff=3072, 4c A53 @ 2.016 GHz):
    # - uncached RoPE pow/cos/sin: ~2.1 ms/tok
    # - single-threaded SwiGLU expf: ~2.6 ms/tok (parallel 4c: ~0.7 ms/tok)
    # - OpenMP barriers + quantize: ~1.8 ms/tok
    layer_ratio = (L * (nh + nkv)) / (28.0 * 16.0)
    ff_ratio = (L * ff) / (28.0 * 3072.0)
    sc = comp["scalar_factor"]
    cores_eff = min(comp["total_cores"], 8.0)

    t_rope_uncached_ms = 2.1 * layer_ratio * sc
    t_swiglu_1t_ms = 2.6 * ff_ratio * sc
    t_swiglu_mt_ms = t_swiglu_1t_ms / max(1.0, cores_eff * 0.78)
    t_sync_ms = 1.6 * (L / 28.0) * sc

    # Base decode MACs (in GMAC) for 1 token
    gmac_1tok = fp["active_params"] / 1e9
    bw_util_base = 0.88 if comp["has_sdot"] else 0.85
    m4_cmp_util = 0.38 if comp["has_sdot"] else 0.255

    def eval_strategy(
        key: str,
        label: str,
        bytes_mb: float,
        mac_gmac: float,
        tokens_per_step: float,
        bw_util: float,
        compute_util: float,
        overhead_ms: float,
        use_accel: bool = False,
        lower_mult: float = 0.75,
        upper_tokens: Optional[float] = None,
    ) -> Dict[str, Any]:
        use_bw = accel_bw if use_accel else bw_eff
        peak_comp = (comp["accel_tops"] * 500.0) if use_accel else comp["int8_gmac_s"]
        if key == "naive_fp32_dequant":
            peak_comp = comp["fp32_gflop_s"]

        t_mem_exp = bytes_mb / max(use_bw * bw_util, 1e-6)  # MB / (GB/s) = ms
        t_cmp_exp = (mac_gmac / max(peak_comp * compute_util, 1e-6)) * 1000.0
        t_roof_exp = max(t_mem_exp, t_cmp_exp)
        t_total_exp = t_roof_exp + overhead_ms
        tps_exp = (tokens_per_step * 1000.0) / t_total_exp

        # Physical upper bound: 100% effective BW & peak compute, zero scalar overhead
        t_mem_up = bytes_mb / max(use_bw, 1e-6)
        t_cmp_up = (mac_gmac / max(peak_comp, 1e-6)) * 1000.0
        up_tok = upper_tokens if upper_tokens is not None else tokens_per_step
        tps_up = (up_tok * 1000.0) / max(t_mem_up, t_cmp_up)

        # Conservative lower bound: thermal throttle / background contention / lower draft hit
        tps_low = tps_exp * lower_mult

        bottleneck = "OOM" if oom else ("COMPUTE" if t_cmp_exp > t_mem_exp else "MEMORY")
        return {
            "key": key,
            "label": label,
            "tps_lower": round(tps_low, 1),
            "tps_expected": round(tps_exp, 1),
            "tps_upper": round(tps_up, 1),
            "ms_per_step": round(t_total_exp, 1),
            "bottleneck": bottleneck,
        }

    bytes_q4_fullhead = fp["weights_mb"] + fp["kv_mb"] + fp["head_q4_mb"]
    bytes_q4_bithead = fp["weights_mb"] + fp["kv_mb"] + fp["head_1bit_mb"]

    strategies = [
        eval_strategy(
            "naive_fp32_dequant",
            "Naive Q4->FP32 Dequant",
            bytes_mb=bytes_q4_fullhead,
            mac_gmac=gmac_1tok * 2.0,  # FP32 dequant + FMA
            tokens_per_step=1.0,
            bw_util=0.45,
            compute_util=0.112,
            overhead_ms=t_rope_uncached_ms + t_swiglu_1t_ms + t_sync_ms + 3.0 * sc,
            lower_mult=0.72,
        ),
        eval_strategy(
            "w4a8_fastbithead",
            "W4xA8 SMLAL/SDOT + FastBitHead",
            bytes_mb=bytes_q4_bithead,
            mac_gmac=gmac_1tok,
            tokens_per_step=1.0,
            bw_util=bw_util_base * 0.99,
            compute_util=0.45,
            overhead_ms=t_rope_uncached_ms + t_swiglu_1t_ms + t_sync_ms,
            lower_mult=0.75,
        ),
        eval_strategy(
            "w4a8_full_opt",
            "Full Opt AR (1-row + RoPE LUT + Par-SwiGLU + NEON Head)",
            bytes_mb=bytes_q4_bithead,
            mac_gmac=gmac_1tok,
            tokens_per_step=1.0,
            bw_util=bw_util_base,
            compute_util=0.55,
            overhead_ms=t_swiglu_mt_ms + t_sync_ms,
            lower_mult=0.78,
        ),
        eval_strategy(
            "spec3_m4_mid",
            "Lossless Spec3 (M=4, mid hit ~2.2 tok/step)",
            bytes_mb=fp["weights_mb"] + fp["kv_mb"] + 2.5 * fp["head_1bit_mb"],
            mac_gmac=gmac_1tok * 4.0,
            tokens_per_step=2.2,
            bw_util=0.72 if not comp["has_sdot"] else 0.82,
            compute_util=m4_cmp_util,
            overhead_ms=2.2 * t_swiglu_mt_ms + 1.4 * t_sync_ms,
            lower_mult=0.75,
            upper_tokens=3.0,
        ),
        eval_strategy(
            "spec3_m4_high",
            "Lossless Spec3 (M=4, high hit ~3.2 tok/step)",
            bytes_mb=fp["weights_mb"] + fp["kv_mb"] + 3.2 * fp["head_1bit_mb"],
            mac_gmac=gmac_1tok * 4.0,
            tokens_per_step=3.2,
            bw_util=0.72 if not comp["has_sdot"] else 0.82,
            compute_util=m4_cmp_util,
            overhead_ms=2.6 * t_swiglu_mt_ms + 1.5 * t_sync_ms,
            lower_mult=0.78,
            upper_tokens=4.0,
        ),
    ]

    if comp["accel_tops"] >= 4.0:
        is_gpu_like = chip.get("gpu_tflops_fp16", 0.0) >= 4.0
        accel_oh = 0.25 if is_gpu_like else (0.7 + 0.2 * (L / 28.0))
        strategies.append(
            eval_strategy(
                "accel_npu_gpu",
                f"NPU/GPU Offload ({comp['accel_tops']:.0f} TOPS, W4A16/W4A8)",
                bytes_mb=fp["weights_mb"] + fp["kv_mb"] + fp["head_1bit_mb"],
                mac_gmac=gmac_1tok,
                tokens_per_step=1.0,
                bw_util=0.82 if is_gpu_like else 0.78,
                compute_util=0.45,
                overhead_ms=accel_oh,
                use_accel=True,
                lower_mult=0.74,
            )
        )

    # Prefill & optional Audio Encoder estimate
    ptoks = prefill_tokens if prefill_tokens is not None else model.get("default_prefill_tokens", 32)
    prefill_mac = gmac_1tok * ptoks
    prefill_mem_ms = (fp["weights_mb"] * math.ceil(ptoks / 4.0)) / max(bw_eff * 0.72, 1e-6)
    prefill_cmp_ms = (prefill_mac / max(comp["int8_gmac_s"] * (m4_cmp_util * 0.58), 1e-6)) * 1000.0
    prefill_ms = max(prefill_mem_ms, prefill_cmp_ms) + ptoks * (t_swiglu_mt_ms * 0.8) + 2.0 * t_sync_ms

    audio_enc_ms = 0.0
    if model.get("audio_enc_gmac", 0.0) > 0:
        a_mem = model.get("audio_enc_mb", 67.0) / max(bw_eff * 0.65, 1e-6)
        a_cmp = (model["audio_enc_gmac"] / max(comp["int8_gmac_s"] * 0.38, 1e-6)) * 1000.0
        audio_enc_ms = max(a_mem, a_cmp)

    return {
        "chip": chip["id"],
        "chip_name": chip["name"],
        "model": model["id"],
        "model_name": model["name"],
        "ram_gb": ram_gb,
        "rss_mb": round(fp["rss_mb"], 1),
        "oom": oom,
        "bw_eff_gbs": bw_eff,
        "bw_measured": bool(chip.get("bw_measured", False)),
        "int8_gmac_s": round(comp["int8_gmac_s"], 1),
        "prefill_tokens": ptoks,
        "prefill_ms": round(prefill_ms, 1),
        "audio_enc_ms": round(audio_enc_ms, 1),
        "ttft_ms": round(audio_enc_ms + prefill_ms, 1),
        "strategies": strategies,
    }


def print_run(res: Dict[str, Any]) -> None:
    bw_tag = "measured" if res["bw_measured"] else "est"
    status = "OOM (RAM INSUFFICIENT)" if res["oom"] else "OK"
    print(f"=== {res['chip_name']} ({res['chip']}) x {res['model_name']} ===")
    print(
        f"RAM: {res['rss_mb']} MB / {res['ram_gb']*1024:.0f} MB [{status}] | "
        f"CPU Eff BW: {res['bw_eff_gbs']} GB/s ({bw_tag}) | Peak INT8: {res['int8_gmac_s']} GMAC/s"
    )
    print(
        f"Prefill ({res['prefill_tokens']} tok): {res['prefill_ms']} ms | "
        f"Audio Enc: {res['audio_enc_ms']} ms | Est TTFT: {res['ttft_ms']} ms\n"
    )
    print(f"{'Strategy':<56} | {'Lower':>7} | {'Expected':>8} | {'Upper':>7} | {'Bottleneck'}")
    print("-" * 98)
    for s in res["strategies"]:
        print(
            f"{s['label']:<56} | {s['tps_lower']:>7.1f} | {s['tps_expected']:>8.1f} | "
            f"{s['tps_upper']:>7.1f} | {s['bottleneck']}"
        )


def cmd_calibrate(chips: Dict[str, Any], models: Dict[str, Any]) -> None:
    cal = load_json(DB_DIR / "calibration.json")["anchors"]
    print(f"{'Anchor':<54} | {'Measured':>8} | {'Sim Exp':>8} | {'Err %':>7}")
    print("-" * 88)
    errs = []
    for a in cal:
        res = simulate_strategies(chips[a["chip_id"]], models[a["model_id"]])
        st = {s["key"]: s for s in res["strategies"]}[a["strategy"]]
        err = (st["tps_expected"] - a["measured_tps"]) / a["measured_tps"] * 100.0
        errs.append(abs(err))
        print(f"{a['name'][:54]:<54} | {a['measured_tps']:>8.1f} | {st['tps_expected']:>8.1f} | {err:>+6.1f}%")
    print("-" * 88)
    print(f"Mean Absolute Percentage Error (MAPE): {sum(errs)/len(errs):.2f}%")


def cmd_matrix(chips: Dict[str, Any], model: Dict[str, Any], sort_key: str) -> None:
    rows = []
    for c in chips.values():
        res = simulate_strategies(c, model)
        st = {s["key"]: s for s in res["strategies"]}
        ar = st["w4a8_full_opt"]
        sp = st["spec3_m4_high"]
        acc = st.get("accel_npu_gpu")
        rows.append((res, ar, sp, acc))

    if sort_key == "ar":
        rows.sort(key=lambda r: (not r[0]["oom"], r[1]["tps_expected"]), reverse=True)
    elif sort_key == "spec3":
        rows.sort(key=lambda r: (not r[0]["oom"], r[2]["tps_expected"]), reverse=True)
    else:
        rows.sort(
            key=lambda r: (
                not r[0]["oom"],
                max(r[2]["tps_expected"], r[3]["tps_expected"] if r[3] else 0.0),
            ),
            reverse=True,
        )

    print(f"=== Edge Inference Matrix: {model['name']} (RSS ~{rows[0][0]['rss_mb']} MB) ===")
    print(
        f"{'Chip':<24} | {'BW(GB/s)':>8} | {'AR(L/E/U)':<17} | {'Spec3(E/U)':<13} | "
        f"{'NPU/GPU':>8} | {'TTFT(ms)':>8} | {'Status'}"
    )
    print("-" * 104)
    for res, ar, sp, acc in rows:
        ar_s = f"{ar['tps_lower']:.0f}/{ar['tps_expected']:.1f}/{ar['tps_upper']:.0f}"
        sp_s = f"{sp['tps_expected']:.1f}/{sp['tps_upper']:.0f}"
        ac_s = f"{acc['tps_expected']:.1f}" if acc else "-"
        st = "OOM" if res["oom"] else ar["bottleneck"]
        print(
            f"{res['chip']:<24} | {res['bw_eff_gbs']:>8.1f} | {ar_s:<17} | {sp_s:<13} | "
            f"{ac_s:>8} | {res['ttft_ms']:>8.0f} | {st}"
        )


def main() -> int:
    chips = {c["id"]: c for c in load_json(DB_DIR / "chips.json")["chips"]}
    models = {m["id"]: m for m in load_json(DB_DIR / "models.json")["models"]}

    p = argparse.ArgumentParser(description="Edge LLM Inference Hardware Simulator")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-chips", help="List all chips in database")
    sub.add_parser("list-models", help="List all models in database")
    sub.add_parser("calibrate", help="Verify simulator against real hardware anchors")

    pr = sub.add_parser("run", help="Simulate one chip x model across all strategies")
    pr.add_argument("--chip", required=True, choices=sorted(chips.keys()))
    pr.add_argument("--model", required=True, choices=sorted(models.keys()))
    pr.add_argument("--kv-len", type=int, default=None)
    pr.add_argument("--prefill", type=int, default=None)
    pr.add_argument("--json", action="store_true")

    pm = sub.add_parser("matrix", help="Compare all chips in DB on one model")
    pm.add_argument("--model", required=True, choices=sorted(models.keys()))
    pm.add_argument("--sort", choices=["best", "ar", "spec3"], default="best")

    pc = sub.add_parser("custom", help="Simulate arbitrary hardware/model JSON")
    pc.add_argument("--chip-json", required=True)
    pc.add_argument("--model", default="edge_v23_03b_dualffn")
    pc.add_argument("--model-json", default=None)

    args = p.parse_args()
    if args.cmd == "list-chips":
        for cid, c in chips.items():
            print(f"{cid:<24} | {c['vendor']:<10} | {c['mem_bw_eff_gbs']:>5.1f} GB/s | NPU {c['npu_tops_int8']:>5.1f}T | {c['name']}")
    elif args.cmd == "list-models":
        for mid, m in models.items():
            fp = model_footprint(m)
            print(f"{mid:<24} | {fp['active_params']/1e9:>4.2f}B | Q{m['weight_bits']} | RSS ~{fp['rss_mb']:>6.1f} MB | {m['name']}")
    elif args.cmd == "calibrate":
        cmd_calibrate(chips, models)
    elif args.cmd == "run":
        res = simulate_strategies(chips[args.chip], models[args.model], args.kv_len, args.prefill)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            print_run(res)
    elif args.cmd == "matrix":
        cmd_matrix(chips, models[args.model], args.sort)
    elif args.cmd == "custom":
        c = load_json(pathlib.Path(args.chip_json))
        m = load_json(pathlib.Path(args.model_json)) if args.model_json else models[args.model]
        print_run(simulate_strategies(c, m))
    return 0


if __name__ == "__main__":
    sys.exit(main())
