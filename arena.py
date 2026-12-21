#!/usr/bin/env python3
"""
XChips (xchips.org) benchmark engine:
- Unified Chip x Model x Acceleration Recipe leaderboard
- Strict separation of Lab-Verified / Vendor-Reported / Community-PR vs Sim Roofline baseline
- Optimization ladder per (chip, model) cell
- Pareto frontier & multi-chip compare data
- Physics-checked community benchmark submission
"""

from __future__ import annotations

import datetime
import json
import math
import os
import pathlib
import random
import re
import tempfile
import uuid
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import sim

ROOT = pathlib.Path(__file__).resolve().parent
DB_DIR = ROOT / "db"
SUBMISSIONS_PATH = DB_DIR / "arena_submissions.json"
VOTES_PATH = DB_DIR / "arena_votes.json"
_ACTIVE_MATCHES: Dict[str, Dict[str, Any]] = {}

BATTLE_PROMPTS = [
    {
        "id": "smart_home",
        "title": "智能家居语音控制（端侧离线）",
        "prompt": "帮我把客厅空调调到 24 度、关掉阳台主灯，再提醒我半小时后把烘干机里的衣服拿出来。",
        "response": "好的，已为你执行三项本地控制指令：1. 客厅空调已切换为制冷模式 24°C，风速自动；2. 阳台主灯已关闭；3. 已设置 30 分钟后本地语音倒计时提醒「取出烘干机衣物」。当前全程离线执行，未上传云端。",
    },
    {
        "id": "edge_code",
        "title": "嵌入式 C++ / NEON 代码排障",
        "prompt": "在 Cortex-A53 上手写 INT4×INT8 点积时，为什么 4 路展开反而比单行顺序读取慢？",
        "response": "Cortex-A53 的 L1D 缓存只有 32KB 且硬件预取器只擅长跟踪少量连续流。4 行并行交错读取会导致 4 条权重流互相挤出 L1D 缓存行并打断预取器节奏；改为单行顺序读取加 __builtin_prefetch 反而能吃满 DDR4 持续带宽，实测解码速度可提升 15%～20%。",
    },
    {
        "id": "robot_nav",
        "title": "具身机器人边缘决策摘要",
        "prompt": "前方 1.2 米检测到儿童玩具散落、左侧走廊畅通，请输出下一步避障动作与语音提示。",
        "response": "决策结果：触发低速绕行策略（线速度降至 0.25 m/s），向左平移 0.45 米沿走廊安全通道通过，并标记前方 1.2 米区域为临时障碍区。同步播报语音提示：「前方地面有玩具，正在为您绕行，请注意脚下安全。」",
    },
    {
        "id": "meeting_note",
        "title": "离线会议纪要提炼（隐私本地化）",
        "prompt": "把这段口述整理成 3 条可执行行动项：下周二前完成 RK3562 样机压测，供应链确认 50K 阶梯价，固件组把 TTFT 压到 500ms 以内。",
        "response": "已整理为 3 条可执行行动项：\n• [硬件测试] 下周二前完成 RK3562 样机连续 24 小时高温推理压测并输出日志。\n• [供应链] 向代理商核对 50K 年采量级的芯片与 LPDDR4X 阶梯报价及交期。\n• [固件优化] 启用 RoPE 查表与多线程预填充，将首字延迟 TTFT 稳定压至 500ms 以内。",
    },
]

TIER_PRIORITY = {
    "lab_verified": 4,
    "vendor_reported": 3,
    "vendor_repo": 3,
    "community_verified": 2,
    "community_pr": 1,
    "community_repo": 1,
    "sim_baseline": 0,
}

TIER_LABELS = {
    "lab_verified": "实机实测",
    "vendor_reported": "厂商实测",
    "vendor_repo": "厂商仓库",
    "community_verified": "社区实测",
    "community_pr": "社区提交",
    "community_repo": "社区仓库",
    "sim_baseline": "理论仿真",
}

VALID_LINK_KINDS = (
    "modelscope",
    "huggingface",
    "github",
    "benchmark",
    "docs",
    "paper",
    "modelers",
    "gitee",
)

VALID_MODEL_PARADIGMS = (
    "dense_gqa",
    "hybrid_deltanet",
    "multimodal_omni",
    "sparse_moe_hybrid",
)

VALID_QWEN35_NPU_STATUSES = (
    "verified_native",
    "cpu_gpu_only",
    "partial_constrained",
    "unsupported",
    "nda_unverified",
)

_LINK_KIND_DEFAULT_LABELS = {
    "modelscope": "ModelScope",
    "huggingface": "HuggingFace",
    "github": "GitHub",
    "benchmark": "Benchmark",
    "docs": "Docs",
    "paper": "Paper",
    "modelers": "Modelers",
    "gitee": "Gitee",
}


def _infer_link_kind(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    path_low = (parsed.path or "").lower()
    if "modelscope.cn" in host:
        return "modelscope"
    if "huggingface.co" in host or host == "hf.co" or host.endswith(".hf.co"):
        return "huggingface"
    if "github.com" in host or "githubusercontent.com" in host:
        if "benchmark" in path_low:
            return "benchmark"
        return "github"
    if "modelers.cn" in host:
        return "modelers"
    if "gitee.com" in host:
        return "gitee"
    if "arxiv.org" in host or "openreview.net" in host:
        return "paper"
    if "benchmark" in path_low or "performance" in path_low:
        return "benchmark"
    return "docs"


def _canonicalize_https_url(url: str) -> str:
    u = str(url or "").strip()
    if not u or any(ch.isspace() for ch in u):
        return ""
    try:
        parsed = urlparse(u)
    except ValueError:
        return ""
    if (parsed.scheme or "").lower() != "https":
        return ""
    if parsed.username or parsed.password:
        return ""
    host = (parsed.hostname or "").lower()
    if not host or host.startswith(".") or host.endswith(".") or ".." in host:
        return ""
    if "." not in host and host != "localhost":
        return ""
    try:
        port = parsed.port
    except ValueError:
        return ""
    if host == "modelscope.cn":
        host = "www.modelscope.cn"
    netloc = f"{host}:{port}" if (port is not None and port != 443) else host
    rebuilt = f"https://{netloc}{parsed.path or ''}"
    if parsed.params:
        rebuilt += f";{parsed.params}"
    if parsed.query:
        rebuilt += f"?{parsed.query}"
    if parsed.fragment:
        rebuilt += f"#{parsed.fragment}"
    return rebuilt


def normalize_links(raw_links: Any, fallback_url: str = "", default_label: str = "Source / Repo") -> List[Dict[str, str]]:
    """Normalize structured LinkRef items + optional fallback URL: https:// ONLY, canonicalize modelscope.cn, deduplicate by URL."""
    out: List[Dict[str, str]] = []
    seen = set()

    def _add(item: Any, fallback_lbl: str = "") -> None:
        if isinstance(item, str):
            raw_url = item.strip()
            kind = ""
            label = fallback_lbl
        elif isinstance(item, dict):
            raw_url = str(item.get("url") or "").strip()
            kind = str(item.get("kind") or "").strip().lower()
            label = str(item.get("label") or "").strip() or fallback_lbl
        else:
            return
        url = _canonicalize_https_url(raw_url)
        if not url or url in seen:
            return
        if kind not in VALID_LINK_KINDS:
            kind = _infer_link_kind(url)
        if not label:
            label = _LINK_KIND_DEFAULT_LABELS.get(kind, default_label)
        seen.add(url)
        out.append({"kind": kind, "label": label, "url": url})

    if isinstance(raw_links, list):
        for entry in raw_links:
            _add(entry)
    elif isinstance(raw_links, (dict, str)):
        _add(raw_links)

    fb = str(fallback_url or "").strip()
    if fb:
        _add(fb, fallback_lbl=default_label)

    return out


def _normalize_usage(raw_usage: Any) -> Dict[str, Any]:
    if not isinstance(raw_usage, dict) or not raw_usage:
        return {}
    u = dict(raw_usage)
    u["links"] = normalize_links(
        u.get("links"),
        fallback_url=str(u.get("sdk_repo") or ""),
        default_label="SDK Repo",
    )
    return u


def _normalize_model_brief(m: Dict[str, Any], submission_count: Optional[int] = None) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "id": m["id"],
        "name": m["name"],
        "short": m["name"].split(" (")[0],
        "n_layers": m["n_layers"],
        "d_model": m["d_model"],
        "weight_bits": m.get("weight_bits", 4),
        "paradigm": m.get("paradigm") or m.get("architecture") or "dense_gqa",
        "family": m.get("family", ""),
        "modalities": list(m.get("modalities") or ["text"]),
        "total_params_b": m.get("total_params_b"),
        "active_params_b": m.get("active_params_b"),
        "links": normalize_links(m.get("links")),
    }
    if submission_count is not None:
        out["submission_count"] = submission_count
    return out


def _normalize_submission_view(sub: Dict[str, Any]) -> Dict[str, Any]:
    item = dict(sub)
    links = normalize_links(item.get("links"), fallback_url=str(item.get("code_url") or ""), default_label="Source / Repo")
    item["links"] = links
    canon_code = _canonicalize_https_url(str(item.get("code_url") or ""))
    item["code_url"] = canon_code or (links[0]["url"] if links else "")
    item["chip_count"] = max(1, int(item.get("chip_count") or 1))
    if "bench_protocol" not in item:
        item["bench_protocol"] = None
    return item


def load_arena_db() -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    chips = sim.load_json(DB_DIR / "chips.json")["chips"]
    models = sim.load_json(DB_DIR / "models.json")["models"]
    if SUBMISSIONS_PATH.exists():
        subs = sim.load_json(SUBMISSIONS_PATH).get("submissions", [])
    else:
        subs = []
    return chips, models, subs


def _save_submissions(subs: List[Dict[str, Any]]) -> None:
    payload = {
        "schema_version": "2.0",
        "updated_at": datetime.date.today().isoformat(),
        "description": "XChips verified & community benchmark submissions (Chip x Model x Acceleration Recipe).",
        "submissions": subs,
    }
    fd, tmp_path = tempfile.mkstemp(prefix=".arena_subs_", suffix=".json", dir=str(SUBMISSIONS_PATH.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
        os.replace(tmp_path, SUBMISSIONS_PATH)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _load_votes() -> Dict[str, Any]:
    if VOTES_PATH.exists():
        try:
            return sim.load_json(VOTES_PATH)
        except Exception:
            pass
    return {"schema_version": "1.0", "updated_at": datetime.date.today().isoformat(), "votes": [], "elo_deltas": {}, "vote_counts": {}}


def _save_votes(vdata: Dict[str, Any]) -> None:
    vdata["updated_at"] = datetime.date.today().isoformat()
    fd, tmp_path = tempfile.mkstemp(prefix=".arena_votes_", suffix=".json", dir=str(VOTES_PATH.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(vdata, f, ensure_ascii=False, indent=2, allow_nan=False)
        os.replace(tmp_path, VOTES_PATH)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


def _compute_elo(decode_tps: float, tps_per_dollar: float, tier: str, chip_id: str, vdata: Dict[str, Any], oom: bool) -> Tuple[int, int, int]:
    """Compute Bradley-Terry / Elo ChipScore + 95% CI + vote count."""
    votes = int((vdata.get("vote_counts") or {}).get(chip_id, 0))
    if oom or decode_tps <= 0:
        return 700, 40, votes
    speed_term = 145.0 * math.log2(max(decode_tps, 1.0) / 10.0)
    # Strictly non-negative value bonus for budget high-value chips (tps_per_dollar > 1.0);
    # prevents undisclosed ($0) chips from outranking faster disclosed workstations.
    value_term = 24.0 * math.log2(tps_per_dollar) if tps_per_dollar > 1.0 else 0.0
    prior = max(780.0, min(1750.0, 1020.0 + speed_term + value_term))
    delta = float((vdata.get("elo_deltas") or {}).get(chip_id, 0.0))
    elo = int(round(prior + delta))
    base_ci = {
        "lab_verified": 14.0,
        "vendor_reported": 19.0,
        "vendor_repo": 20.0,
        "community_verified": 21.0,
        "community_pr": 22.0,
        "community_repo": 23.0,
    }.get(tier, 32.0)
    ci = max(6, int(round(base_ci / math.sqrt(1.0 + votes / 4.0))))
    return elo, ci, votes


def _sim_summary(chip: Dict[str, Any], model: Dict[str, Any]) -> Dict[str, Any]:
    res = sim.simulate_strategies(chip, model)
    by_key = {s["key"]: s for s in res["strategies"]}
    ar_opt = by_key.get("w4a8_full_opt", res["strategies"][0])
    spec3 = by_key.get("spec3_m4_high", ar_opt)
    accel = by_key.get("accel_npu_gpu")
    sim_ar_upper = round(float(ar_opt["tps_upper"]), 2)
    sim_accel_raw = res.get("accel_upper_tps")
    if sim_accel_raw is not None:
        sim_accel_upper = round(float(sim_accel_raw), 2)
    elif accel:
        sim_accel_upper = round(float(accel["tps_upper"]), 2)
    else:
        sim_accel_upper = sim_ar_upper
    return {
        "sim_ar_tps": round(float(ar_opt["tps_expected"]), 2),
        "sim_ar_upper_tps": sim_ar_upper,
        "sim_accel_upper_tps": sim_accel_upper,
        "sim_spec3_tps": round(float(spec3["tps_expected"]), 2),
        "bottleneck": ar_opt.get("bottleneck", "MEM_BW"),
        "ttft_ms": round(float(res["ttft_ms"]), 1),
        "prefill_ms": round(float(res["prefill_ms"]), 1),
        "rss_mb": round(float(res["rss_mb"]), 1),
        "oom": bool(res["oom"]),
        "strategies": res["strategies"],
    }


TIER_GROUP_CATEGORIES: Dict[str, set] = {
    "edge_silicon": {"edge_soc", "mcu_ipc", "npu_coprocessor", "mobile_soc"},
    "sbc_devkit": {"sbc", "edge_ai_box"},
    "minipc_workstation": {"desktop_unified", "x86_mini"},
}


def _chip_brief(chip: Dict[str, Any]) -> Dict[str, Any]:
    media = chip.get("media") or {}
    supply = chip.get("supply") or {}
    pkg = chip.get("packaging") or {}
    return {
        "id": chip["id"],
        "name": chip["name"],
        "vendor": chip.get("vendor", "Unknown"),
        "category": chip.get("category", "edge_soc"),
        "process_nm": chip.get("process_nm"),
        "price_usd": float(chip.get("price_usd") or 0.0),
        "price_basis": chip.get("price_basis") or ("undisclosed" if not chip.get("price_usd") else "soc_bare"),
        "price_status": chip.get("price_status") or ("undisclosed" if not chip.get("price_usd") else "vendor_bom_est"),
        "price_source_url": chip.get("price_source_url") or "",
        "price_source_label": chip.get("price_source_label") or "",
        "price_checked_at": chip.get("price_checked_at") or "",
        "price_note": chip.get("price_note") or "",
        "tdp_w": float(chip.get("tdp_w") or 0.0),
        "mem_bw_eff_gbs": float(chip.get("mem_bw_eff_gbs") or 0.0),
        "accel_bw_eff_gbs": float(chip.get("accel_bw_eff_gbs") or chip.get("mem_bw_eff_gbs") or 0.0),
        "bw_measured": bool(chip.get("bw_measured", False)),
        "ram_gb_default": float(chip.get("ram_gb_default") or 0.0),
        "npu_tops_int8": float(chip.get("npu_tops_int8") or 0.0),
        "official_url": chip.get("official_url", ""),
        "diagram_img": media.get("diagram_img", ""),
        "supply_status": supply.get("status", "MP"),
        "mp_date": supply.get("mp_date", ""),
        "package_type": pkg.get("package_type", ""),
        "memory_architecture": pkg.get("memory_architecture", ""),
        "usage": _normalize_usage(chip.get("usage")),
    }


def _index_submissions(subs: List[Dict[str, Any]]) -> Dict[Tuple[str, str], List[Dict[str, Any]]]:
    idx: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for s in subs:
        key = (s["chip_id"], s["model_id"])
        idx.setdefault(key, []).append(s)
    for k in idx:
        idx[k].sort(key=lambda x: (float(x.get("decode_tps", 0.0)), TIER_PRIORITY.get(x.get("verification_tier", ""), 0)), reverse=True)
    return idx


def get_overview() -> Dict[str, Any]:
    chips, models, subs = load_arena_db()
    verified_chips = {s["chip_id"] for s in subs}
    verified_cells = {(s["chip_id"], s["model_id"]) for s in subs}
    vendors = sorted({c.get("vendor", "Unknown") for c in chips})
    lab_count = sum(1 for s in subs if s.get("verification_tier") == "lab_verified")
    vendor_reported_count = sum(1 for s in subs if s.get("verification_tier") == "vendor_reported")
    vendor_repo_count = sum(1 for s in subs if s.get("verification_tier") == "vendor_repo")
    community_verified_count = sum(1 for s in subs if s.get("verification_tier") == "community_verified")
    community_pr_count = sum(1 for s in subs if s.get("verification_tier") == "community_pr")
    community_repo_count = sum(1 for s in subs if s.get("verification_tier") == "community_repo")
    vdata = _load_votes()
    top_sub = max(subs, key=lambda x: float(x.get("decode_tps", 0.0)), default=None)
    return {
        "stats": {
            "total_chips": len(chips),
            "total_models": len(models),
            "total_cells": len(chips) * len(models),
            "total_submissions": len(subs),
            "lab_verified_count": lab_count,
            "vendor_reported_count": vendor_reported_count,
            "vendor_repo_count": vendor_repo_count,
            "vendor_total_count": vendor_reported_count + vendor_repo_count,
            "community_verified_count": community_verified_count,
            "community_pr_count": community_pr_count,
            "community_repo_count": community_repo_count,
            "community_total_count": community_verified_count + community_pr_count + community_repo_count,
            "verified_chips_count": len(verified_chips),
            "verified_cells_count": len(verified_cells),
            "total_votes": len(vdata.get("votes", [])),
        },
        "vendors": vendors,
        "models": [
            _normalize_model_brief(m, submission_count=sum(1 for s in subs if s["model_id"] == m["id"]))
            for m in models
        ],
        "chips": [_chip_brief(c) for c in chips],
        "top_submission": _normalize_submission_view(top_sub) if top_sub else None,
        "recent_submissions": [_normalize_submission_view(s) for s in sorted(subs, key=lambda x: x.get("date", ""), reverse=True)[:8]],
    }


_ACCEL_ENGINE_KW = (
    "npu", "bpu", "gpu", "metal", "mlx", "cuda", "tensorrt", "trt",
    "vllm", "sglang", "mlc", "rknn", "rkllm", "ax-llm", "axera", "pulsar",
    "oellm", "fastflowlm", "xdna", "vulkan", "opencl", "sycl", "openvino",
    "neuropilot", "qnn", "hailo", "tpu", "cann", "ascend", "adla", "amlnn",
)


def _uses_accelerator(best_recipe: Dict[str, Any], cpu_fallback: bool) -> bool:
    if cpu_fallback:
        return False
    engine = (best_recipe.get("engine") or "").lower()
    techs = " ".join(best_recipe.get("techniques") or []).lower()
    hay = f"{engine} {techs}"
    if "geniex_llamacpp" in hay or "cpu only" in hay or "cpu decode" in hay:
        return False
    if "genie" in engine and "llamacpp" not in engine:
        return True
    return any(k in hay for k in _ACCEL_ENGINE_KW)


def _compute_open_driver_metrics(
    chip: Dict[str, Any],
    best_recipe: Dict[str, Any],
    tier: str,
    model_id: str = "",
) -> Tuple[int, str, bool]:
    """Compute transparent Open-Driver & Compiler Friction Score (0-100) and CPU-fallback flag."""
    engine = (best_recipe.get("engine") or "").lower()
    techs = " ".join(best_recipe.get("techniques") or []).lower()
    usage = chip.get("usage") or {}
    runtimes = " ".join(usage.get("supported_runtimes") or []).lower()
    gotchas = " ".join(usage.get("gotchas") or []).lower()
    npu_tops = float(chip.get("npu_tops_int8") or 0.0)
    q35_status = str(usage.get("qwen35_npu_status") or "").lower()
    is_q35 = str(model_id or "").startswith("qwen35_")
    has_non_cpu_accel = any(k in engine for k in ("npu", "bpu", "gpu", "vulkan", "metal", "cuda", "opencl", "axera", "adla", "xdna", "tensorrt", "vllm", "sglang"))

    # Detect explicit CPU fallback on chips advertising an NPU (>=2 TOPS)
    cpu_fallback = False
    if npu_tops >= 2.0:
        if any(k in engine for k in ("npu unsupported", "cpu full load", "cpu decode", "geniex_llamacpp", "cortex-a76", "cpu only")):
            cpu_fallback = True
        elif any(k in techs for k in ("cpu fallback", "geniex_llamacpp", "cpu decode", "cortex-a76", "cpu sdot")) and not has_non_cpu_accel:
            cpu_fallback = True
        elif tier != "sim_baseline" and (
            "hobot_llamacpp" in engine
            or (("llama.cpp" in engine or "mnn" in engine) and ("cpu" in engine or "sdot" in techs) and not has_non_cpu_accel)
        ):
            cpu_fallback = True
        elif tier == "sim_baseline":
            if any(
                phrase in gotchas
                for phrase in (
                    "does not support llm",
                    "does not accelerate autoregressive llm",
                    "no llm",
                    "cpu fallback only",
                    "llm decode runs on",
                    "does not run on bpu",
                )
            ):
                cpu_fallback = True
            elif is_q35 and (
                "qwen3.5 falls back to cpu" in gotchas
                or "no public qwen3.5" in gotchas
                or q35_status in ("cpu_gpu_only", "unsupported")
            ):
                cpu_fallback = True
            elif not is_q35 and "falls back to cpu" in gotchas and "qwen3.5 falls back to cpu" not in gotchas:
                cpu_fallback = True

    combined = f"{engine} {runtimes}"
    if any(k in engine for k in ("llama.cpp", "custom c++ neon", "mlc-llm", "mlx", "opennpu", "executorch", "vulkan", "metal", "cuda", "mnn", "vllm", "sglang", "tensorrt", "fastflowlm")):
        score, label = 90, "Open Runtime"
    elif any(k in combined for k in ("tpu-mlir", "llm-tpu", "rknn3", "oellm", "hobot_llamacpp", "iree", "openvino")):
        score, label = 68, "Hybrid SDK"
    elif any(k in combined for k in ("rknn", "ax-llm", "pulsar", "neuropilot", "allwinner", "hailo", "qnn", "cix")):
        score, label = 45, "Closed Compiler"
    else:
        score, label = 60, "Standard"

    if cpu_fallback:
        score = max(15, score - 20)
        label = "CPU Fallback"

    return score, label, cpu_fallback


def _build_entry(chip: Dict[str, Any], model: Dict[str, Any], cell_subs: List[Dict[str, Any]], vdata: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    s_info = _sim_summary(chip, model)
    price = float(chip.get("price_usd") or 0.0)
    tdp = float(chip.get("tdp_w") or 0.0)
    if vdata is None:
        vdata = _load_votes()

    if cell_subs:
        best = cell_subs[0]
        chip_count = max(1, int(best.get("chip_count") or 1))
        decode_tps = round(float(best["decode_tps"]), 2)
        tier = best.get("verification_tier", "community_pr")
        ttft_ms = round(float(best["ttft_ms"]), 1) if best.get("ttft_ms") is not None else s_info["ttft_ms"]
        rss_mb = round(float(best["rss_mb"]), 1) if best.get("rss_mb") is not None else s_info["rss_mb"]
        power_w = float(best.get("power_w") or (tdp * chip_count) or 1.0)
        best_links = normalize_links(best.get("links"), fallback_url=str(best.get("code_url") or ""), default_label="Source / Repo")
        best_code_url = _canonicalize_https_url(str(best.get("code_url") or "")) or (best_links[0]["url"] if best_links else "")
        best_recipe = {
            "id": best["id"],
            "engine": best.get("engine", ""),
            "quant": best.get("quant", ""),
            "techniques": best.get("techniques", []),
            "author": best.get("author", ""),
            "model_reported": best.get("model_reported", model["name"]),
            "parity": best.get("parity", ""),
            "date": best.get("date", ""),
            "repro_cmd": best.get("repro_cmd", ""),
            "code_url": best_code_url,
            "links": best_links,
            "bench_protocol": best.get("bench_protocol") or None,
            "chip_count": chip_count,
        }
        oom = False
    else:
        chip_count = 1
        decode_tps = 0.0 if s_info["oom"] else s_info["sim_ar_tps"]
        tier = "sim_baseline"
        ttft_ms = s_info["ttft_ms"]
        rss_mb = s_info["rss_mb"]
        power_w = tdp or 1.0
        best_recipe = {
            "id": f"sim_{chip['id']}_{model['id']}",
            "engine": "Roofline Sim (W4xA8 AR 理论基线)",
            "quant": f"W{model.get('weight_bits', 4)}A8_b{model.get('group_size', 64)}",
            "techniques": ["待实测悬赏", s_info["bottleneck"]],
            "author": "edge-infer-sim (MAPE 2.0%)",
            "model_reported": model["name"],
            "parity": "Analytical Baseline",
            "date": "2026-12-16",
            "repro_cmd": f"python3 sim.py run --chip {chip['id']} --model {model['id']}",
            "code_url": "",
            "links": [],
            "bench_protocol": None,
            "chip_count": 1,
        }
        oom = s_info["oom"]

    eff_ram_gb = round(float(chip.get("ram_gb_default") or 0.0) * chip_count, 2)
    eff_oom = (float(s_info["rss_mb"]) > (eff_ram_gb * 1024.0 * 0.85)) if eff_ram_gb > 0 else bool(s_info["oom"])
    oom = eff_oom
    if oom and not cell_subs:
        decode_tps = 0.0
    bottleneck = s_info["bottleneck"]
    if not oom and bottleneck == "OOM":
        bottleneck = "MEMORY (Multi-Chip)" if chip_count > 1 else "MEMORY"

    eff_price = round(price * chip_count, 2) if price > 0 else 0.0
    tps_per_dollar = round(decode_tps / eff_price, 3) if eff_price > 0 and decode_tps > 0 and not oom else 0.0
    tps_per_watt = round(decode_tps / power_w, 3) if power_w > 0 and decode_tps > 0 and not oom else 0.0
    sim_ratio = round(decode_tps / s_info["sim_ar_tps"], 2) if s_info["sim_ar_tps"] > 0 and decode_tps > 0 and not oom else 0.0
    open_driver_score, open_driver_label, cpu_fallback = _compute_open_driver_metrics(chip, best_recipe, tier, model["id"])
    sim_accel_upper = float(s_info.get("sim_accel_upper_tps") or s_info["sim_ar_upper_tps"])
    use_accel_ceil = _uses_accelerator(best_recipe, cpu_fallback)
    base_upper = max(s_info["sim_ar_upper_tps"], sim_accel_upper) if use_accel_ceil else s_info["sim_ar_upper_tps"]
    eff_upper = round(base_upper * chip_count, 2)
    dram_bw_util_pct = round((decode_tps / eff_upper) * 100.0, 1) if eff_upper > 0 and decode_tps > 0 and not oom else 0.0
    elo_score, elo_ci, votes = _compute_elo(decode_tps, tps_per_dollar, tier, chip["id"], vdata, oom)

    return {
        "chip_id": chip["id"],
        "model_id": model["id"],
        "model_name": model["name"],
        "chip": _chip_brief(chip),
        "chip_count": chip_count,
        "effective_price_usd": eff_price,
        "effective_ram_gb": eff_ram_gb,
        "verification_tier": tier,
        "tier_label": TIER_LABELS.get(tier, tier),
        "arena_elo": elo_score,
        "elo_ci": elo_ci,
        "votes": votes,
        "decode_tps": decode_tps,
        "sim_ar_tps": s_info["sim_ar_tps"],
        "sim_spec3_tps": s_info["sim_spec3_tps"],
        "roofline_upper_tps": eff_upper,
        "dram_bw_util_pct": dram_bw_util_pct,
        "open_driver_score": open_driver_score,
        "open_driver_label": open_driver_label,
        "cpu_fallback": cpu_fallback,
        "sim_ratio": sim_ratio,
        "bottleneck": bottleneck,
        "ttft_ms": ttft_ms,
        "rss_mb": rss_mb,
        "oom": oom,
        "power_w": round(power_w, 2),
        "tps_per_dollar": tps_per_dollar,
        "tps_per_watt": tps_per_watt,
        "recipe_count": len(cell_subs),
        "best_recipe": best_recipe,
    }


def _compute_pareto_keys(entries: List[Dict[str, Any]]) -> List[str]:
    """Compute single-chip Pareto frontier keys ('chip_id::model_id') of (min price_usd, max decode_tps); excludes multi-chip cascades."""
    valid = [
        e for e in entries
        if not e["oom"]
        and e["decode_tps"] > 0
        and int(e.get("chip_count") or 1) == 1
        and float(e.get("effective_price_usd") or e["chip"]["price_usd"] or 0.0) > 0
    ]
    valid.sort(key=lambda e: (float(e.get("effective_price_usd") or e["chip"]["price_usd"]), -e["decode_tps"]))
    frontier: List[str] = []
    max_tps = -1.0
    for e in valid:
        if e["decode_tps"] > max_tps:
            frontier.append(f"{e['chip_id']}::{e['model_id']}")
            max_tps = e["decode_tps"]
    return frontier


def _compute_pareto_ids(entries: List[Dict[str, Any]]) -> List[str]:
    """Compute deduplicated single-chip Pareto frontier chip IDs."""
    return list(dict.fromkeys(k.split("::", 1)[0] for k in _compute_pareto_keys(entries)))


_SPEC_RE = re.compile(r"\b(spec\d*|mtp\d*|speculative|draft)\b", re.IGNORECASE)


def _is_speculative_sub(sub: Dict[str, Any]) -> bool:
    bp = sub.get("bench_protocol") or {}
    if isinstance(bp, dict) and bp.get("speculative"):
        return True
    hay = " ".join([
        str(sub.get("engine") or ""),
        str(sub.get("quant") or ""),
        " ".join(str(x) for x in (sub.get("techniques") or [])),
    ])
    return bool(_SPEC_RE.search(hay))


def get_leaderboard(
    model_id: str = "qwen25_15b",
    category: str = "overall",
    vendor: str = "",
    verified_only: bool = False,
    pure_ar_only: bool = False,
    supply_status: str = "",
    max_price: Optional[float] = None,
    max_tdp: Optional[float] = None,
    query: str = "",
    sort_by: str = "arena_elo",
) -> Dict[str, Any]:
    chips, models, subs = load_arena_db()
    vdata = _load_votes()
    chip_map = {c["id"]: c for c in chips}
    model_map = {m["id"]: m for m in models}
    sub_idx = _index_submissions(subs)

    entries: List[Dict[str, Any]] = []

    if model_id == "verified_all":
        # Show every verified/submitted (chip, model) cell across the entire arena
        for (cid, mid), cell_subs in sub_idx.items():
            if cid in chip_map and mid in model_map:
                eff_subs = [s for s in cell_subs if not _is_speculative_sub(s)] if pure_ar_only else cell_subs
                if pure_ar_only and not eff_subs:
                    continue
                entries.append(_build_entry(chip_map[cid], model_map[mid], eff_subs, vdata))
    else:
        target_model = model_map.get(model_id, models[0])
        for chip in chips:
            cell_subs = sub_idx.get((chip["id"], target_model["id"]), [])
            eff_subs = [s for s in cell_subs if not _is_speculative_sub(s)] if pure_ar_only else cell_subs
            entries.append(_build_entry(chip, target_model, eff_subs, vdata))

    # Filters
    q_low = (query or "").strip().lower()
    filtered: List[Dict[str, Any]] = []
    for e in entries:
        c = e["chip"]
        eff_p = float(e.get("effective_price_usd") or c["price_usd"] or 0.0)
        if category in ("ultra_budget", "budget_10") and not (0 < eff_p <= 10.0):
            continue
        if category in ("low_power", "low_power_5w") and not (c["tdp_w"] > 0 and 0 < e["power_w"] <= 5.0):
            continue
        if category == "mp_ready" and c["supply_status"] != "MP":
            continue
        if category in TIER_GROUP_CATEGORIES and c.get("category") not in TIER_GROUP_CATEGORIES[category]:
            continue
        if verified_only and e["verification_tier"] == "sim_baseline":
            continue
        if vendor and c["vendor"].lower() != vendor.lower():
            continue
        if supply_status and c["supply_status"].lower() != supply_status.lower():
            continue
        if max_price is not None and (eff_p <= 0 or eff_p > max_price):
            continue
        if max_tdp is not None and (c["tdp_w"] > max_tdp or (e["chip_count"] > 1 and e["power_w"] > max_tdp)):
            continue
        if q_low:
            hay = " ".join([
                c["id"],
                c["name"],
                c["vendor"],
                e["model_name"],
                e["best_recipe"].get("engine", ""),
                e["best_recipe"].get("quant", ""),
                e["best_recipe"].get("author", ""),
                " ".join(e["best_recipe"].get("techniques", [])),
            ]).lower()
            if q_low not in hay:
                continue
        filtered.append(e)

    # Sort
    if sort_by == "arena_elo":
        filtered.sort(key=lambda e: (not e["oom"], e["arena_elo"], e["decode_tps"]), reverse=True)
    elif sort_by == "open_driver_score":
        filtered.sort(key=lambda e: (not e["oom"], e["open_driver_score"], e["decode_tps"]), reverse=True)
    elif sort_by == "dram_bw_util_pct":
        filtered.sort(key=lambda e: (not e["oom"], e["dram_bw_util_pct"], e["decode_tps"]), reverse=True)
    elif sort_by == "tps_per_dollar":
        filtered.sort(key=lambda e: (not e["oom"], e["tps_per_dollar"], e["decode_tps"]), reverse=True)
    elif sort_by == "tps_per_watt":
        filtered.sort(key=lambda e: (not e["oom"], e["tps_per_watt"], e["decode_tps"]), reverse=True)
    elif sort_by == "ttft_ms":
        filtered.sort(key=lambda e: (e["oom"], e["ttft_ms"] if not e["oom"] else 1e9))
    elif sort_by == "price_usd":
        filtered.sort(key=lambda e: (e["oom"], e["effective_price_usd"] if e["effective_price_usd"] > 0 else 1e9, -e["decode_tps"]))
    elif sort_by == "verified_first":
        filtered.sort(key=lambda e: (TIER_PRIORITY.get(e["verification_tier"], 0), not e["oom"], e["decode_tps"]), reverse=True)
    elif sort_by == "decode_tps":
        filtered.sort(key=lambda e: (not e["oom"], e["decode_tps"], TIER_PRIORITY.get(e["verification_tier"], 0)), reverse=True)
    else:
        filtered.sort(key=lambda e: (not e["oom"], e["arena_elo"], e["decode_tps"]), reverse=True)

    for idx, e in enumerate(filtered, start=1):
        e["rank"] = idx

    pareto_keys = _compute_pareto_keys(filtered)
    pareto_key_set = set(pareto_keys)
    pareto_ids = list(dict.fromkeys(k.split("::", 1)[0] for k in pareto_keys))
    for e in filtered:
        e["is_pareto"] = (int(e.get("chip_count") or 1) == 1) and (f"{e['chip_id']}::{e['model_id']}" in pareto_key_set)

    return {
        "model_id": model_id,
        "count": len(filtered),
        "verified_count": sum(1 for e in filtered if e["verification_tier"] != "sim_baseline"),
        "pareto_chip_ids": pareto_ids,
        "entries": filtered,
    }


def get_cell_detail(chip_id: str, model_id: str) -> Dict[str, Any]:
    chips, models, subs = load_arena_db()
    chip = next((c for c in chips if c["id"] == chip_id), None)
    model = next((m for m in models if m["id"] == model_id), None)
    if not chip or not model:
        return {"error": "chip_or_model_not_found"}

    cell_subs = [_normalize_submission_view(s) for s in subs if s["chip_id"] == chip_id and s["model_id"] == model_id]
    cell_subs.sort(key=lambda x: float(x.get("decode_tps", 0.0)), reverse=True)
    s_info = _sim_summary(chip, model)

    # Optimization ladder ascending for progression chart (naive -> best)
    ladder = [dict(s) for s in sorted(cell_subs, key=lambda x: float(x.get("decode_tps", 0.0)))]
    baseline_tps = float(ladder[0]["decode_tps"]) if ladder else s_info["sim_ar_tps"]
    for item in ladder:
        item["speedup_vs_base"] = round(float(item["decode_tps"]) / baseline_tps, 2) if baseline_tps > 0 else 1.0

    norm_usage = _normalize_usage(chip.get("usage"))
    model_view = dict(model)
    model_view["paradigm"] = model.get("paradigm") or model.get("architecture") or "dense_gqa"
    model_view["family"] = model.get("family", "")
    model_view["modalities"] = list(model.get("modalities") or ["text"])
    model_view["links"] = normalize_links(model.get("links"))

    return {
        "chip": _chip_brief(chip),
        "chip_full": {
            "cpu_clusters": chip.get("cpu_clusters", []),
            "isa": chip.get("isa", {}),
            "mem_type": chip.get("mem_type", ""),
            "mem_bus_bits": chip.get("mem_bus_bits"),
            "mem_bw_peak_gbs": chip.get("mem_bw_peak_gbs"),
            "notes": chip.get("notes", ""),
            "supply": chip.get("supply", {}),
            "packaging": chip.get("packaging", {}),
            "usage": norm_usage,
        },
        "usage": norm_usage,
        "model": model_view,
        "sim_breakdown": s_info,
        "recipes": cell_subs,
        "ladder": ladder,
    }


def get_matrix(max_price: Optional[float] = None, vendor: str = "", verified_only: bool = False) -> Dict[str, Any]:
    chips, models, subs = load_arena_db()
    sub_idx = _index_submissions(subs)
    verified_chip_ids = {s["chip_id"] for s in subs}

    rows = []
    for chip in chips:
        price = float(chip.get("price_usd") or 0.0)
        if max_price is not None and price > max_price:
            continue
        if vendor and chip.get("vendor", "").lower() != vendor.lower():
            continue
        if verified_only and chip["id"] not in verified_chip_ids:
            continue

        cells = []
        best_tps = 0.0
        verified_n = 0
        for model in models:
            c_subs = sub_idx.get((chip["id"], model["id"]), [])
            s_info = _sim_summary(chip, model)
            if c_subs:
                cc = max(1, int(c_subs[0].get("chip_count") or 1))
                eff_ram_gb = round(float(chip.get("ram_gb_default") or 0.0) * cc, 2)
                oom = (float(s_info["rss_mb"]) > (eff_ram_gb * 1024.0 * 0.85)) if eff_ram_gb > 0 else bool(s_info["oom"])
                tps = 0.0 if oom else round(float(c_subs[0]["decode_tps"]), 1)
                tier = c_subs[0].get("verification_tier", "community_pr")
                verified_n += 1
            else:
                tps = 0.0 if s_info["oom"] else round(s_info["sim_ar_tps"], 1)
                tier = "sim_baseline"
                oom = s_info["oom"]
            best_tps = max(best_tps, tps)
            cells.append({
                "model_id": model["id"],
                "decode_tps": tps,
                "oom": oom,
                "verification_tier": tier,
                "recipe_count": len(c_subs),
            })

        rows.append({
            "chip": _chip_brief(chip),
            "verified_cells": verified_n,
            "max_tps": best_tps,
            "cells": cells,
        })

    rows.sort(key=lambda r: (r["verified_cells"] > 0, r["chip"]["price_usd"]), reverse=False)
    # Put verified chips on top, then sorted by price ascending
    rows.sort(key=lambda r: (0 if r["verified_cells"] > 0 else 1, r["chip"]["price_usd"]))

    return {
        "models": [_normalize_model_brief(m) for m in models],
        "rows": rows,
    }


def get_compare(chip_ids: List[str]) -> Dict[str, Any]:
    chips, models, subs = load_arena_db()
    chip_map = {c["id"]: c for c in chips}
    sub_idx = _index_submissions(subs)

    selected = [chip_map[cid] for cid in chip_ids if cid in chip_map][:4]
    if not selected:
        selected = [chip_map[cid] for cid in ["rk3562", "rk3576", "rdk_s100", "cix_p1"] if cid in chip_map]

    series = []
    vdata = _load_votes()
    for chip in selected:
        per_model = {}
        tps_vals = []
        for model in models:
            c_subs = sub_idx.get((chip["id"], model["id"]), [])
            e = _build_entry(chip, model, c_subs, vdata)
            per_model[model["id"]] = {
                "decode_tps": e["decode_tps"],
                "verification_tier": e["verification_tier"],
                "oom": e["oom"],
                "ttft_ms": e["ttft_ms"],
                "tps_per_dollar": e["tps_per_dollar"],
            }
            if not e["oom"] and e["decode_tps"] > 0:
                tps_vals.append(e["decode_tps"])

        ref_e = per_model.get("qwen25_15b", {})
        ref_tps = ref_e.get("decode_tps") or (sum(tps_vals) / len(tps_vals) if tps_vals else 0.0)
        price = float(chip.get("price_usd") or 10.0)
        tdp = float(chip.get("tdp_w") or 5.0)
        bw = float(chip.get("mem_bw_eff_gbs") or 5.0)
        sup_status = (chip.get("supply") or {}).get("status", "MP")
        sup_score = 95 if sup_status == "MP" else (60 if sup_status == "ES_Sample" else 30)

        series.append({
            "chip": _chip_brief(chip),
            "per_model": per_model,
            "radar": {
                "speed": min(100, round(ref_tps * 2.2, 1)),
                "value": min(100, round((ref_tps / max(price, 1.0)) * 35.0, 1)),
                "efficiency": min(100, round((ref_tps / max(tdp, 0.5)) * 18.0, 1)),
                "bandwidth": min(100, round((bw / 100.0) * 100.0, 1)),
                "maturity": sup_score,
            },
        })

    return {
        "models": [{"id": m["id"], "name": m["name"].split(" (")[0]} for m in models],
        "series": series,
    }


def submit_recipe(payload: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
    chips, models, subs = load_arena_db()
    chip_map = {c["id"]: c for c in chips}
    model_map = {m["id"]: m for m in models}

    chip_id = str(payload.get("chip_id", "")).strip()
    model_id = str(payload.get("model_id", "")).strip()
    engine = str(payload.get("engine", "")).strip()
    quant = str(payload.get("quant", "")).strip() or "Q4"
    author = str(payload.get("author", "")).strip()
    repro_cmd = str(payload.get("repro_cmd", "")).strip()

    if chip_id not in chip_map:
        return 400, {"error": f"Unknown chip_id: {chip_id}"}
    if model_id not in model_map:
        return 400, {"error": f"Unknown model_id: {model_id}"}
    if not engine or not author:
        return 400, {"error": "engine and author are required"}

    raw_tps = payload.get("decode_tps", 0)
    if isinstance(raw_tps, bool):
        return 400, {"error": "decode_tps must be a finite positive number"}
    try:
        decode_tps = float(raw_tps)
    except (TypeError, ValueError):
        return 400, {"error": "decode_tps must be a finite positive number"}
    if not math.isfinite(decode_tps) or decode_tps <= 0 or decode_tps > 5000:
        return 400, {"error": "decode_tps must be a finite number between 0 and 5000"}

    ttft_ms = None
    if payload.get("ttft_ms") not in (None, ""):
        raw_ttft = payload["ttft_ms"]
        if isinstance(raw_ttft, bool):
            return 400, {"error": "ttft_ms must be a finite non-negative number"}
        try:
            f_ttft = float(raw_ttft)
        except (TypeError, ValueError):
            return 400, {"error": "ttft_ms must be numeric"}
        if not math.isfinite(f_ttft) or f_ttft < 0:
            return 400, {"error": "ttft_ms must be a finite non-negative number"}
        ttft_ms = round(f_ttft, 1)

    rss_mb = None
    if payload.get("rss_mb") not in (None, ""):
        raw_rss = payload["rss_mb"]
        if isinstance(raw_rss, bool):
            return 400, {"error": "rss_mb must be a finite positive number"}
        try:
            f_rss = float(raw_rss)
        except (TypeError, ValueError):
            return 400, {"error": "rss_mb must be numeric"}
        if not math.isfinite(f_rss) or f_rss <= 0:
            return 400, {"error": "rss_mb must be a finite positive number"}
        rss_mb = round(f_rss, 1)

    raw_techs = payload.get("techniques", [])
    if isinstance(raw_techs, str):
        techniques = [t.strip() for t in raw_techs.split(",") if t.strip()]
    elif isinstance(raw_techs, list):
        techniques = [str(t).strip() for t in raw_techs if str(t).strip()]
    else:
        techniques = []

    # Physics sanity check against calibrated Roofline simulator
    chip = chip_map[chip_id]
    model = model_map[model_id]
    if "chip_count" in payload and payload["chip_count"] not in (None, ""):
        raw_cc = payload["chip_count"]
        if isinstance(raw_cc, bool):
            return 400, {"error": "chip_count must be a positive integer"}
        try:
            if isinstance(raw_cc, float) and not raw_cc.is_integer():
                raise ValueError("non-integer chip_count")
            chip_count = int(raw_cc)
        except (TypeError, ValueError):
            return 400, {"error": "chip_count must be a positive integer"}
    else:
        chip_count = 1
    if chip_count < 1 or chip_count > 64:
        return 400, {"error": "chip_count must be between 1 and 64"}

    power_w_val: Optional[float] = None
    if payload.get("power_w") not in (None, ""):
        raw_pw = payload["power_w"]
        if isinstance(raw_pw, bool):
            return 400, {"error": "power_w must be a finite positive number"}
        try:
            f_pw = float(raw_pw)
        except (TypeError, ValueError):
            return 400, {"error": "power_w must be numeric"}
        if not math.isfinite(f_pw) or f_pw <= 0:
            return 400, {"error": "power_w must be a finite positive number"}
        power_w_val = round(f_pw, 2)

    raw_links_input: List[Any] = []
    if isinstance(payload.get("links"), list):
        raw_links_input.extend(payload["links"])
    elif isinstance(payload.get("links"), dict):
        raw_links_input.append(payload["links"])
    code_url_in = str(payload.get("code_url") or "").strip()
    modelscope_url_in = str(payload.get("modelscope_url") or "").strip()
    benchmark_url_in = str(payload.get("benchmark_url") or "").strip()
    if code_url_in:
        raw_links_input.append({"url": code_url_in, "label": "Code / Repo"})
    if modelscope_url_in:
        raw_links_input.append({"url": modelscope_url_in, "label": "ModelScope / Weights"})
    if benchmark_url_in:
        raw_links_input.append({"kind": "benchmark", "url": benchmark_url_in, "label": "Official Benchmark"})
    norm_links = normalize_links(raw_links_input, fallback_url=code_url_in, default_label="Source / Repo")
    if not norm_links:
        return 400, {"error": "At least one valid https:// link is required"}
    primary_code_url = _canonicalize_https_url(code_url_in) or norm_links[0]["url"]

    s_info = _sim_summary(chip, model)
    eff_ram_gb = round(float(chip.get("ram_gb_default") or 0.0) * chip_count, 2)
    if eff_ram_gb > 0 and float(s_info["rss_mb"]) > (eff_ram_gb * 1024.0 * 0.85):
        return 400, {
            "error": f"Model RSS ({s_info['rss_mb']} MB) exceeds effective RAM capacity ({eff_ram_gb} GB * 85% usable cap)"
        }
    roofline_upper = round(max(s_info["sim_ar_upper_tps"], s_info.get("sim_accel_upper_tps", 0.0), 1.0) * chip_count, 2)
    has_spec = any("spec" in t.lower() or "draft" in t.lower() or "mtp" in t.lower() for t in techniques + [engine])
    ratio = round(decode_tps / roofline_upper, 2)
    sanity_warning = ""
    if ratio > 2.5 and not has_spec:
        sanity_warning = f"Declared {decode_tps} tok/s is {ratio}x the single-token Roofline ceiling ({roofline_upper} tok/s); marked for reproduction audit."

    raw_bp = payload.get("bench_protocol")
    bench_protocol: Optional[Dict[str, Any]] = None
    if isinstance(raw_bp, str) and raw_bp.strip():
        try:
            parsed_bp = json.loads(raw_bp)
            if isinstance(parsed_bp, dict):
                raw_bp = parsed_bp
        except Exception:
            raw_bp = None
    if isinstance(raw_bp, dict) and raw_bp:
        bench_protocol = {k: v for k, v in raw_bp.items() if v not in (None, "")}

    new_sub = {
        "id": f"sub_{chip_id}_{model_id}_{uuid.uuid4().hex[:6]}",
        "chip_id": chip_id,
        "model_id": model_id,
        "model_reported": str(payload.get("model_reported") or model["name"]).strip(),
        "verification_tier": "community_pr",
        "engine": engine,
        "quant": quant,
        "techniques": techniques or ["Community Acceleration"],
        "decode_tps": round(decode_tps, 2),
        "ttft_ms": ttft_ms,
        "rss_mb": rss_mb,
        "power_w": power_w_val if power_w_val is not None else round(float((chip.get("tdp_w") or 0.0) * chip_count), 2),
        "parity": str(payload.get("parity") or "Self-reported").strip(),
        "author": author,
        "repro_cmd": repro_cmd or "N/A",
        "code_url": primary_code_url,
        "links": norm_links,
        "date": datetime.date.today().isoformat(),
        "notes": str(payload.get("notes") or "").strip(),
        "sanity_ratio": ratio,
        "sanity_warning": sanity_warning,
    }
    if chip_count > 1:
        new_sub["chip_count"] = chip_count
    if bench_protocol:
        new_sub["bench_protocol"] = bench_protocol

    subs.append(new_sub)
    _save_submissions(subs)

    return 201, {
        "status": "accepted",
        "submission": new_sub,
        "roofline_upper_tps": roofline_upper,
        "sanity_warning": sanity_warning,
    }


submit_benchmark = submit_recipe


def create_battle_match(
    model_id: str = "qwen25_15b",
    category: str = "overall",
    chip_a_id: str = "",
    chip_b_id: str = "",
) -> Dict[str, Any]:
    """Create a blind side-by-side latency match (hiding chip identities until vote)."""
    chips, models, subs = load_arena_db()
    vdata = _load_votes()
    chip_map = {c["id"]: c for c in chips}
    model_map = {m["id"]: m for m in models}
    sub_idx = _index_submissions(subs)

    target_model = model_map.get(model_id)
    if target_model is None:
        target_model = model_map.get("qwen25_15b", models[0])

    # Build eligible pool
    pool: List[Dict[str, Any]] = []
    for c in chips:
        e = _build_entry(c, target_model, sub_idx.get((c["id"], target_model["id"]), []), vdata)
        if e["oom"] or e["decode_tps"] <= 0:
            continue
        eff_p = float(e.get("effective_price_usd") or c.get("price_usd") or 0.0)
        if category in ("ultra_budget", "budget_10") and not (0 < eff_p <= 10.0):
            continue
        if category in ("low_power", "low_power_5w") and not (float(c.get("tdp_w") or 0.0) > 0 and 0 < e["power_w"] <= 5.0):
            continue
        if category == "mp_ready" and (c.get("supply") or {}).get("status") != "MP":
            continue
        if category in TIER_GROUP_CATEGORIES and c.get("category") not in TIER_GROUP_CATEGORIES[category]:
            continue
        pool.append(e)

    if len(pool) < 2:
        pool = [
            _build_entry(c, target_model, sub_idx.get((c["id"], target_model["id"]), []), vdata)
            for c in chips
        ]
        pool = [e for e in pool if not e["oom"] and e["decode_tps"] > 0]
    if len(pool) < 2:
        return {"error": "insufficient_eligible_chips"}

    by_id = {e["chip_id"]: e for e in pool}
    a = by_id.get(chip_a_id)
    b = by_id.get(chip_b_id)

    verified_pool = [e for e in pool if e["verification_tier"] != "sim_baseline"]
    if a is None:
        pick_pool = verified_pool if len(verified_pool) >= 1 and random.random() < 0.7 else pool
        a = random.choice(pick_pool)
    if b is None or b["chip_id"] == a["chip_id"]:
        others = [e for e in pool if e["chip_id"] != a["chip_id"]]
        # Prefer competitive matchups (within ~3x speed or same price band)
        close = [
            e for e in others
            if 0.35 <= (e["decode_tps"] / max(a["decode_tps"], 0.1)) <= 2.8
        ]
        b = random.choice(close if close else others)

    # Randomly swap sides if not explicitly pinned
    if not chip_a_id and not chip_b_id and random.random() < 0.5:
        a, b = b, a

    match_id = f"m_{uuid.uuid4().hex[:10]}"
    _ACTIVE_MATCHES[match_id] = {
        "match_id": match_id,
        "model_id": target_model["id"],
        "model_name": target_model["name"],
        "entry_a": a,
        "entry_b": b,
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        "voted": False,
    }
    # Cap in-memory cache
    if len(_ACTIVE_MATCHES) > 200:
        oldest = next(iter(_ACTIVE_MATCHES))
        _ACTIVE_MATCHES.pop(oldest, None)

    return {
        "match_id": match_id,
        "model_id": target_model["id"],
        "model_name": target_model["name"],
        "prompts": BATTLE_PROMPTS,
        "blind_a": {
            "label": "芯片 A (盲测隐藏)",
            "ttft_ms": a["ttft_ms"],
            "decode_tps": a["decode_tps"],
            "verification_tier": a["verification_tier"],
            "tier_label": a["tier_label"],
        },
        "blind_b": {
            "label": "芯片 B (盲测隐藏)",
            "ttft_ms": b["ttft_ms"],
            "decode_tps": b["decode_tps"],
            "verification_tier": b["verification_tier"],
            "tier_label": b["tier_label"],
        },
    }


def vote_battle(match_id: str, winner: str) -> Tuple[int, Dict[str, Any]]:
    """Record a Blind Battle vote, update Elo ratings atomically, and reveal both chips."""
    match = _ACTIVE_MATCHES.get(match_id)
    if not match:
        return 404, {"error": "match_not_found_or_expired"}
    if winner not in ("A", "B", "tie", "both_bad"):
        return 400, {"error": "winner must be one of A, B, tie, both_bad"}

    a = match["entry_a"]
    b = match["entry_b"]
    cid_a = a["chip_id"]
    cid_b = b["chip_id"]

    vdata = _load_votes()
    elo_a_before = a["arena_elo"]
    elo_b_before = b["arena_elo"]

    delta_a = 0.0
    delta_b = 0.0
    if not match["voted"]:
        exp_a = 1.0 / (1.0 + 10.0 ** ((elo_b_before - elo_a_before) / 400.0))
        exp_b = 1.0 - exp_a
        K = 24.0
        if winner == "A":
            sa, sb = 1.0, 0.0
        elif winner == "B":
            sa, sb = 0.0, 1.0
        elif winner == "tie":
            sa, sb = 0.5, 0.5
        else:
            # both_bad slightly penalizes both
            sa, sb = 0.35, 0.35

        delta_a = round(K * (sa - exp_a), 1)
        delta_b = round(K * (sb - exp_b), 1)

        deltas = vdata.setdefault("elo_deltas", {})
        counts = vdata.setdefault("vote_counts", {})
        deltas[cid_a] = round(float(deltas.get(cid_a, 0.0)) + delta_a, 1)
        deltas[cid_b] = round(float(deltas.get(cid_b, 0.0)) + delta_b, 1)
        counts[cid_a] = int(counts.get(cid_a, 0)) + 1
        counts[cid_b] = int(counts.get(cid_b, 0)) + 1

        vdata.setdefault("votes", []).append({
            "match_id": match_id,
            "model_id": match["model_id"],
            "chip_a": cid_a,
            "chip_b": cid_b,
            "winner": winner,
            "delta_a": delta_a,
            "delta_b": delta_b,
            "ts": datetime.datetime.now().isoformat(timespec="seconds"),
        })
        _save_votes(vdata)
        match["voted"] = True
        match["last_result"] = (delta_a, delta_b, winner)
    else:
        delta_a, delta_b, winner = match.get("last_result", (0.0, 0.0, winner))

    return 200, {
        "match_id": match_id,
        "winner": winner,
        "total_votes": len(vdata.get("votes", [])),
        "reveal_a": {
            **a,
            "elo_before": elo_a_before,
            "elo_after": int(round(elo_a_before + delta_a)),
            "elo_delta": delta_a,
        },
        "reveal_b": {
            **b,
            "elo_before": elo_b_before,
            "elo_after": int(round(elo_b_before + delta_b)),
            "elo_delta": delta_b,
        },
    }


def get_winrate_matrix(model_id: str = "qwen25_15b", limit: int = 8) -> Dict[str, Any]:
    """Compute Bradley-Terry pairwise predicted win-rate matrix for top chips."""
    lb = get_leaderboard(
        model_id="qwen25_15b" if model_id == "verified_all" else model_id,
        sort_by="arena_elo",
    )
    entries = [e for e in lb["entries"] if not e["oom"] and e["decode_tps"] > 0]
    # Include verified chips first, then top Elo chips up to limit
    verified = [e for e in entries if e["verification_tier"] != "sim_baseline"]
    others = [e for e in entries if e["verification_tier"] == "sim_baseline"]
    picked = (verified + others)[:limit]
    picked.sort(key=lambda e: e["arena_elo"], reverse=True)

    matrix = []
    for a in picked:
        row = []
        for b in picked:
            if a["chip_id"] == b["chip_id"]:
                row.append(None)
            else:
                prob = 1.0 / (1.0 + 10.0 ** ((b["arena_elo"] - a["arena_elo"]) / 400.0))
                row.append(round(prob * 100.0, 1))
        matrix.append(row)

    return {
        "model_id": lb["model_id"],
        "chips": [
            {
                "id": e["chip_id"],
                "name": e["chip"]["name"],
                "arena_elo": e["arena_elo"],
                "decode_tps": e["decode_tps"],
                "price_usd": e["chip"]["price_usd"],
                "verification_tier": e["verification_tier"],
            }
            for e in picked
        ],
        "matrix": matrix,
    }
