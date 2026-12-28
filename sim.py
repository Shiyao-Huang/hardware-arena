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
    "Cortex-A73":      {"smlal": 16.0, "sdot": 16.0, "i8mm": 16.0,  "fp32": 8.0,  "scalar_scale": 0.52},
    "Cortex-A76":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.42},
    "Cortex-A78":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.38},
    "Cortex-A78AE":    {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.38},
    "Cortex-A510":     {"smlal": 8.0,  "sdot": 16.0, "i8mm": 32.0,  "fp32": 4.0,  "scalar_scale": 0.72},
    "Cortex-A520":     {"smlal": 8.0,  "sdot": 16.0, "i8mm": 32.0,  "fp32": 4.0,  "scalar_scale": 0.68},
    "Cortex-A715":     {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 8.0,  "scalar_scale": 0.34},
    "Cortex-A720":     {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 8.0,  "scalar_scale": 0.32},
    "Cortex-A725":     {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 12.0, "scalar_scale": 0.28},
    "Cortex-X3":       {"smlal": 24.0, "sdot": 48.0, "i8mm": 96.0,  "fp32": 16.0, "scalar_scale": 0.25},
    "Cortex-X4":       {"smlal": 24.0, "sdot": 48.0, "i8mm": 96.0,  "fp32": 16.0, "scalar_scale": 0.22},
    "Cortex-X925":     {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 24.0, "scalar_scale": 0.18},
    "Neoverse-V3AE":   {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 24.0, "scalar_scale": 0.18},
    "Oryon":           {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 24.0, "scalar_scale": 0.15},
    "Apple-Firestorm": {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 16.0, "scalar_scale": 0.18},
    "Apple-Icestorm":  {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 8.0,  "scalar_scale": 0.40},
    "Apple-M4-P":      {"smlal": 32.0, "sdot": 64.0, "i8mm": 192.0, "fp32": 32.0, "scalar_scale": 0.12},
    "Apple-M4-E":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 16.0, "scalar_scale": 0.30},
    "Apple-M5-P":      {"smlal": 32.0, "sdot": 64.0, "i8mm": 224.0, "fp32": 32.0, "scalar_scale": 0.11},
    "Apple-M5-E":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 16.0, "scalar_scale": 0.27},
    "Apple-M6-P":      {"smlal": 32.0, "sdot": 64.0, "i8mm": 256.0, "fp32": 32.0, "scalar_scale": 0.10},
    "Apple-M6-E":      {"smlal": 16.0, "sdot": 32.0, "i8mm": 64.0,  "fp32": 16.0, "scalar_scale": 0.25},
    "x86-Gracemont":   {"smlal": 16.0, "sdot": 32.0, "i8mm": 32.0,  "fp32": 16.0, "scalar_scale": 0.30},
    "x86-Skymont":     {"smlal": 16.0, "sdot": 32.0, "i8mm": 48.0,  "fp32": 16.0, "scalar_scale": 0.22},
    "x86-Darkmont":    {"smlal": 16.0, "sdot": 32.0, "i8mm": 48.0,  "fp32": 16.0, "scalar_scale": 0.21},
    "x86-LionCove":    {"smlal": 24.0, "sdot": 48.0, "i8mm": 64.0,  "fp32": 24.0, "scalar_scale": 0.16},
    "x86-CougarCove":  {"smlal": 24.0, "sdot": 48.0, "i8mm": 64.0,  "fp32": 24.0, "scalar_scale": 0.15},
    "x86-Zen5":        {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 32.0, "scalar_scale": 0.14},
    "x86-Zen5c":       {"smlal": 32.0, "sdot": 64.0, "i8mm": 128.0, "fp32": 32.0, "scalar_scale": 0.16},
    "RISC-V-RV64":     {"smlal": 8.0,  "sdot": 16.0, "i8mm": 16.0,  "fp32": 8.0,  "scalar_scale": 0.75},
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

    arch = model.get("architecture", "dense_gqa")
    mlp_params = 3 * d * ff
    moe_active_ffn_bytes = 0.0
    extra_stored_bytes = 0.0

    if arch == "hybrid_gated_deltanet":
        interval = max(int(model.get("full_attention_interval", 4)), 1)
        L_full = L // interval
        L_lin = L - L_full

        nk = int(model.get("linear_num_key_heads", 16))
        nv = int(model.get("linear_num_value_heads", 16))
        kd = int(model.get("linear_key_head_dim", 128))
        vd = int(model.get("linear_value_head_dim", 128))
        conv_k = int(model.get("linear_conv_kernel_dim", 4))

        k_total = nk * kd
        v_total = nv * vd
        conv_dim = 2 * k_total + v_total

        # Full-attention layers (GQA + attn_output_gate doubles q_proj output dim)
        full_attn_params = d * (2 * nh * hd + 2 * nkv * hd) + (nh * hd) * d
        # GatedDeltaNet layers: in_proj_qkv + in_proj_z + in_proj_a/b + conv1d + out_proj
        lin_attn_params = d * (conv_dim + v_total + 2 * nv) + conv_dim * conv_k + v_total * d
        vis_params = float(model.get("vision_enc_params_m", 0.0)) * 1e6
        active_params = L_full * full_attn_params + L_lin * lin_attn_params + L * mlp_params
        total_params = active_params + vis_params

        # Text decode reads active_params only; stored RAM includes VLM vision encoder / MTP (W8)
        weights_bytes = active_params * bpw
        vis_bytes = vis_params * bytes_per_weight(8, model.get("group_size", 64))
        total_weights_bytes = weights_bytes + vis_bytes
        embed_bytes = vocab * d * bpw
        head_q4_bytes = embed_bytes
        head_1bit_bytes = vocab * (d / 8.0) + 512.0 * d * bpw

        # Only L_full layers scale KV cache with kv_len; L_lin layers hold fixed recurrent + conv state
        full_kv_bytes = L_full * kv * 2.0 * (nkv * hd) * 4.0
        recurrent_state_bytes = L_lin * (nv * kd * vd * 4.0)
        conv_state_bytes = L_lin * (conv_k * conv_dim * 2.0)
        kv_bytes = full_kv_bytes + recurrent_state_bytes + conv_state_bytes

    elif arch == "multimodal_ple":
        ple_cfg = model.get("ple_config") or {}
        interval = max(int(model.get("full_attention_interval", 5)), 1)
        L_global = int(ple_cfg.get("full_attention_layers", L // interval))
        L_sliding = max(0, L - L_global)
        ghd = int(model.get("global_head_dim", ple_cfg.get("global_head_dim", hd * 2)))
        sw = int(model.get("sliding_window", ple_cfg.get("sliding_window", 512)))
        n_kv_shared = int(model.get("num_kv_shared_layers", ple_cfg.get("num_kv_shared_layers", 0)))
        double_wide = bool(model.get("use_double_wide_mlp", False))

        ple_vocab = int(ple_cfg.get("vocab_size_per_layer_input", vocab))
        ple_dim = int(ple_cfg.get("hidden_size_per_layer_input", 256))
        vis_params = float(ple_cfg.get("vision_enc_params_m", 0.0)) * 1e6
        aud_params = float(ple_cfg.get("audio_enc_params_m", 0.0)) * 1e6

        sliding_attn_params = d * (nh * hd + 2 * nkv * hd) + (nh * hd) * d
        global_attn_params = d * (nh * ghd + 2 * nkv * ghd) + (nh * ghd) * d
        attn_total = L_sliding * sliding_attn_params + L_global * global_attn_params

        if double_wide and n_kv_shared > 0:
            mlp_total = (L - n_kv_shared) * (3 * d * ff) + n_kv_shared * (3 * d * (2 * ff))
        else:
            mlp_total = L * mlp_params

        # Per-layer PLE projection (gate/proj) is active per token; huge PLE table is lookup-only
        ple_proj_params = L * (2 * d * ple_dim)
        ple_table_params = L * ple_vocab * ple_dim

        active_params = attn_total + mlp_total + ple_proj_params
        total_params = active_params + ple_table_params + vis_params + aud_params

        # Active decode reads only active backbone; stored RAM holds PLE table (Q4) + multimodal encoders (W8)
        weights_bytes = active_params * bpw
        ple_table_bytes = ple_table_params * bpw
        enc_bytes = (vis_params + aud_params) * bytes_per_weight(8, model.get("group_size", 64))
        total_weights_bytes = weights_bytes + ple_table_bytes + enc_bytes
        embed_bytes = vocab * d * bpw
        head_q4_bytes = embed_bytes
        head_1bit_bytes = vocab * (d / 8.0) + 512.0 * d * bpw

        # Only non-KV-shared layers own KV cache; sliding layers cap at sliding_window
        L_kv_active = max(1, L - n_kv_shared)
        L_global_kv = max(1, round(L_kv_active * (L_global / max(L, 1))))
        L_sliding_kv = max(0, L_kv_active - L_global_kv)
        kv_global_bytes = L_global_kv * kv * 2.0 * (nkv * ghd) * 4.0
        kv_sliding_bytes = L_sliding_kv * min(kv, sw) * 2.0 * (nkv * hd) * 4.0
        kv_bytes = kv_global_bytes + kv_sliding_bytes

    elif arch == "sparse_moe_hybrid":
        interval = max(int(model.get("full_attention_interval", 4)), 1)
        L_full = L // interval
        L_lin = L - L_full

        nk = int(model.get("linear_num_key_heads", 16))
        nv = int(model.get("linear_num_value_heads", 32))
        kd = int(model.get("linear_key_head_dim", 128))
        vd = int(model.get("linear_value_head_dim", 128))
        conv_k = int(model.get("linear_conv_kernel_dim", 4))

        k_total = nk * kd
        v_total = nv * vd
        conv_dim = 2 * k_total + v_total

        full_attn_params = d * (2 * nh * hd + 2 * nkv * hd) + (nh * hd) * d
        lin_attn_params = d * (conv_dim + v_total + 2 * nv) + conv_dim * conv_k + v_total * d
        attn_total = L_full * full_attn_params + L_lin * lin_attn_params

        n_exp = int(model.get("num_experts", 256))
        n_act = int(model.get("num_experts_per_tok", 8))
        moe_ff = int(model.get("moe_intermediate_size", ff))
        shared_ff = int(model.get("shared_expert_intermediate_size", moe_ff))
        vis_params = float(model.get("vision_enc_params_m", 0.0)) * 1e6

        router_params = L * d * n_exp
        shared_ffn_params = L * (3 * d * shared_ff)
        routed_active_ffn_params = L * n_act * (3 * d * moe_ff)
        routed_total_ffn_params = L * n_exp * (3 * d * moe_ff)

        active_params = attn_total + router_params + shared_ffn_params + routed_active_ffn_params
        total_params = attn_total + router_params + shared_ffn_params + routed_total_ffn_params + vis_params

        weights_bytes = active_params * bpw
        moe_active_ffn_bytes = routed_active_ffn_params * bpw
        aux_stored_params = float(model.get("aux_stored_params_b", 0.0)) * 1e9
        total_weights_bytes = (
            (total_params - vis_params) * bpw
            + aux_stored_params * bpw
            + vis_params * bytes_per_weight(8, model.get("group_size", 64))
        )
        total_params += aux_stored_params
        embed_bytes = vocab * d * bpw
        head_q4_bytes = embed_bytes
        head_1bit_bytes = vocab * (d / 8.0) + 512.0 * d * bpw

        full_kv_bytes = L_full * kv * 2.0 * (nkv * hd) * 4.0
        recurrent_state_bytes = L_lin * (nv * kd * vd * 4.0)
        conv_state_bytes = L_lin * (conv_k * conv_dim * 2.0)
        kv_bytes = full_kv_bytes + recurrent_state_bytes + conv_state_bytes

    elif arch == "sparse_moe_gqa":
        # Sparse MoE with plain (sliding/global) GQA attention, e.g. Gemma 4 26B-A4B, MiniCPM5-15B-A2.5B.
        # Unlike sparse_moe_hybrid there are no linear-attention / DeltaNet layers.
        layer_types = model.get("layer_types") or ["full_attention"] * L
        ghd = int(model.get("global_head_dim", hd))
        nkv_global = int(model.get("num_global_kv_heads", nkv))
        k_eq_v_global = bool(model.get("global_k_eq_v", False))
        sw = int(model.get("sliding_window", 0) or 0)
        gate = 2.0 if model.get("attn_output_gate", False) else 1.0

        def _attn(kind: str) -> float:
            if kind == "sliding_attention":
                return d * (gate * nh * hd + 2 * nkv * hd) + (nh * hd) * d
            kv_mult = 1.0 if k_eq_v_global else 2.0
            return d * (gate * nh * ghd + kv_mult * nkv_global * ghd) + (nh * ghd) * d

        attn_total = sum(_attn(k) for k in layer_types)
        n_dense = int(model.get("first_k_dense_replace", 0))
        L_moe = L - n_dense
        dense_ff = int(model.get("dense_intermediate_size", ff))
        n_exp = int(model.get("num_experts", 0))
        n_act = int(model.get("num_experts_per_tok", 0))
        moe_ff = int(model.get("moe_intermediate_size", ff))
        shared_ff = int(model.get("shared_expert_intermediate_size", 0))
        vis_params = float(model.get("vision_enc_params_m", 0.0)) * 1e6

        router_params = L_moe * d * n_exp
        shared_ffn_params = L_moe * (3 * d * shared_ff)
        dense_ffn_params = n_dense * (3 * d * dense_ff)
        routed_active_ffn_params = L_moe * n_act * (3 * d * moe_ff)
        routed_total_ffn_params = L_moe * n_exp * (3 * d * moe_ff)

        active_params = attn_total + dense_ffn_params + router_params + shared_ffn_params + routed_active_ffn_params
        total_params = attn_total + dense_ffn_params + router_params + shared_ffn_params + routed_total_ffn_params + vis_params

        weights_bytes = active_params * bpw
        moe_active_ffn_bytes = routed_active_ffn_params * bpw
        total_weights_bytes = (total_params - vis_params) * bpw + vis_params * bytes_per_weight(8, model.get("group_size", 64))
        embed_bytes = vocab * d * bpw
        head_q4_bytes = embed_bytes
        head_1bit_bytes = vocab * (d / 8.0) + 512.0 * d * bpw

        kv_bytes = 0.0
        for kind in layer_types:
            if kind == "sliding_attention":
                kv_bytes += min(kv, sw) * 2.0 * (nkv * hd) * 4.0
            else:
                kv_mult = 1.0 if k_eq_v_global else 2.0
                kv_bytes += kv * kv_mult * (nkv_global * ghd) * 4.0

    else:
        attn_params = d * (nh * hd + 2 * nkv * hd) + (nh * hd) * d
        vis_params = float(model.get("vision_enc_params_m", 0.0)) * 1e6
        active_params = L * (attn_params + mlp_params)
        total_params = active_params + vis_params

        weights_bytes = active_params * bpw
        vis_bytes = vis_params * bytes_per_weight(8, model.get("group_size", 64))
        total_weights_bytes = weights_bytes + vis_bytes
        embed_bytes = vocab * d * bpw
        head_q4_bytes = embed_bytes
        head_1bit_bytes = vocab * (d / 8.0) + 512.0 * d * bpw
        kv_bytes = L * kv * 2.0 * (nkv * hd) * 4.0  # FP32 KV cache

    total_model_mb = (
        total_weights_bytes
        + embed_bytes * (1.0 if model.get("tied_embeddings", True) else 2.0)
        + head_1bit_bytes
        + kv_bytes
        + extra_stored_bytes
    ) / (1024.0 * 1024.0)
    rss_mb = total_model_mb + model.get("extra_ram_mb", 80.0)

    return {
        "active_params": float(active_params),
        "total_params": float(total_params),
        "weights_mb": weights_bytes / 1e6,
        "total_weights_mb": total_weights_bytes / 1e6,
        "moe_active_ffn_mb": moe_active_ffn_bytes / 1e6,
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
    arch = model.get("architecture", "dense_gqa")
    if arch in ("sparse_moe_hybrid", "sparse_moe_gqa"):
        eff_ff = (
            int(model.get("num_experts_per_tok", 8)) * int(model.get("moe_intermediate_size", ff))
            + int(model.get("shared_expert_intermediate_size", ff))
        )
    elif arch == "multimodal_ple" and model.get("use_double_wide_mlp", False):
        ple_cfg = model.get("ple_config") or {}
        n_double = int(model.get("num_kv_shared_layers", ple_cfg.get("num_kv_shared_layers", 0)))
        n_regular = max(0, L - n_double)
        eff_ff = (n_regular * ff + n_double * 2 * ff) / max(L, 1)
    else:
        eff_ff = ff
    nh = model["n_heads"]
    nkv = model["n_kv_heads"]
    # Calibrated scalar overhead anchored to RK3562 (28L, ff=3072, 4c A53 @ 2.016 GHz):
    # - uncached RoPE pow/cos/sin: ~2.1 ms/tok
    # - single-threaded SwiGLU expf: ~2.6 ms/tok (parallel 4c: ~0.7 ms/tok)
    # - OpenMP barriers + quantize: ~1.8 ms/tok
    layer_ratio = (L * (nh + nkv)) / (28.0 * 16.0)
    ff_ratio = (L * eff_ff) / (28.0 * 3072.0)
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
        peak_comp = max(comp["accel_tops"] * 500.0, comp["int8_gmac_s"]) if use_accel else comp["int8_gmac_s"]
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

    # For Sparse MoE M=4 speculative verification, 4 tokens activate a union of distinct
    # routed experts (~2.6x active routed FFN weight bytes, capped by total experts).
    moe_m4_mult = 1.0
    if model.get("architecture") in ("sparse_moe_hybrid", "sparse_moe_gqa") and fp.get("moe_active_ffn_mb", 0.0) > 0:
        n_exp = max(int(model.get("num_experts", 1)), 1)
        n_act = max(int(model.get("num_experts_per_tok", 1)), 1)
        moe_m4_mult = min(float(n_exp) / float(n_act), 2.6)
    spec_weights_mb = fp["weights_mb"] + (moe_m4_mult - 1.0) * fp.get("moe_active_ffn_mb", 0.0)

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
            bytes_mb=spec_weights_mb + fp["kv_mb"] + 2.5 * fp["head_1bit_mb"],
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
            bytes_mb=spec_weights_mb + fp["kv_mb"] + 3.2 * fp["head_1bit_mb"],
            mac_gmac=gmac_1tok * 4.0,
            tokens_per_step=3.2,
            bw_util=0.72 if not comp["has_sdot"] else 0.82,
            compute_util=m4_cmp_util,
            overhead_ms=2.6 * t_swiglu_mt_ms + 1.5 * t_sync_ms,
            lower_mult=0.78,
            upper_tokens=4.0,
        ),
    ]

    if comp["accel_tops"] >= 4.0 or accel_bw > bw_eff * 1.1:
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
    prefill_weight_mb = fp["weights_mb"] * math.ceil(ptoks / 4.0)
    if arch in ("sparse_moe_hybrid", "sparse_moe_gqa"):
        prefill_weight_mb = min(fp["total_weights_mb"], prefill_weight_mb)
    prefill_mem_ms = prefill_weight_mb / max(bw_eff * 0.72, 1e-6)
    prefill_cmp_ms = (prefill_mac / max(comp["int8_gmac_s"] * (m4_cmp_util * 0.58), 1e-6)) * 1000.0
    prefill_ms = max(prefill_mem_ms, prefill_cmp_ms) + ptoks * (t_swiglu_mt_ms * 0.8) + 2.0 * t_sync_ms

    audio_enc_ms = 0.0
    if model.get("audio_enc_gmac", 0.0) > 0:
        a_mem = model.get("audio_enc_mb", 67.0) / max(bw_eff * 0.65, 1e-6)
        a_cmp = (model["audio_enc_gmac"] / max(comp["int8_gmac_s"] * 0.38, 1e-6)) * 1000.0
        audio_enc_ms = max(a_mem, a_cmp)

    accel_strat = next((s for s in strategies if s["key"] == "accel_npu_gpu"), None)
    accel_upper_tps = accel_strat["tps_upper"] if accel_strat else strategies[2]["tps_upper"]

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
        "accel_upper_tps": accel_upper_tps,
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
    p.add_argument("--calibrate", action="store_true", help="Alias for the calibrate subcommand")
    sub = p.add_subparsers(dest="cmd", required=False)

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
    if args.calibrate:
        args.cmd = "calibrate"
    if not args.cmd:
        p.error("the following arguments are required: cmd (or --calibrate)")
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
