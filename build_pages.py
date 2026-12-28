#!/usr/bin/env python3
"""
Build static multilingual GitHub Pages site for XChips (https://xchips.org) into docs/.
Locales:
  - en (default root /, hreflang="en" + "x-default")
  - zh (/zh/, hreflang="zh-Hans")
  - ja (/ja/, hreflang="ja")
  - ko (/ko/, hreflang="ko")

Outputs:
  - docs/index.html (byte-identical copy of web/arena.html)
  - docs/{zh,ja,ko}/index.html (localized interactive app entries sharing docs/data/arena_bundle.json)
  - docs/data/arena_bundle.json (100% physics & data parity with server.py)
  - docs/CNAME, docs/.nojekyll, docs/favicon.svg, docs/og-card.png
  - docs/robots.txt, docs/sitemap.xml (with xhtml:link hreflang alternates)
  - docs/llms.txt + docs/zh/llms.txt
  - 4 locales × (chips/ + 82 chip pages + models/ + 15 model pages + vs/ + 16 vs pages)
"""

import datetime
import html
import json
import pathlib
import re
import shutil
import urllib.parse

import arena
import sim

ROOT = pathlib.Path(__file__).resolve().parent
DOCS_DIR = ROOT / "docs"
DATA_DIR = DOCS_DIR / "data"
SITE_URL = "https://xchips.org"
GITHUB_URL = "https://github.com/Shiyao-Huang/hardware-arena"
INDEXNOW_KEY = "9f4c2a8e7b1d6034c8a5e2f17b90d34a"
GA_MEASUREMENT_ID = "G-DKB8BS6NH9"
GA_SNIPPET = f"""<!-- Google tag (gtag.js) -->
<script>
  (function () {{
    var h = location.hostname;
    if (!h || h === "localhost" || h === "127.0.0.1" || location.protocol === "file:") return;
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () {{ dataLayer.push(arguments); }};
    gtag("js", new Date());
    gtag("config", "{GA_MEASUREMENT_ID}", {{ send_page_view: true }});
    var s = document.createElement("script");
    s.async = true;
    s.src = "https://www.googletagmanager.com/gtag/js?id={GA_MEASUREMENT_ID}";
    document.head.appendChild(s);
  }})();
</script>"""

LOCALES = ("en", "zh", "ja", "ko")
HREFLANG = {"en": "en", "zh": "zh-Hans", "ja": "ja", "ko": "ko"}
HTML_LANG = {"en": "en", "zh": "zh-CN", "ja": "ja", "ko": "ko"}
LOCALE_LABEL = {"en": "EN", "zh": "中文", "ja": "日本語", "ko": "한국어"}

VS_PAIRS = [
    ("rk3588-vs-rk3576", "rk3588", "rk3576", "RK3588 vs RK3576"),
    ("rk3588-vs-apple-m4", "rk3588", "apple_m4", "RK3588 vs Apple M4"),
    ("rk1828-vs-ax8860", "rk1828", "ax8860", "RK1828 vs AX8860"),
    ("rk1828-vs-rk1820", "rk1828", "rk1820", "RK1828 vs RK1820"),
    ("rk3576-vs-cix-p1", "rk3576", "cix_p1", "RK3576 vs CIX P1"),
    ("rk3588-vs-jetson-orin-nano-super", "rk3588", "jetson_orin_nano_super", "RK3588 vs Jetson Orin Nano Super"),
    ("jetson-orin-nano-super-vs-apple-m4", "jetson_orin_nano_super", "apple_m4", "Jetson Orin Nano Super vs Apple M4"),
    ("apple-m6-vs-apple-m4", "apple_m6", "apple_m4", "Apple M6 vs Apple M4"),
    ("ax8850-vs-rk3588", "ax8850", "rk3588", "AX8850 vs RK3588"),
    ("rdk-s600-vs-jetson-agx-orin", "rdk_s600", "jetson_agx_orin_64g", "RDK S600 vs Jetson AGX Orin 64GB"),
    ("snapdragon-x2-elite-vs-apple-m5", "snapdragon_x2_elite", "apple_m5", "Snapdragon X2 Elite vs Apple M5"),
    ("rk3562-vs-allwinner-a733", "rk3562", "allwinner_a733", "RK3562 vs Allwinner A733"),
    ("pi5-vs-rk3588", "bcm2712_pi5", "rk3588", "Raspberry Pi 5 vs RK3588"),
    ("hailo-10h-vs-rk3588", "hailo_10h_ai_hat2", "rk3588", "Hailo-10H AI HAT+ 2 vs RK3588"),
    ("apple-m5-max-vs-dgx-spark", "apple_m5_max", "nvidia_dgx_spark_gb10", "Apple M5 Max vs NVIDIA DGX Spark GB10"),
    ("dgx-spark-vs-ryzen-ai-max-395", "nvidia_dgx_spark_gb10", "amd_ryzen_ai_max_395", "NVIDIA DGX Spark GB10 vs Ryzen AI Max 395+"),
    ("t5-max-388-vs-ryzen-ai-max-395", "minisforum_t5_max_388", "amd_ryzen_ai_max_395", "T5 Max-388 vs Ryzen AI Max+ 395"),
]

PRICE_BASIS_LABELS = {
    "en": {
        "soc_bare": "SoC",
        "module_som": "SOM/Card",
        "devkit_sbc": "DevKit/SBC",
        "full_system": "System",
        "undisclosed": "—",
    },
    "zh": {
        "soc_bare": "裸片",
        "module_som": "核心板/卡",
        "devkit_sbc": "开发板",
        "full_system": "整机",
        "undisclosed": "—",
    },
    "ja": {
        "soc_bare": "SoC",
        "module_som": "SOM/カード",
        "devkit_sbc": "開発キット",
        "full_system": "完成品",
        "undisclosed": "—",
    },
    "ko": {
        "soc_bare": "SoC",
        "module_som": "SOM/카드",
        "devkit_sbc": "개발키트",
        "full_system": "완제품",
        "undisclosed": "—",
    },
}

PRICE_BASIS_CLASS = {
    "soc_bare": "pill-gray",
    "module_som": "pill-blue",
    "devkit_sbc": "pill-amber",
    "full_system": "pill-green",
    "undisclosed": "pill-gray",
}

Q35_CLASS = {
    "verified_native": "pill-green",
    "cpu_gpu_only": "pill-amber",
    "partial_constrained": "pill-blue",
    "unsupported": "pill-rose",
    "nda_unverified": "pill-gray",
}

Q35_LABELS = {
    "en": {
        "verified_native": "Verified Native NPU / GPU",
        "cpu_gpu_only": "CPU / GPU Only (No NPU)",
        "partial_constrained": "Partial / Constrained",
        "unsupported": "Unsupported (Fallback)",
        "nda_unverified": "NDA / Unverified",
    },
    "zh": {
        "verified_native": "原生 NPU / GPU 已验证",
        "cpu_gpu_only": "仅 CPU / GPU 回退",
        "partial_constrained": "部分受限支持",
        "unsupported": "NPU 不支持（回退）",
        "nda_unverified": "NDA / 待验证",
    },
    "ja": {
        "verified_native": "NPU / GPU ネイティブ検証済",
        "cpu_gpu_only": "CPU / GPU フォールバックのみ",
        "partial_constrained": "一部制約あり",
        "unsupported": "NPU 非対応",
        "nda_unverified": "NDA / 未検証",
    },
    "ko": {
        "verified_native": "NPU / GPU 네이티브 검증됨",
        "cpu_gpu_only": "CPU / GPU 폴백 전용",
        "partial_constrained": "부분 / 제한 지원",
        "unsupported": "NPU 미지원",
        "nda_unverified": "NDA / 미검증",
    },
}

PARADIGM_LABELS = {
    "en": {
        "dense_gqa": "Dense GQA Transformer",
        "hybrid_deltanet": "Hybrid GatedDeltaNet + GQA",
        "multimodal_omni": "Multimodal Omni / PLE",
        "sparse_moe_hybrid": "Sparse MoE + Hybrid Attention",
    },
    "zh": {
        "dense_gqa": "稠密 GQA Transformer",
        "hybrid_deltanet": "混合 GatedDeltaNet + GQA",
        "multimodal_omni": "多模态全双工 / PLE",
        "sparse_moe_hybrid": "稀疏 MoE + 混合注意力",
    },
    "ja": {
        "dense_gqa": "Dense GQA Transformer",
        "hybrid_deltanet": "ハイブリッド GatedDeltaNet + GQA",
        "multimodal_omni": "マルチモーダル Omni / PLE",
        "sparse_moe_hybrid": "スパース MoE + ハイブリッド注意",
    },
    "ko": {
        "dense_gqa": "Dense GQA 트랜스포머",
        "hybrid_deltanet": "하이브리드 GatedDeltaNet + GQA",
        "multimodal_omni": "멀티모달 Omni / PLE",
        "sparse_moe_hybrid": "희소 MoE + 하이브리드 어텐션",
    },
}

TIER_LABELS_I18N = {
    "en": {
        "lab_verified": "Lab Verified",
        "vendor_reported": "Vendor Measured",
        "vendor_repo": "Vendor Repo",
        "community_verified": "Community Verified",
        "community_pr": "Community PR",
        "community_repo": "Community Repo",
        "sim_baseline": "Roofline Sim",
    },
    "zh": {
        "lab_verified": "实机实测",
        "vendor_reported": "厂商实测",
        "vendor_repo": "厂商仓库",
        "community_verified": "社区实测",
        "community_pr": "社区提交",
        "community_repo": "社区仓库",
        "sim_baseline": "理论仿真",
    },
    "ja": {
        "lab_verified": "ラボ実測",
        "vendor_reported": "ベンダー実測",
        "vendor_repo": "公式リポジトリ",
        "community_verified": "コミュニティ実測",
        "community_pr": "コミュニティPR",
        "community_repo": "コミュニティRepo",
        "sim_baseline": "理論シミュレーション",
    },
    "ko": {
        "lab_verified": "랩 실측",
        "vendor_reported": "제조사 실측",
        "vendor_repo": "공식 저장소",
        "community_verified": "커뮤니티 실측",
        "community_pr": "커뮤니티 PR",
        "community_repo": "커뮤니티 Repo",
        "sim_baseline": "이론 시뮬레이션",
    },
}

UI = {
    "en": {
        "nav_home": "Live App",
        "nav_chips": "Chips ({NC})",
        "nav_models": "Models ({NM})",
        "nav_vs": "VS Comparisons",
        "undisclosed": "Undisclosed",
        "footer_tag": "Open Edge AI Chip Speed & Score Benchmark · Calibrated Roofline (2.00% MAPE)",
        "footer_lb": "Interactive Leaderboard",
        "footer_pr": "Submit via PR",
        "cta_star_github": "Star on GitHub",
        "cta_submit_board": "Submit Board",
        "home_title": "XChips — Edge AI Chip Speed & Score Benchmark ({NC} SoCs × {NM} LLMs)",
        "home_desc": "Open, physics-calibrated edge AI chip benchmark (2.00% MAPE Roofline). Compare real decode tok/s, TTFT, tok/s/$, tok/s/W, and Qwen3.5 GatedDeltaNet / Gemma 4 E2B / 35B MoE NPU vs CPU support across {NC} edge SoCs.",
        "home_kw": "edge AI chip benchmark, NPU LLM tok/s, Qwen3.5 GatedDeltaNet NPU, Gemma 4 E2B, RK3588, RK3576, RK1828, AX8860, CIX P1, Jetson, Apple M6, XChips",
        "chips_h1": "All {NC} Edge AI Chips & NPU SoCs",
        "chips_lead": "Every edge SoC, NPU coprocessor, SBC, and unified-memory desktop chip tracked by XChips, with effective DRAM bandwidth, TOPS, reference pricing, Qwen3.5 GatedDeltaNet NPU compatibility, and verified benchmark counts.",
        "chips_title": "All {NC} Edge AI Chips & NPU Benchmarks | XChips",
        "chips_desc": "Compare {NC} edge AI chips, NPU SoCs, SBCs, and unified-memory accelerators: effective DRAM bandwidth, Qwen3.5 GatedDeltaNet NPU support, and verified LLM tok/s.",
        "btn_open_lb": "Open Interactive Leaderboard →",
        "btn_browse_models": "Browse {NM} Models",
        "btn_browse_chips": "Browse {NC} Chips",
        "btn_vs": "Head-to-Head Comparisons",
        "th_chip": "Chip",
        "th_vendor": "Vendor",
        "th_ram": "RAM",
        "th_bw": "Eff. BW",
        "th_npu": "NPU (INT8)",
        "th_price": "Price",
        "th_q35_npu": "Qwen3.5 NPU",
        "th_subs": "Verified Subs",
        "chip_h1": "{name} — Edge AI LLM Benchmark & Specs",
        "chip_title": "{name} LLM Benchmark — Decode tok/s, Qwen3.5 NPU & Specs | XChips",
        "chip_open": "Open {name} in Live App →",
        "verified_n": "{n} Verified Recipes",
        "roofline_proj": "Roofline Projected",
        "stat_vendor": "Vendor & Process",
        "stat_bw": "Effective DRAM BW",
        "stat_peak": "Peak {peak} GB/s",
        "stat_mem": "Memory",
        "stat_opts": "Options: {opts}",
        "stat_npu": "NPU / GPU",
        "stat_tdp_price": "TDP & Ref. Price",
        "chip_tbl_h2": "{NM}-Model LLM Speed Table ({name})",
        "th_model": "Model",
        "th_best": "Best Decode",
        "th_sim": "Roofline Sim",
        "th_score": "ChipScore",
        "th_prov": "Provenance",
        "th_live": "Live",
        "inspect": "Inspect →",
        "cascade": "{n}× cascade",
        "pareto": "Pareto",
        "cpu_fb": "CPU Fallback",
        "recipes_h2": "Verified Recipes & Repro Commands ({n})",
        "recipes_empty_h2": "Verified Recipes (0 yet — Roofline Projected)",
        "recipes_empty_p": "Have this board on your desk? Submit a verified tok/s measurement with a GitHub / ModelScope link to turn this chip green on XChips.",
        "author_parity": "Author: {author} · Parity: {parity}",
        "sdk_h2": "SDK, Runtime & Deployment Guide",
        "sdk_lbl": "SDK:",
        "rt_lbl": "Runtimes:",
        "os_lbl": "OS:",
        "quant_lbl": "Quant:",
        "pitfalls_h3": "Known Pitfalls & Notes",
        "vs_rel_h2": "Head-to-Head Comparisons",
        "badge_h2": "Embed XChips Benchmark Badge",
        "models_h1": "All {NM} Benchmarked Edge AI Models",
        "models_lead": "Four model paradigms tracked across {NC} edge chips: Dense GQA Transformers, Qwen3.5 Hybrid GatedDeltaNet, Gemma 4 / Edge-v2.3 Multimodal Omni, and Qwen3.5-35B-A3B Sparse MoE.",
        "models_title": "All {NM} Edge AI Models — Qwen3.5, Gemma 4, 35B MoE Leaderboards | XChips",
        "models_desc": "Compare edge chip decode speed (tok/s) across {NM} LLMs and multimodal models including Qwen3.5-0.8B/2B/4B, Qwen3.5-35B-A3B MoE, Gemma 4 E2B, and Qwen3-4B.",
        "th_paradigm": "Paradigm",
        "th_params": "Total / Active",
        "th_rss": "Est. RSS",
        "th_vchips": "Verified Chips",
        "th_fastest": "Fastest Verified",
        "roofline_only": "Roofline only",
        "model_h1": "{name} — Edge Chip Leaderboard ({NC} SoCs)",
        "model_title": "{name} Edge Chip Leaderboard — Real tok/s on {NC} SoCs | XChips",
        "model_filter_btn": "Filter {name} in Live App →",
        "verified_chips_n": "{n} Verified Chips",
        "oom_chips_n": "{n} Chips OOM",
        "stat_params": "Total / Active Params",
        "stat_rss": "Est. Resident RSS",
        "stat_read": "1-Token Read Bytes",
        "stat_layers": "Layers / Width",
        "model_tbl_h2": "All {NC} Chips Ranked for {name}",
        "th_rank": "Rank",
        "th_speed": "Decode Speed",
        "vs_idx_h1": "Head-to-Head Edge AI Chip Comparisons",
        "vs_idx_lead": "Side-by-side LLM decode speeds, DRAM bandwidth ceilings, Qwen3.5 GatedDeltaNet NPU support, and pricing across the most debated edge AI chips and local LLM boards.",
        "vs_idx_title": "Edge AI Chip Comparisons (RK3588, RK3576, Jetson, Apple M4/M6, AX8860) | XChips",
        "vs_idx_desc": "Head-to-head LLM tok/s comparisons for edge AI hardware: RK3588 vs RK3576, RK1828 vs AX8860, Jetson Orin Nano Super vs Apple M4, DGX Spark vs M5 Max, Pi 5 vs RK3588.",
        "vs_h1": "{a} vs {b} — Edge AI LLM Benchmark",
        "vs_title": "{label} LLM Benchmark — tok/s, Bandwidth & Qwen3.5 NPU | XChips",
        "vs_lead": "Data-backed comparison across all {NM} XChips models. Head-to-head decode speed tally: {a} wins {wa} · {b} wins {wb} · Ties/Both OOM: {ties}.",
        "vs_open_pk": "Open Live PK View →",
        "vs_page_btn": "{name} Page",
        "vs_tbl_h2": "{NM}-Model Decode Speed Comparison",
        "th_margin": "Margin",
        "th_faster": "Faster Chip",
        "both_oom": "Both OOM",
        "only_fit": "Only fit",
        "tie": "Tie",
    },
    "zh": {
        "nav_home": "在线榜单",
        "nav_chips": "芯片库 ({NC})",
        "nav_models": "模型榜 ({NM})",
        "nav_vs": "芯片对比",
        "undisclosed": "未公开",
        "footer_tag": "开源端侧 AI 芯片推理速度与综合榜 · Roofline 物理校准 (2.00% MAPE)",
        "footer_lb": "交互式速度榜",
        "footer_pr": "通过 PR 提交实测",
        "cta_star_github": "在 GitHub 点星",
        "cta_submit_board": "提交开发板",
        "home_title": "XChips — 端侧 AI 芯片推理速度与综合榜（{NC} 款芯片 × {NM} 款大模型）",
        "home_desc": "开源、物理校准的端侧 AI 芯片推理速度榜（2.00% MAPE Roofline）。横向对比 {NC} 款端侧 SoC/NPU 与桌面统一内存芯片在 Qwen3.5 GatedDeltaNet、Gemma 4 E2B、35B MoE 上的真实 tok/s、性价比、能效比与 NPU 兼容性。",
        "home_kw": "端侧AI芯片榜, NPU大模型速度, Qwen3.5 NPU支持, Gemma 4 E2B实测, RK3588, RK3576, RK1828, AX8860, CIX P1, Jetson, 苹果M6, Roofline, XChips",
        "chips_h1": "全部 {NC} 款端侧 AI 芯片与 NPU SoC",
        "chips_lead": "汇总 XChips 收录的全部 {NC} 款端侧 SoC、NPU 协处理器、开发板与桌面统一内存芯片：有效内存带宽、算力 TOPS、参考价格、Qwen3.5 GatedDeltaNet NPU 支持度与实测数量。",
        "chips_title": "全部 {NC} 款端侧 AI 芯片与 NPU LLM 实测目录 | XChips",
        "chips_desc": "对比 {NC} 款端侧 AI 芯片与 NPU SoC 的有效内存带宽、Qwen3.5 GatedDeltaNet NPU 支持情况与真实 LLM 推理速度（tok/s）。",
        "btn_open_lb": "打开交互式速度榜 →",
        "btn_browse_models": "查看 {NM} 款模型榜",
        "btn_browse_chips": "查看 {NC} 款芯片",
        "btn_vs": "热门芯片对比 PK",
        "th_chip": "芯片",
        "th_vendor": "厂商",
        "th_ram": "内存",
        "th_bw": "有效带宽",
        "th_npu": "NPU (INT8)",
        "th_price": "参考价",
        "th_q35_npu": "Qwen3.5 NPU",
        "th_subs": "实测数",
        "chip_h1": "{name} — 端侧大模型推理速度实测与规格",
        "chip_title": "{name} 大模型推理实测 — Decode tok/s、Qwen3.5 NPU 支持与规格 | XChips",
        "chip_open": "在交互看板中打开 {name} →",
        "verified_n": "{n} 条实测方案",
        "roofline_proj": "Roofline 理论预测",
        "stat_vendor": "厂商与制程",
        "stat_bw": "有效内存带宽",
        "stat_peak": "峰值 {peak} GB/s",
        "stat_mem": "内存规格",
        "stat_opts": "可选容量：{opts}",
        "stat_npu": "NPU / GPU 算力",
        "stat_tdp_price": "功耗与参考价",
        "chip_tbl_h2": "{name} 全 {NM} 款模型推理速度表",
        "th_model": "模型",
        "th_best": "最佳 Decode",
        "th_sim": "Roofline 仿真",
        "th_score": "ChipScore",
        "th_prov": "数据来源",
        "th_live": "详情",
        "inspect": "查看阶梯 →",
        "cascade": "{n}卡级联",
        "pareto": "帕累托最优",
        "cpu_fb": "CPU 回退",
        "recipes_h2": "已验证实测方案与复现命令 ({n})",
        "recipes_empty_h2": "已验证实测方案（暂为 0 — 当前显示 Roofline 物理预测）",
        "recipes_empty_p": "手头有这块开发板？欢迎携带 GitHub / ModelScope 复现链接提交实测 tok/s，帮这颗芯片在 XChips 点亮绿标。",
        "author_parity": "提交者：{author} · 精度校验：{parity}",
        "sdk_h2": "SDK、推理框架与部署踩坑指南",
        "sdk_lbl": "官方 SDK：",
        "rt_lbl": "支持框架：",
        "os_lbl": "操作系统：",
        "quant_lbl": "量化格式：",
        "pitfalls_h3": "实操注意点与已知坑点",
        "vs_rel_h2": "相关芯片横评对比",
        "badge_h2": "嵌入 XChips 实测徽章（GitHub / 魔搭 README）",
        "models_h1": "全部 {NM} 款端侧评测模型",
        "models_lead": "覆盖四大主流端侧架构：稠密 GQA Transformer、Qwen3.5 混合 GatedDeltaNet、Gemma 4 / Edge-v2.3 多模态模型，以及 Qwen3.5-35B-A3B 稀疏 MoE。",
        "models_title": "全部 {NM} 款端侧大模型速度榜（Qwen3.5、Gemma 4、35B MoE）| XChips",
        "models_desc": "按模型横向对比 {NC} 款端侧芯片在 Qwen3.5-0.8B/2B/4B、Qwen3.5-35B-A3B MoE、Gemma 4 E2B、Qwen3-4B 上的实测推理速度。",
        "th_paradigm": "架构范式",
        "th_params": "总参 / 激活参",
        "th_rss": "预估驻留内存",
        "th_vchips": "实测芯片数",
        "th_fastest": "当前实测最快",
        "roofline_only": "仅理论仿真",
        "model_h1": "{name} — {NC} 款端侧芯片推理速度榜",
        "model_title": "{name} 端侧芯片排行榜 — {NC} 款 SoC 实测 tok/s | XChips",
        "model_filter_btn": "在交互看板中筛选 {name} →",
        "verified_chips_n": "{n} 款芯片有实测",
        "oom_chips_n": "{n} 款芯片 OOM",
        "stat_params": "总参数 / 激活参数",
        "stat_rss": "预估常驻内存 RSS",
        "stat_read": "单 Token 读取权重",
        "stat_layers": "层数 / 隐藏维",
        "model_tbl_h2": "{name} 全 {NC} 款芯片排名",
        "th_rank": "排名",
        "th_speed": "Decode 速度",
        "vs_idx_h1": "热门端侧 AI 芯片横评对比（VS）",
        "vs_idx_lead": "围绕社区最常纠结的端侧选型组合，逐模型对比 {NM} 款 LLM 的真实 tok/s、内存带宽天花板、Qwen3.5 NPU 兼容度与参考价格。",
        "vs_idx_title": "端侧 AI 芯片对比 PK（RK3588 vs RK3576、RK1828 vs AX8860、Jetson vs M4）| XChips",
        "vs_idx_desc": "端侧 AI 芯片大模型速度对比：RK3588 vs RK3576、树莓派 5 vs RK3588、RK1828 vs AX8860、Jetson Orin Nano Super vs Apple M4、DGX Spark vs M5 Max。",
        "vs_h1": "{a} vs {b} — 端侧大模型速度对比",
        "vs_title": "{label} 大模型实测对比 — tok/s、内存带宽与 Qwen3.5 NPU | XChips",
        "vs_lead": "基于 XChips 全部 {NM} 款模型实测与 Roofline 数据统计：{a} 胜出 {wa} 项 · {b} 胜出 {wb} 项 · 持平/均 OOM {ties} 项。",
        "vs_open_pk": "打开交互式 PK 雷达图 →",
        "vs_page_btn": "{name} 详情页",
        "vs_tbl_h2": "{NM} 款模型 Decode 速度逐项对比",
        "th_margin": "速度倍率",
        "th_faster": "更快芯片",
        "both_oom": "均超内存 OOM",
        "only_fit": "唯一可运行",
        "tie": "基本持平",
    },
    "ja": {
        "nav_home": "ライブ版",
        "nav_chips": "チップ ({NC})",
        "nav_models": "モデル ({NM})",
        "nav_vs": "直接比較",
        "undisclosed": "非公開",
        "footer_tag": "オープン エッジAIチップ推論速度ベンチマーク · Roofline 物理校正 (2.00% MAPE)",
        "footer_lb": "インタラクティブ順位表",
        "footer_pr": "PR で実測投稿",
        "cta_star_github": "GitHub でスター",
        "cta_submit_board": "ボード投稿",
        "home_title": "XChips — エッジAIチップ推論速度ベンチマーク（{NC} SoC × {NM} LLM）",
        "home_desc": "物理校正済み（2.00% MAPE）オープン・エッジAIベンチマーク。{NC}種のエッジSoC/NPUにおける Qwen3.5 GatedDeltaNet・Gemma 4 E2B・35B MoE の実測 tok/s、コスパ、NPU対応状況を比較。",
        "home_kw": "エッジAIベンチマーク, NPU LLM速度, Qwen3.5 NPU対応, Gemma 4 E2B, RK3588, RK3576, RK1828, AX8860, Raspberry Pi 5, Jetson, Apple M6, XChips",
        "chips_h1": "全 {NC} エッジAIチップ & NPU SoC 一覧",
        "chips_lead": "XChips が追跡する全 {NC} 種のエッジ SoC・NPU・SBC・ユニファイドメモリチップの実効DRAM帯域、TOPS、参考価格、Qwen3.5 NPU 対応、検証済み実測数を一覧化。",
        "chips_title": "全 {NC} エッジAIチップ & NPU ベンチマーク一覧 | XChips",
        "chips_desc": "{NC}種のエッジAIチップとNPU SoCの実効メモリ帯域、Qwen3.5 GatedDeltaNet NPU対応、LLM生成速度（tok/s）を比較。",
        "btn_open_lb": "インタラクティブ順位表を開く →",
        "btn_browse_models": "{NM}モデルを見る",
        "btn_browse_chips": "{NC}チップを見る",
        "btn_vs": "チップ直接比較 (VS)",
        "th_chip": "チップ",
        "th_vendor": "ベンダー",
        "th_ram": "メモリ",
        "th_bw": "実効帯域",
        "th_npu": "NPU (INT8)",
        "th_price": "参考価格",
        "th_q35_npu": "Qwen3.5 NPU",
        "th_subs": "実測数",
        "chip_h1": "{name} — エッジAI LLM ベンチマーク & 仕様",
        "chip_title": "{name} LLMベンチマーク — 実測 tok/s・Qwen3.5 NPU対応・仕様 | XChips",
        "chip_open": "ライブアプリで {name} を開く →",
        "verified_n": "{n} 件の実測レシピ",
        "roofline_proj": "Roofline 理論予測",
        "stat_vendor": "ベンダー・プロセス",
        "stat_bw": "実効DRAM帯域",
        "stat_peak": "ピーク {peak} GB/s",
        "stat_mem": "メモリ",
        "stat_opts": "構成例: {opts}",
        "stat_npu": "NPU / GPU",
        "stat_tdp_price": "TDP & 参考価格",
        "chip_tbl_h2": "{name} 全{NM}モデル LLM 推論速度表",
        "th_model": "モデル",
        "th_best": "最速 Decode",
        "th_sim": "Roofline 予測",
        "th_score": "ChipScore",
        "th_prov": "検証区分",
        "th_live": "詳細",
        "inspect": "詳細を見る →",
        "cascade": "{n}基カスケード",
        "pareto": "パレート最適",
        "cpu_fb": "CPUフォールバック",
        "recipes_h2": "検証済みレシピ & 再現コマンド ({n})",
        "recipes_empty_h2": "検証済みレシピ（0件 — Roofline 予測を表示中）",
        "recipes_empty_p": "このボードをお持ちですか？GitHub / ModelScope リンク付きで実測 tok/s を投稿して XChips に追加できます。",
        "author_parity": "投稿者: {author} · 精度検証: {parity}",
        "sdk_h2": "SDK・ランタイム & デプロイ注意点",
        "sdk_lbl": "SDK:",
        "rt_lbl": "ランタイム:",
        "os_lbl": "OS:",
        "quant_lbl": "量子化:",
        "pitfalls_h3": "既知の注意点・落とし穴",
        "vs_rel_h2": "関連チップ比較",
        "badge_h2": "XChips ベンチマークバッジ（README 埋込用）",
        "models_h1": "全 {NM} ベンチマーク対象モデル",
        "models_lead": "Dense GQA、Qwen3.5 ハイブリッド GatedDeltaNet、Gemma 4 / Edge-v2.3 マルチモーダル、Qwen3.5-35B-A3B スパース MoE の4アーキテクチャを網羅。",
        "models_title": "全 {NM} エッジAIモデル別リーダーボード（Qwen3.5・Gemma 4・35B MoE）| XChips",
        "models_desc": "{NC}種のエッジAIチップにおける Qwen3.5・Gemma 4 E2B・35B MoE・Qwen3-4B の実測推論速度（tok/s）を比較。",
        "th_paradigm": "アーキテクチャ",
        "th_params": "総 / 活性パラメータ",
        "th_rss": "推定 RSS",
        "th_vchips": "実測チップ数",
        "th_fastest": "実測最速",
        "roofline_only": "理論予測のみ",
        "model_h1": "{name} — {NC}チップ推論速度リーダーボード",
        "model_title": "{name} エッジチップ速度順位表 — {NC} SoC 実測 tok/s | XChips",
        "model_filter_btn": "ライブアプリで {name} を絞り込む →",
        "verified_chips_n": "{n} チップ実測済",
        "oom_chips_n": "{n} チップ OOM",
        "stat_params": "総 / 活性パラメータ",
        "stat_rss": "推定常駐 RSS",
        "stat_read": "1トークン読込量",
        "stat_layers": "層数 / 次元",
        "model_tbl_h2": "{name} 全{NC}チップランキング",
        "th_rank": "順位",
        "th_speed": "生成速度",
        "vs_idx_h1": "主要エッジAIチップ直接比較（VS）",
        "vs_idx_lead": "ローカルLLMでよく比較されるエッジチップ同士の {NM}モデル推論速度、実効DRAM帯域、Qwen3.5 NPU対応、価格を並列比較。",
        "vs_idx_title": "エッジAIチップ比較（RK3588 vs RK3576、Pi 5 vs RK3588、Jetson vs M4）| XChips",
        "vs_idx_desc": "RK3588 vs RK3576、Raspberry Pi 5 vs RK3588、Hailo-10H vs RK3588、DGX Spark vs M5 Max などの LLM tok/s 直接比較。",
        "vs_h1": "{a} vs {b} — エッジAI LLM ベンチマーク比較",
        "vs_title": "{label} LLM 速度比較 — tok/s・メモリ帯域・Qwen3.5 NPU | XChips",
        "vs_lead": "XChips 全{NM}モデルでの直接比較結果：{a} が {wa} 勝 · {b} が {wb} 勝 · 引き分け/両方OOM {ties} 件。",
        "vs_open_pk": "ライブ比較ビューを開く →",
        "vs_page_btn": "{name} 詳細",
        "vs_tbl_h2": "{NM}モデル推論速度 並列比較",
        "th_margin": "速度比",
        "th_faster": "高速チップ",
        "both_oom": "両方 OOM",
        "only_fit": "単独動作",
        "tie": "引き分け",
    },
    "ko": {
        "nav_home": "라이브 앱",
        "nav_chips": "칩 ({NC})",
        "nav_models": "모델 ({NM})",
        "nav_vs": "직접 비교",
        "undisclosed": "비공개",
        "footer_tag": "오픈 엣지 AI 칩 추론 속도 벤치마크 · Roofline 물리 보정 (2.00% MAPE)",
        "footer_lb": "인터랙티브 리더보드",
        "footer_pr": "PR로 실측 제출",
        "cta_star_github": "GitHub 스타",
        "cta_submit_board": "보드 제출",
        "home_title": "XChips — 엣지 AI 칩 추론 속도 벤치마크 ({NC} SoC × {NM} LLM)",
        "home_desc": "물리 보정된(2.00% MAPE Roofline) 오픈 엣지 AI 칩 벤치마크. {NC}개 엣지 SoC·NPU의 Qwen3.5 GatedDeltaNet, Gemma 4 E2B, 35B MoE 실측 tok/s와 NPU 호환성을 비교합니다.",
        "home_kw": "엣지AI 벤치마크, NPU LLM 속도, Qwen3.5 NPU 지원, Gemma 4 E2B, RK3588, RK3576, RK1828, AX8860, 라즈베리파이5, Jetson, Apple M6, XChips",
        "chips_h1": "전체 {NC}개 엣지 AI 칩 & NPU SoC",
        "chips_lead": "XChips가 추적하는 {NC}개 엣지 SoC, NPU 보조프로세서, SBC, 통합 메모리 칩의 유효 DRAM 대역폭, TOPS, 참고 가격, Qwen3.5 NPU 호환성 및 실측 건수를 한눈에 비교합니다.",
        "chips_title": "전체 {NC}개 엣지 AI 칩 & NPU 벤치마크 목록 | XChips",
        "chips_desc": "{NC}개 엣지 AI 칩과 NPU SoC의 유효 메모리 대역폭, Qwen3.5 GatedDeltaNet NPU 지원, 실측 LLM tok/s를 비교하세요.",
        "btn_open_lb": "인터랙티브 리더보드 열기 →",
        "btn_browse_models": "{NM}개 모델 보기",
        "btn_browse_chips": "{NC}개 칩 보기",
        "btn_vs": "칩 직접 비교 (VS)",
        "th_chip": "칩",
        "th_vendor": "제조사",
        "th_ram": "메모리",
        "th_bw": "유효 대역폭",
        "th_npu": "NPU (INT8)",
        "th_price": "참고가",
        "th_q35_npu": "Qwen3.5 NPU",
        "th_subs": "실측 수",
        "chip_h1": "{name} — 엣지 AI LLM 벤치마크 & 스펙",
        "chip_title": "{name} LLM 벤치마크 — 실측 tok/s, Qwen3.5 NPU 지원 & 스펙 | XChips",
        "chip_open": "라이브 앱에서 {name} 열기 →",
        "verified_n": "{n}건 실측 레시피",
        "roofline_proj": "Roofline 이론 예측",
        "stat_vendor": "제조사 & 공정",
        "stat_bw": "유효 DRAM 대역폭",
        "stat_peak": "피크 {peak} GB/s",
        "stat_mem": "메모리",
        "stat_opts": "옵션: {opts}",
        "stat_npu": "NPU / GPU",
        "stat_tdp_price": "TDP & 참고가",
        "chip_tbl_h2": "{name} 전체 {NM}개 모델 LLM 속도표",
        "th_model": "모델",
        "th_best": "최고 Decode",
        "th_sim": "Roofline 시뮬",
        "th_score": "ChipScore",
        "th_prov": "검증 출처",
        "th_live": "상세",
        "inspect": "자세히 →",
        "cascade": "{n}× 캐스케이드",
        "pareto": "파레토 최적",
        "cpu_fb": "CPU 폴백",
        "recipes_h2": "검증된 실측 레시피 & 재현 명령어 ({n})",
        "recipes_empty_h2": "검증된 레시피 (0건 — Roofline 예측 표시 중)",
        "recipes_empty_p": "이 보드를 보유하고 계신가요? GitHub / ModelScope 링크와 함께 실측 tok/s를 제출해 XChips에 반영해 보세요.",
        "author_parity": "제출자: {author} · 정확도 검증: {parity}",
        "sdk_h2": "SDK, 런타임 & 배포 가이드",
        "sdk_lbl": "SDK:",
        "rt_lbl": "지원 런타임:",
        "os_lbl": "OS:",
        "quant_lbl": "양자화:",
        "pitfalls_h3": "알려진 주의사항 & 이슈",
        "vs_rel_h2": "관련 칩 직접 비교",
        "badge_h2": "XChips 벤치마크 배지 삽입 (README용)",
        "models_h1": "전체 {NM}개 벤치마크 엣지 AI 모델",
        "models_lead": "Dense GQA, Qwen3.5 하이브리드 GatedDeltaNet, Gemma 4 / Edge-v2.3 멀티모달, Qwen3.5-35B-A3B 희소 MoE 등 4가지 패러다임을 지원합니다.",
        "models_title": "전체 {NM}개 엣지 AI 모델별 리더보드 (Qwen3.5, Gemma 4, 35B MoE) | XChips",
        "models_desc": "{NC}개 엣지 칩에서 Qwen3.5, Gemma 4 E2B, 35B MoE, Qwen3-4B의 실측 추론 속도(tok/s)를 비교하세요.",
        "th_paradigm": "아키텍처",
        "th_params": "총 / 활성 파라미터",
        "th_rss": "예상 RSS",
        "th_vchips": "실측 칩 수",
        "th_fastest": "실측 최고 속도",
        "roofline_only": "시뮬레이션만",
        "model_h1": "{name} — {NC}개 엣지 칩 리더보드",
        "model_title": "{name} 엣지 칩 순위표 — {NC} SoC 실측 tok/s | XChips",
        "model_filter_btn": "라이브 앱에서 {name} 필터링 →",
        "verified_chips_n": "{n}개 칩 실측",
        "oom_chips_n": "{n}개 칩 OOM",
        "stat_params": "총 / 활성 파라미터",
        "stat_rss": "예상 상주 RSS",
        "stat_read": "1토큰 읽기 가중치",
        "stat_layers": "레이어 / 차원",
        "model_tbl_h2": "{name} 전체 {NC}개 칩 순위",
        "th_rank": "순위",
        "th_speed": "생성 속도",
        "vs_idx_h1": "주요 엣지 AI 칩 1:1 직접 비교 (VS)",
        "vs_idx_lead": "로컬 LLM 커뮤니티에서 가장 자주 비교되는 엣지 칩들의 {NM}개 모델 실측 tok/s, 메모리 대역폭, Qwen3.5 NPU 호환성, 가격을 비교합니다.",
        "vs_idx_title": "엣지 AI 칩 직접 비교 (RK3588 vs RK3576, Pi 5 vs RK3588, Jetson vs M4) | XChips",
        "vs_idx_desc": "RK3588 vs RK3576, 라즈베리파이 5 vs RK3588, RK1828 vs AX8860, DGX Spark vs M5 Max 등 1:1 LLM 속도 비교.",
        "vs_h1": "{a} vs {b} — 엣지 AI LLM 벤치마크 비교",
        "vs_title": "{label} LLM 속도 비교 — tok/s, 대역폭 & Qwen3.5 NPU | XChips",
        "vs_lead": "XChips 전체 {NM}개 모델 기준 1:1 비교: {a} {wa}승 · {b} {wb}승 · 무승부/모두 OOM {ties}건.",
        "vs_open_pk": "라이브 PK 뷰 열기 →",
        "vs_page_btn": "{name} 상세",
        "vs_tbl_h2": "{NM}개 모델 생성 속도 비교",
        "th_margin": "속도 배율",
        "th_faster": "더 빠른 칩",
        "both_oom": "모두 OOM",
        "only_fit": "단독 실행",
        "tie": "비슷함",
    },
}

PAGE_CSS = """
:root {
  --bg:#ffffff; --surface:#ffffff; --subtle:#f8fafc; --border:#e5e7eb; --border-strong:#cbd5e1;
  --ink:#111827; --ink2:#374151; --muted:#6b7280; --accent:#111827;
  --green:#059669; --green-bg:#ecfdf5; --green-bd:#a7f3d0;
  --blue:#2563eb; --blue-bg:#eff6ff; --blue-bd:#bfdbfe;
  --amber:#d97706; --amber-bg:#fffbeb; --amber-bd:#fde68a;
  --rose:#e11d48; --rose-bg:#fff1f2; --rose-bd:#fecdd3;
  --font:-apple-system,BlinkMacSystemFont,"Inter","SF Pro Text","PingFang SC","Hiragino Sans GB","Hiragino Kaku Gothic ProN","Apple SD Gothic Neo","Segoe UI",Roboto,sans-serif;
  --mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--font);color:var(--ink);background:var(--bg);line-height:1.55;-webkit-font-smoothing:antialiased}
a{color:var(--blue);text-decoration:none}
a:hover{text-decoration:underline}
.topbar{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.94);backdrop-filter:blur(8px);border-bottom:1px solid var(--border)}
.topbar-in{max-width:1160px;margin:0 auto;padding:10px 20px;display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);font-weight:800;font-size:16px;letter-spacing:-.02em}
.brand:hover{text-decoration:none}
.brand-mark{width:26px;height:26px;border-radius:7px;background:#111827;color:#10b981;display:inline-flex;align-items:center;justify-content:center;font-family:var(--mono);font-size:14px;font-weight:800}
.nav{display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;font-weight:600}
.nav a{color:var(--ink2)}
.nav a.active{color:var(--ink);text-decoration:underline;text-underline-offset:4px}
.lang-sw{display:inline-flex;align-items:center;gap:2px;padding:2px;border-radius:8px;border:1px solid var(--border);background:var(--subtle)}
.lang-sw a{padding:3px 7px;border-radius:6px;font-size:11.5px;font-weight:700;color:var(--muted);text-decoration:none}
.lang-sw a:hover{color:var(--ink);text-decoration:none}
.lang-sw a.cur{background:#fff;color:var(--ink);box-shadow:0 1px 2px rgba(0,0,0,.06)}
.btn{display:inline-flex;align-items:center;gap:6px;padding:7px 12px;border-radius:8px;border:1px solid var(--border-strong);background:var(--surface);color:var(--ink);font-size:13px;font-weight:600;cursor:pointer;text-decoration:none}
.btn:hover{background:var(--subtle);text-decoration:none}
.btn-dark{background:#111827;color:#fff;border-color:#111827}
.btn-dark:hover{background:#1f2937;color:#fff}
.btn-star{background:var(--amber-bg);color:var(--ink);border-color:var(--amber-bd)}
.btn-star:hover{background:var(--amber-bg);border-color:var(--amber)}
.star-glyph{color:var(--amber);line-height:1}
.wrap{max-width:1160px;margin:0 auto;padding:28px 20px 64px}
.crumb{font-size:12px;color:var(--muted);margin-bottom:10px;display:flex;gap:6px;flex-wrap:wrap}
h1{font-size:clamp(24px,3.2vw,34px);line-height:1.2;letter-spacing:-.025em;margin:0 0 10px}
h2{font-size:20px;letter-spacing:-.015em;margin:32px 0 12px;padding-bottom:6px;border-bottom:1px solid var(--border)}
h3{font-size:15px;margin:18px 0 8px}
.lead{color:var(--ink2);font-size:15px;max-width:860px;margin:0 0 18px}
.hero-actions{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0 22px}
.pill{display:inline-flex;align-items:center;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:700;border:1px solid transparent;white-space:nowrap}
.pill-green{background:var(--green-bg);color:var(--green);border-color:var(--green-bd)}
.pill-blue{background:var(--blue-bg);color:var(--blue);border-color:var(--blue-bd)}
.pill-amber{background:var(--amber-bg);color:var(--amber);border-color:var(--amber-bd)}
.pill-rose{background:var(--rose-bg);color:var(--rose);border-color:var(--rose-bd)}
.pill-gray{background:#f3f4f6;color:#4b5563;border-color:#e5e7eb}
.grid{display:grid;gap:12px;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));margin:16px 0 24px}
.grid-2{display:grid;gap:16px;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));margin:16px 0 24px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:14px 16px}
.stat-k{font-size:11.5px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);font-weight:700}
.stat-v{font-size:20px;font-weight:800;margin-top:4px;font-family:var(--mono)}
.stat-s{font-size:12px;color:var(--muted);margin-top:2px}
.table-wrap{overflow-x:auto;border:1px solid var(--border);border-radius:12px;background:var(--surface)}
table{width:100%;border-collapse:collapse;font-size:13.5px}
th,td{padding:10px 12px;border-bottom:1px solid var(--border);text-align:left;vertical-align:top}
th{background:var(--subtle);font-size:12px;font-weight:700;color:var(--ink2);white-space:nowrap}
tr:last-child td{border-bottom:none}
tr.verified-row{background:#f0fdf4}
.num{font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.win{font-weight:800;color:var(--green)}
.oom{font-weight:700;color:var(--rose)}
code,pre{font-family:var(--mono)}
pre{background:#0f172a;color:#e2e8f0;padding:12px 14px;border-radius:10px;overflow-x:auto;font-size:12.5px;line-height:1.5;margin:8px 0}
.inquiry-cta{margin-top:28px}.inquiry-cta .btn{margin:4px 6px 0 0}
.link-row{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.chip-link{display:inline-flex;align-items:center;gap:5px;padding:5px 10px;border-radius:8px;border:1px solid var(--border);background:var(--subtle);color:var(--ink);font-size:12.5px;font-weight:600}
.chip-link:hover{border-color:var(--blue);color:var(--blue);text-decoration:none}
.gotchas{margin:8px 0;padding-left:20px;color:var(--ink2);font-size:13.5px}
.gotchas li{margin:4px 0}
.badge-box{display:flex;flex-direction:column;gap:8px;background:var(--subtle);border:1px solid var(--border);border-radius:12px;padding:14px 16px}
.footer{margin-top:48px;padding-top:20px;border-top:1px solid var(--border);font-size:12.5px;color:var(--muted);display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px}
"""


def _esc(val) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _lp(lang: str, rel_path: str) -> str:
    """Build site-absolute path for a locale. rel_path starts with '/'."""
    assert rel_path.startswith("/")
    return rel_path if lang == "en" else f"/{lang}{rel_path}"


def _jsonld_script(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def _fmt_price(price, lang: str = "en") -> str:
    try:
        p = float(price or 0)
    except (TypeError, ValueError):
        return UI[lang]["undisclosed"]
    if p <= 0:
        return UI[lang]["undisclosed"]
    return f"${p:g}"


def _price_basis_pill(basis: str, lang: str = "en") -> str:
    b = basis or "undisclosed"
    if b == "undisclosed":
        return ""
    lbl = PRICE_BASIS_LABELS[lang].get(b, b)
    cls = PRICE_BASIS_CLASS.get(b, "pill-gray")
    return f' <span class="pill {cls}" style="font-size:10.5px;padding:1px 6px;">{_esc(lbl)}</span>'


def _fmt_price_html(price, basis: str = "undisclosed", lang: str = "en", status: str = "", source_url: str = "", source_label: str = "") -> str:
    txt = _esc(_fmt_price(price, lang))
    if not price or float(price or 0) <= 0:
        return txt
    out = txt + _price_basis_pill(basis, lang)
    if status in ("vendor_bom_est", "channel_est"):
        est_lbl = {"en": "Est.", "zh": "估算", "ja": "推定", "ko": "추정"}[lang]
        out += f' <span class="pill pill-amber" style="font-size:10px;padding:1px 5px;" title="Pending vendor quote confirmation">{_esc(est_lbl)}</span>'
    if source_url and str(source_url).startswith("https://"):
        lbl = source_label or "Ref"
        out += f' <a href="{_esc(source_url)}" target="_blank" rel="noopener nofollow" title="{_esc(lbl)}" style="font-size:11px;text-decoration:none;color:var(--muted);">↗</a>'
    return out


def _fmt_tps(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if f <= 0:
        return "—"
    return f"{f:.2f}" if f < 10 else f"{f:.1f}"


def _q35_pill(status: str, lang: str = "en") -> str:
    lbl = Q35_LABELS[lang].get(status or "", status or "—")
    cls = Q35_CLASS.get(status or "", "pill-gray")
    return f'<span class="pill {cls}">{_esc(lbl)}</span>'


def _tier_pill(tier: str, lang: str = "en") -> str:
    lbl = TIER_LABELS_I18N[lang].get(tier, tier)
    cls = {
        "lab_verified": "pill-green",
        "vendor_reported": "pill-blue",
        "vendor_repo": "pill-blue",
        "community_verified": "pill-green",
        "community_pr": "pill-amber",
        "community_repo": "pill-amber",
        "sim_baseline": "pill-gray",
    }.get(tier, "pill-gray")
    return f'<span class="pill {cls}">{_esc(lbl)}</span>'


def _shields_badge(chip_name: str, model_name: str, speed_text: str, chip_id: str, verified: bool = True, oom: bool = False) -> tuple[str, str]:
    color = "059669" if verified else ("e11d48" if oom else "6b7280")
    msg = urllib.parse.quote(speed_text, safe="").replace("-", "--").replace("_", "__")
    lbl = urllib.parse.quote(f"XChips | {chip_name} × {model_name}", safe="")
    img_url = f"https://img.shields.io/badge/{msg}-{color}?label={lbl}"
    md = f"[![XChips]({img_url})]({SITE_URL}/chips/{chip_id}/)"
    return img_url, md


def _hreflang_tags(rel_path: str) -> str:
    lines = [
        f'<link rel="alternate" hreflang="{HREFLANG[lc]}" href="{_esc(SITE_URL + _lp(lc, rel_path))}" />'
        for lc in LOCALES
    ]
    lines.append(f'<link rel="alternate" hreflang="x-default" href="{_esc(SITE_URL + _lp("en", rel_path))}" />')
    return "\n".join(lines)


def _render_shell(lang: str, title: str, description: str, rel_path: str, active_nav: str, body_html: str, jsonld_list=None, keywords: str = "") -> str:
    u = UI[lang]
    canonical = f"{SITE_URL}{_lp(lang, rel_path)}"
    jsonld_html = "\n".join(_jsonld_script(j) for j in (jsonld_list or []))
    kw_meta = f'\n<meta name="keywords" content="{_esc(keywords)}" />' if keywords else ""
    llms_href = "/zh/llms.txt" if lang == "zh" else "/llms.txt"

    nav_items = [
        (_lp(lang, "/"), u["nav_home"], "home"),
        (_lp(lang, "/chips/"), u["nav_chips"], "chips"),
        (_lp(lang, "/models/"), u["nav_models"], "models"),
        (_lp(lang, "/vs/"), u["nav_vs"], "vs"),
        (llms_href, "llms.txt", "llms"),
    ]
    nav_html = "".join(
        f'<a href="{href}" class="{"active" if key == active_nav else ""}">{_esc(label)}</a>'
        for href, label, key in nav_items
    )
    lang_sw = "".join(
        f'<a href="{_esc(_lp(lc, rel_path))}" class="{"cur" if lc == lang else ""}" hreflang="{HREFLANG[lc]}">{LOCALE_LABEL[lc]}</a>'
        for lc in LOCALES
    )

    return f"""<!DOCTYPE html>
<html lang="{HTML_LANG[lang]}">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{_esc(title)}</title>
<meta name="description" content="{_esc(description)}" />{kw_meta}
<link rel="canonical" href="{_esc(canonical)}" />
{_hreflang_tags(rel_path)}
<link rel="icon" type="image/svg+xml" href="/favicon.svg" />
<meta property="og:type" content="website" />
<meta property="og:site_name" content="XChips" />
<meta property="og:url" content="{_esc(canonical)}" />
<meta property="og:title" content="{_esc(title)}" />
<meta property="og:description" content="{_esc(description)}" />
<meta property="og:image" content="{SITE_URL}/og-card.png" />
<meta name="twitter:card" content="summary_large_image" />
<meta name="twitter:title" content="{_esc(title)}" />
<meta name="twitter:description" content="{_esc(description)}" />
<meta name="twitter:image" content="{SITE_URL}/og-card.png" />
{jsonld_html}
{GA_SNIPPET}
<style>{PAGE_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-in">
    <a class="brand" href="{_lp(lang, '/')}"><span class="brand-mark">X</span><span>XChips</span></a>
    <nav class="nav">
      {nav_html}
      <div class="lang-sw" aria-label="Language">{lang_sw}</div>
      <a class="btn btn-star" href="{_esc(GITHUB_URL)}" target="_blank" rel="noopener"><span class="star-glyph" aria-hidden="true">★</span> {_esc(u["cta_star_github"])}</a>
      <a class="btn btn-dark" href="{_esc(GITHUB_URL)}" target="_blank" rel="noopener">{_esc(u["cta_submit_board"])}</a>
    </nav>
  </div>
</header>
<main class="wrap">
{body_html}
<footer class="footer">
  <div><strong>XChips (xchips.org)</strong> — {_esc(u["footer_tag"])}</div>
  <div>
    <a href="{_lp(lang, '/')}">{_esc(u["footer_lb"])}</a> ·
    <a href="{_lp(lang, '/chips/')}">{_esc(u["nav_chips"])}</a> ·
    <a href="{_lp(lang, '/models/')}">{_esc(u["nav_models"])}</a> ·
    <a href="{_lp(lang, '/vs/')}">{_esc(u["nav_vs"])}</a> ·
    <a href="{llms_href}">llms.txt</a> ·
    <a href="/data/arena_bundle.json">JSON API</a> ·
    <a href="{_esc(GITHUB_URL)}" target="_blank" rel="noopener">{_esc(u["footer_pr"])}</a>
  </div>
</footer>
</main>
</body>
</html>
"""


def _write_favicon():
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
  <rect x="4" y="4" width="56" height="56" rx="14" fill="#111827"/>
  <rect x="12" y="12" width="40" height="40" rx="8" fill="none" stroke="#10b981" stroke-width="2.5" opacity="0.55"/>
  <path d="M21 20 L32 32 L43 20 M21 44 L32 32 L43 44" fill="none" stroke="#ffffff" stroke-width="5.2" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="32" cy="32" r="3.2" fill="#10b981"/>
  <g stroke="#10b981" stroke-width="2.5" stroke-linecap="round">
    <line x1="22" y1="6" x2="22" y2="10"/><line x1="32" y1="6" x2="32" y2="10"/><line x1="42" y1="6" x2="42" y2="10"/>
    <line x1="22" y1="54" x2="22" y2="58"/><line x1="32" y1="54" x2="32" y2="58"/><line x1="42" y1="54" x2="42" y2="58"/>
  </g>
</svg>
"""
    (DOCS_DIR / "favicon.svg").write_text(svg, encoding="utf-8")


def _load_font(size: int, bold: bool = False):
    from PIL import ImageFont

    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/SFNS.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/Helvetica.ttc",
            "/System/Library/Fonts/SFNS.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
    )
    for path in candidates:
        if pathlib.Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def _write_og_card(ov_stats: dict):
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return False

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#0b1120")
    draw = ImageDraw.Draw(img)

    for x in range(0, W, 48):
        draw.line([(x, 0), (x, H)], fill="#141e33", width=1)
    for y in range(0, H, 48):
        draw.line([(0, y), (W, y)], fill="#141e33", width=1)

    draw.rectangle([(0, 0), (W, 8)], fill="#10b981")

    f_pill = _load_font(20, bold=True)
    f_title = _load_font(58, bold=True)
    f_sub = _load_font(27, bold=False)
    f_card_k = _load_font(18, bold=True)
    f_card_v = _load_font(40, bold=True)
    f_card_s = _load_font(19, bold=False)
    f_foot = _load_font(21, bold=False)

    pill_txt = "XCHIPS.ORG  ·  OPEN EDGE AI BENCHMARK"
    pb = draw.textbbox((0, 0), pill_txt, font=f_pill)
    pill_w = (pb[2] - pb[0]) + 44
    draw.rounded_rectangle([(64, 52), (64 + pill_w, 96)], radius=22, fill="#064e3b", outline="#10b981", width=2)
    draw.text((86, 62), pill_txt, fill="#6ee7b7", font=f_pill)

    draw.text((64, 126), "XChips — Edge AI Chip Speed", fill="#ffffff", font=f_title)
    draw.text((64, 194), "& Score Leaderboard", fill="#34d399", font=f_title)
    draw.text(
        (64, 278),
        f"{ov_stats['total_chips']} Edge SoCs × {ov_stats['total_models']} LLMs  ·  "
        f"{ov_stats['total_submissions']} Verified Benchmarks  ·  2.00% MAPE Roofline",
        fill="#cbd5e1",
        font=f_sub,
    )

    ax_cell = arena.get_cell_detail("ax8860", "qwen35_08b")
    m6_cell = arena.get_cell_detail("apple_m6", "qwen35_2b")
    rk_cell = arena.get_cell_detail("rk3562", "edge_v23_03b_dualffn")
    ax_tps = ax_cell["recipes"][0]["decode_tps"] if ax_cell.get("recipes") else 0
    m6_tps = m6_cell["recipes"][0]["decode_tps"] if m6_cell.get("recipes") else 0
    rk_tps = rk_cell["recipes"][0]["decode_tps"] if rk_cell.get("recipes") else 0

    cards = [
        ("AX8860 × Qwen3.5-0.8B", f"{ax_tps:.1f} tok/s", "Verified NPU · Native Hybrid"),
        ("Apple M6 × Qwen3.5-2B", f"{m6_tps:.1f} tok/s", "Lab Verified · MLX + MTP"),
        ("RK3562 ($5) × 0.3B Omni", f"{rk_tps:.1f} tok/s", "Lab Verified · 7.2x Speedup"),
    ]
    cx = 64
    cw = 342
    for title_c, val_c, sub_c in cards:
        draw.rounded_rectangle([(cx, 348), (cx + cw, 514)], radius=16, fill="#111c32", outline="#26344d", width=2)
        draw.text((cx + 22, 370), title_c, fill="#94a3b8", font=f_card_k)
        draw.text((cx + 22, 404), val_c, fill="#ffffff", font=f_card_v)
        draw.text((cx + 22, 466), sub_c, fill="#34d399", font=f_card_s)
        cx += cw + 23

    draw.line([(64, 554), (W - 64, 554)], fill="#1e293b", width=2)
    draw.text(
        (64, 574),
        "Qwen3.5 GatedDeltaNet NPU Matrix  ·  Gemma 4 E2B  ·  35B MoE  ·  EN / 中文 / 日本語 / 한국어",
        fill="#94a3b8",
        font=f_foot,
    )

    out_path = DOCS_DIR / "og-card.png"
    img.save(out_path, format="PNG", optimize=True)
    return True


def _write_robots():
    robots = f"""User-agent: *
Allow: /

User-agent: GPTBot
Allow: /

User-agent: OAI-SearchBot
Allow: /

User-agent: ClaudeBot
Allow: /

User-agent: PerplexityBot
Allow: /

User-agent: Google-Extended
Allow: /

Sitemap: {SITE_URL}/sitemap.xml
"""
    (DOCS_DIR / "robots.txt").write_text(robots, encoding="utf-8")


def _write_llms_txt(chips, models, ov_stats, lb_by_model):
    q35_groups = {k: [] for k in arena.VALID_QWEN35_NPU_STATUSES}
    for c in chips:
        st = (c.get("usage") or {}).get("qwen35_npu_status", "nda_unverified")
        q35_groups.setdefault(st, []).append(c["name"])

    headline_models = [
        "qwen35_08b",
        "qwen35_2b",
        "qwen35_4b",
        "qwen35_35b_a3b",
        "gemma4_e2b",
        "qwen3_4b",
        "qwen25_15b",
        "edge_v23_03b_dualffn",
    ]
    model_map = {m["id"]: m for m in models}

    # English llms.txt
    lines = [
        "# XChips — Edge AI Chip Speed & Score Benchmark",
        "",
        f"> Canonical URL: {SITE_URL}/",
        f"> Multilingual Editions: {SITE_URL}/ (EN) · {SITE_URL}/zh/ (中文) · {SITE_URL}/ja/ (日本語) · {SITE_URL}/ko/ (한국어)",
        f"> Chinese GEO Index: {SITE_URL}/zh/llms.txt",
        f"> Raw JSON Dataset: {SITE_URL}/data/arena_bundle.json",
        f"> Source Repository: {GITHUB_URL}",
        "",
        "XChips is an open, physics-calibrated edge AI inference benchmark covering "
        f"{ov_stats['total_chips']} edge SoCs, NPU coprocessors, and unified-memory accelerators across "
        f"{ov_stats['total_models']} models ({ov_stats['total_cells']} hardware × model cells) with "
        f"{ov_stats['total_submissions']} verified recipes across {ov_stats['verified_chips_count']} chips.",
        "",
        "## Core Methodology & Provenance Guarantees",
        "- Roofline physics model calibrated against real lab hardware anchors to 2.00% MAPE (`python3 sim.py --calibrate`).",
        "- Unified 0.85 RAM OOM cap across simulation and community submission validation.",
        "- Strict provenance separation (`lab_verified`, `vendor_reported`, `vendor_repo`, `community_verified`, `community_pr`, `community_repo` vs `sim_baseline`).",
        "- Multi-hub reproducibility: 100% of verified submissions carry `https://` links (ModelScope, HuggingFace, GitHub, Modelers, Gitee), `repro_cmd`, and `parity` checks.",
        "- Tracks `Qwen3.5` Hybrid GatedDeltaNet NPU vs CPU fallback reality.",
        "",
        "## Verified Highlights by Headline Model",
    ]
    for mid in headline_models:
        m = model_map.get(mid)
        if not m:
            continue
        lb = lb_by_model[mid]
        verified = sorted([e for e in lb["entries"] if e["verification_tier"] != "sim_baseline"], key=lambda e: -float(e["decode_tps"]))
        lines.append(f"### {m['name']} ({SITE_URL}/models/{mid}/)")
        for e in verified[:8]:
            cc = f" ({e['chip_count']}x)" if e.get("chip_count", 1) > 1 else ""
            eng = (e.get("best_recipe") or {}).get("engine", "")
            lines.append(
                f"- {e['chip']['name']}{cc}: {e['decode_tps']} tok/s | "
                f"Tier: {e['verification_tier']} | Engine: {eng} | Price: {_fmt_price(e['effective_price_usd'], 'en')} | "
                f"{SITE_URL}/chips/{e['chip_id']}/"
            )
        lines.append("")

    lines.extend([
        "## Qwen3.5 GatedDeltaNet NPU Support Summary ({NC} Chips)",
        f"- Verified Native NPU / GPU ({len(q35_groups['verified_native'])}): " + ", ".join(q35_groups["verified_native"]),
        f"- Partial / Constrained ({len(q35_groups['partial_constrained'])}): " + ", ".join(q35_groups["partial_constrained"]),
        f"- CPU / GPU Fallback Only ({len(q35_groups['cpu_gpu_only'])}): " + ", ".join(q35_groups["cpu_gpu_only"]),
        f"- Unsupported on NPU ({len(q35_groups['unsupported'])}): " + ", ".join(q35_groups["unsupported"]),
        f"- NDA / Unverified ({len(q35_groups['nda_unverified'])}): " + ", ".join(q35_groups["nda_unverified"]),
        "",
        "## Site Sections & Head-to-Head Comparisons",
        f"- Interactive App: {SITE_URL}/",
        f"- All {{NC}} Chips Directory: {SITE_URL}/chips/",
        f"- All {{NM}} Models Directory: {SITE_URL}/models/",
        f"- Head-to-Head Comparisons: {SITE_URL}/vs/",
    ])
    for slug, _a, _b, label in VS_PAIRS:
        lines.append(f"- {label}: {SITE_URL}/vs/{slug}/")
    lines.append("")
    (DOCS_DIR / "llms.txt").write_text("\n".join(lines), encoding="utf-8")

    # Chinese zh/llms.txt
    zh_lines = [
        "# XChips — 开源端侧 AI 芯片推理速度与综合榜",
        "",
        f"> 中文主页：{SITE_URL}/zh/",
        f"> 多语版本：{SITE_URL}/ (EN) · {SITE_URL}/zh/ (中文) · {SITE_URL}/ja/ (日本語) · {SITE_URL}/ko/ (한국어)",
        f"> 原始 JSON 数据集：{SITE_URL}/data/arena_bundle.json",
        f"> 开源仓库：{GITHUB_URL}",
        "",
        f"XChips 是开源、物理校准的端侧 AI 芯片大模型推理基准，覆盖 {ov_stats['total_chips']} 款端侧 SoC/NPU 与桌面统一内存芯片 × "
        f"{ov_stats['total_models']} 款模型（共 {ov_stats['total_cells']} 个硬件×模型单元），收录 {ov_stats['total_submissions']} 条带复现命令与外链的实测数据（覆盖 {ov_stats['verified_chips_count']} 款芯片），Roofline 物理仿真误差 2.00% MAPE。",
        "",
        "## 核心方法论与防幻觉保障",
        "- Roofline 屋顶线物理模型与实机实测锚点校准至 2.00% MAPE，统一执行 0.85 内存 OOM 上限校验。",
        "- 严格区分实机实测（lab_verified）、厂商实测（vendor_reported）、厂商仓库（vendor_repo）、社区实测（community_verified）与理论仿真（sim_baseline），永不混排。",
        "- 100% 实测记录附带可复现命令、精度校验说明以及 ModelScope（魔搭）/ HuggingFace / GitHub / 魔乐 Modelers / Gitee 合法 `https://` 链接。",
        "- 逐芯片追踪 Qwen3.5 混合 GatedDeltaNet 架构的真实 NPU 支持度（区分原生 NPU、受限支持、仅 CPU/GPU 回退与不支持）。",
        "",
        "## 核心模型实测速览",
    ]
    for mid in headline_models:
        m = model_map.get(mid)
        if not m:
            continue
        lb = lb_by_model[mid]
        verified = sorted([e for e in lb["entries"] if e["verification_tier"] != "sim_baseline"], key=lambda e: -float(e["decode_tps"]))
        zh_lines.append(f"### {m['name']} ({SITE_URL}/zh/models/{mid}/)")
        for e in verified[:8]:
            cc = f" ({e['chip_count']}卡)" if e.get("chip_count", 1) > 1 else ""
            eng = (e.get("best_recipe") or {}).get("engine", "")
            tlbl = TIER_LABELS_I18N["zh"].get(e["verification_tier"], e["verification_tier"])
            zh_lines.append(
                f"- {e['chip']['name']}{cc}: {e['decode_tps']} tok/s | 来源：{tlbl} | 引擎：{eng} | "
                f"参考价：{_fmt_price(e['effective_price_usd'], 'zh')} | {SITE_URL}/zh/chips/{e['chip_id']}/"
            )
        zh_lines.append("")

    zh_lines.extend([
        "## Qwen3.5 GatedDeltaNet {NC} 款芯片 NPU 支持汇总",
        f"- 原生 NPU / GPU 已验证 ({len(q35_groups['verified_native'])})：" + "、".join(q35_groups["verified_native"]),
        f"- 部分受限支持 ({len(q35_groups['partial_constrained'])})：" + "、".join(q35_groups["partial_constrained"]),
        f"- 仅 CPU / GPU 回退 ({len(q35_groups['cpu_gpu_only'])})：" + "、".join(q35_groups["cpu_gpu_only"]),
        f"- NPU 不支持 ({len(q35_groups['unsupported'])})：" + "、".join(q35_groups["unsupported"]),
        f"- NDA / 待验证 ({len(q35_groups['nda_unverified'])})：" + "、".join(q35_groups["nda_unverified"]),
        "",
        "## 中文栏目与热门芯片对比",
        f"- 中文交互榜单：{SITE_URL}/zh/",
        f"- {{NC}} 款芯片目录：{SITE_URL}/zh/chips/",
        f"- {{NM}} 款模型排行：{SITE_URL}/zh/models/",
        f"- 热门芯片对比：{SITE_URL}/zh/vs/",
    ])
    for slug, _a, _b, label in VS_PAIRS:
        zh_lines.append(f"- {label}: {SITE_URL}/zh/vs/{slug}/")
    zh_lines.append("")
    zh_dir = DOCS_DIR / "zh"
    zh_dir.mkdir(parents=True, exist_ok=True)
    (zh_dir / "llms.txt").write_text("\n".join(zh_lines), encoding="utf-8")


def _write_localized_app_entries():
    """Generate docs/{zh,ja,ko}/index.html with native SEO metadata and default locale."""
    base_html = (ROOT / "web" / "arena.html").read_text(encoding="utf-8")
    for lang in ("zh", "ja", "ko"):
        u = UI[lang]
        out_dir = DOCS_DIR / lang
        out_dir.mkdir(parents=True, exist_ok=True)
        h = base_html
        h = h.replace('<html lang="en" data-theme="light">', f'<html lang="{HTML_LANG[lang]}" data-theme="light">', 1)
        h = re.sub(r"<title>.*?</title>", f"<title>{_esc(u['home_title'])}</title>", h, count=1)
        h = re.sub(
            r'<meta name="description" content=".*?" />',
            f'<meta name="description" content="{_esc(u["home_desc"])}" />',
            h,
            count=1,
        )
        h = re.sub(
            r'<meta name="keywords" content=".*?" />',
            f'<meta name="keywords" content="{_esc(u["home_kw"])}" />\n'
            f'<meta name="xchips-lang" content="{lang}" />\n'
            f'<meta name="xchips-base" content="../" />',
            h,
            count=1,
        )
        h = h.replace(
            '<link rel="canonical" href="https://xchips.org/" />',
            f'<link rel="canonical" href="{SITE_URL}/{lang}/" />',
            1,
        )
        h = h.replace(
            '<meta property="og:url" content="https://xchips.org/" />',
            f'<meta property="og:url" content="{SITE_URL}/{lang}/" />',
            1,
        )
        h = re.sub(
            r'<meta property="og:title" content=".*?" />',
            f'<meta property="og:title" content="{_esc(u["home_title"])}" />',
            h,
            count=1,
        )
        h = re.sub(
            r'<meta property="og:description" content=".*?" />',
            f'<meta property="og:description" content="{_esc(u["home_desc"])}" />',
            h,
            count=1,
        )
        h = re.sub(
            r'<meta name="twitter:title" content=".*?" />',
            f'<meta name="twitter:title" content="{_esc(u["home_title"])}" />',
            h,
            count=1,
        )
        h = re.sub(
            r'<meta name="twitter:description" content=".*?" />',
            f'<meta name="twitter:description" content="{_esc(u["home_desc"])}" />',
            h,
            count=1,
        )
        llms_rel = "llms.txt" if lang == "zh" else "../llms.txt"
        noscript_block = (
            "<noscript>\n"
            '    <div style="max-width:860px;margin:24px auto;padding:20px;border:1px solid #e5e7eb;border-radius:12px;font-family:sans-serif;">\n'
            f'      <h1>{_esc(u["home_title"])}</h1>\n'
            f'      <p>{_esc(u["home_desc"])}</p>\n'
            f'      <p><a href="chips/">{_esc(u["nav_chips"])}</a> · <a href="models/">{_esc(u["nav_models"])}</a> · <a href="vs/">{_esc(u["nav_vs"])}</a> · <a href="{llms_rel}">llms.txt</a> · <a href="../data/arena_bundle.json">JSON</a></p>\n'
            "    </div>\n"
            "  </noscript>"
        )
        h = re.sub(r"<noscript>[\s\S]*?</noscript>", lambda _m: noscript_block, h, count=1)
        (out_dir / "index.html").write_text(h, encoding="utf-8")


def _clean_subdir(path: pathlib.Path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def _short_model(name: str) -> str:
    return str(name or "").replace("DualFFN 0.3B + 6L Audio Encoder", "0.3B").split(" (")[0].strip()


# ---------------------------------------------------------------------------
# Programmatic SEO: concise <title> + positive, factual <meta description>
# ---------------------------------------------------------------------------
GITHUB_ISSUES_URL = GITHUB_URL + "/issues"
RUSH_URL = "https://github.com/Shiyao-Huang/rush"
BENCHMARK_ISSUE_TEMPLATE = "benchmark_request.yml"
DEPLOY_ISSUE_TEMPLATE = "edge_model_deployment.yml"

_SEO_DESCRIPTIVE_PAREN = re.compile(
    r"\b(pro|pi|atlas|studio|stacked|npu|halo|extreme|khadas|raspberry|duo|mac|hat|nda)\b", re.I
)


def _seo_chip_name(name: str) -> str:
    """Short chip name for <title>: keep part-number aliases (MT8390, T5000, GB10),
    drop long board lists / descriptors in parentheses (kept in H1/body)."""
    name = str(name or "").strip()
    m = re.match(r"^(.*?)\s*\((.*)\)\s*$", name)
    if not m:
        return name
    base, inner = m.group(1).strip(), m.group(2).strip()
    if re.search(r"\bNDA\b", inner, re.I):
        return base
    keep = []
    for part in re.split(r"\s*[/,]\s*", inner):
        p2 = re.sub(r"\b\d+\s*GB\b", "", part, flags=re.I).strip()
        if not p2:
            continue
        if " " not in p2 and re.search(r"\d", p2) and not _SEO_DESCRIPTIVE_PAREN.search(p2) and not re.fullmatch(r"\d+c", p2):
            keep.append(p2)
        elif re.search(r"raspberry pi|snapdragon|sunrise", p2, re.I) and len(p2) <= 24:
            keep.append(p2)
    return f"{base} ({' / '.join(keep)})" if keep else base


def _seo_has_price(c) -> bool:
    try:
        return float(c.get("price_usd") or 0) > 0
    except (TypeError, ValueError):
        return False


def _seo_price_is_est(c) -> bool:
    return c.get("price_status", "") in ("vendor_bom_est", "channel_est")


_SEO_CHIP_SUFFIX = {
    "en": [" LLM tok/s, Price & TDP | XChips", " LLM tok/s, TDP & Specs | XChips", " LLM tok/s & TDP | XChips", " LLM tok/s | XChips"],
    "zh": [" 大模型 tok/s、价格与功耗 TDP | XChips", " 大模型 tok/s、功耗 TDP 与规格 | XChips", " 大模型 tok/s 与 TDP | XChips", " tok/s | XChips"],
    "ja": [" LLM tok/s・価格・TDP | XChips", " LLM tok/s・TDP・仕様 | XChips", " LLM tok/s・TDP | XChips", " tok/s | XChips"],
    "ko": [" LLM tok/s, 가격 & TDP | XChips", " LLM tok/s, TDP & 스펙 | XChips", " LLM tok/s & TDP | XChips", " tok/s | XChips"],
}


def _seo_chip_title(c, lang: str) -> str:
    sufs = _SEO_CHIP_SUFFIX[lang]
    order = [0, 1, 2, 3] if _seo_has_price(c) else [1, 2, 3]
    short = _seo_chip_name(c["name"])
    names = [short]
    vendor = str(c.get("vendor", "") or "")
    if vendor and short.startswith(vendor + " "):
        names.append(short[len(vendor):].strip())
    for nm in names:
        for i in order:
            t = nm + sufs[i]
            if len(t) <= 60:
                return t
    return names[-1] + sufs[order[-1]]


_SEO_VS_SUFFIX = {
    "en": [" LLM tok/s & Bandwidth Compared | XChips", " LLM tok/s Compared | XChips", " Compared | XChips"],
    "zh": [" 大模型 tok/s 与内存带宽对比 | XChips", " 大模型 tok/s 对比 | XChips", " 对比 | XChips"],
    "ja": [" LLM tok/s・メモリ帯域の比較 | XChips", " LLM tok/s 比較 | XChips", " 比較 | XChips"],
    "ko": [" LLM tok/s & 메모리 대역폭 비교 | XChips", " LLM tok/s 비교 | XChips", " 비교 | XChips"],
}


def _seo_vs_title(label: str, lang: str) -> str:
    for suf in _SEO_VS_SUFFIX[lang]:
        t = f"{label}{suf}"
        if len(t) <= 65:
            return t
    return f"{label} | XChips"


def _seo_num(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if f > 0 else None


def _seo_model_label(m) -> str:
    return _short_model(m.get("name", "")).strip()


def _seo_speed_fact(cid: str, models, lb_by_model):
    """Return (model_label, tps, verified) for Qwen3.5-2B, else the best verified entry."""
    q = None
    if "qwen35_2b" in lb_by_model:
        q = next((e for e in lb_by_model["qwen35_2b"]["entries"] if e["chip_id"] == cid), None)
    qm = next((m for m in models if m["id"] == "qwen35_2b"), None)
    if q and qm and not q["oom"] and q["verification_tier"] != "sim_baseline":
        return _seo_model_label(qm), float(q["decode_tps"]), True
    best = None
    for m in models:
        e = next((x for x in lb_by_model[m["id"]]["entries"] if x["chip_id"] == cid), None)
        if e and not e["oom"] and e["verification_tier"] != "sim_baseline":
            if best is None or float(e["decode_tps"]) > best[1]:
                best = (_seo_model_label(m), float(e["decode_tps"]), True)
    if best:
        return best
    if q and qm and not q["oom"] and float(q["decode_tps"]) > 0:
        return _seo_model_label(qm), float(q["decode_tps"]), False
    return None


_SEO_DESC = {
    "en": {
        "sep": ", ", "colon": ": ", "end": ".",
        "bw": "{v} GB/s memory bandwidth", "tops": "{v} TOPS INT8 NPU", "ram": "{v} GB RAM",
        "tdp": "{v} W TDP", "price": "price ${v}", "price_est": "est. price ${v}",
        "ver": "{m} {t} tok/s decode (verified)", "roof": "{m} ~{t} tok/s decode (Roofline estimate)",
        "q35": {"verified_native": "Qwen3.5 runs natively on the NPU/GPU", "cpu_gpu_only": "Qwen3.5 runs on CPU/GPU",
                "partial_constrained": "Qwen3.5 has partial NPU support", "unsupported": "Qwen3.5 runs via CPU fallback"},
        "vs_bw": "memory bandwidth {a} vs {b} GB/s", "vs_price": "price {a} vs {b}",
        "vs_tdp": "TDP {a} vs {b} W", "vs_speed": "Qwen3.5-2B decode {a} vs {b}",
        "vs_verdict": "decode-speed tally across {n} models: {la} {wa} · {lb} {wb}",
    },
    "zh": {
        "sep": "，", "colon": "：", "end": "。",
        "bw": "{v} GB/s 内存带宽", "tops": "{v} TOPS INT8 NPU 算力", "ram": "{v} GB 内存",
        "tdp": "{v} W 功耗 TDP", "price": "参考价 ${v}", "price_est": "估算价 ${v}",
        "ver": "{m} 实测解码 {t} tok/s", "roof": "{m} Roofline 估算解码约 {t} tok/s",
        "q35": {"verified_native": "Qwen3.5 已验证可原生运行于 NPU/GPU", "cpu_gpu_only": "Qwen3.5 在 CPU/GPU 上运行",
                "partial_constrained": "Qwen3.5 部分支持 NPU", "unsupported": "Qwen3.5 回退到 CPU 运行"},
        "vs_bw": "内存带宽 {a} vs {b} GB/s", "vs_price": "参考价 {a} vs {b}",
        "vs_tdp": "功耗 TDP {a} vs {b} W", "vs_speed": "Qwen3.5-2B 解码 {a} vs {b}",
        "vs_verdict": "{n} 款模型解码速度对比：{la} 胜 {wa} · {lb} 胜 {wb}",
    },
    "ja": {
        "sep": "、", "colon": "：", "end": "。",
        "bw": "メモリ帯域 {v} GB/s", "tops": "NPU {v} TOPS INT8", "ram": "メモリ {v} GB",
        "tdp": "TDP {v} W", "price": "価格 ${v}", "price_est": "推定価格 ${v}",
        "ver": "{m} 実測デコード {t} tok/s", "roof": "{m} デコード約 {t} tok/s（Roofline 推定）",
        "q35": {"verified_native": "Qwen3.5 は NPU/GPU でネイティブ動作を検証済み", "cpu_gpu_only": "Qwen3.5 は CPU/GPU で動作",
                "partial_constrained": "Qwen3.5 の NPU 対応は一部", "unsupported": "Qwen3.5 は CPU フォールバックで動作"},
        "vs_bw": "メモリ帯域 {a} vs {b} GB/s", "vs_price": "価格 {a} vs {b}",
        "vs_tdp": "TDP {a} vs {b} W", "vs_speed": "Qwen3.5-2B デコード {a} vs {b}",
        "vs_verdict": "{n} モデルのデコード速度比較：{la} {wa} 勝 · {lb} {wb} 勝",
    },
    "ko": {
        "sep": ", ", "colon": ": ", "end": ".",
        "bw": "{v} GB/s 메모리 대역폭", "tops": "{v} TOPS INT8 NPU", "ram": "{v} GB 메모리",
        "tdp": "{v} W TDP", "price": "가격 ${v}", "price_est": "추정 가격 ${v}",
        "ver": "{m} 실측 디코드 {t} tok/s", "roof": "{m} 디코드 약 {t} tok/s (Roofline 추정)",
        "q35": {"verified_native": "Qwen3.5 NPU/GPU 네이티브 실행 검증됨", "cpu_gpu_only": "Qwen3.5는 CPU/GPU에서 실행",
                "partial_constrained": "Qwen3.5 NPU 부분 지원", "unsupported": "Qwen3.5는 CPU 폴백으로 실행"},
        "vs_bw": "메모리 대역폭 {a} vs {b} GB/s", "vs_price": "가격 {a} vs {b}",
        "vs_tdp": "TDP {a} vs {b} W", "vs_speed": "Qwen3.5-2B 디코드 {a} vs {b}",
        "vs_verdict": "{n}개 모델 디코드 속도 비교: {la} {wa}승 · {lb} {wb}승",
    },
}


def _seo_price_txt(c, lang: str, with_label: bool = True) -> str:
    v = f"{float(c['price_usd']):g}"
    if not with_label:
        return f"${v}"
    key = "price_est" if _seo_price_is_est(c) else "price"
    return _SEO_DESC[lang][key].format(v=v)


def _seo_chip_desc(c, lang: str, q35: str, models, lb_by_model) -> str:
    d = _SEO_DESC[lang]
    facts = []
    bw = _seo_num(c.get("mem_bw_eff_gbs"))
    if bw:
        facts.append(d["bw"].format(v=f"{bw:g}"))
    tops = _seo_num(c.get("npu_tops_int8"))
    if tops:
        facts.append(d["tops"].format(v=f"{tops:g}"))
    ram = _seo_num(c.get("ram_gb_default"))
    if ram:
        facts.append(d["ram"].format(v=f"{ram:g}"))
    tdp = _seo_num(c.get("tdp_w"))
    if tdp:
        facts.append(d["tdp"].format(v=f"{tdp:g}"))
    if _seo_has_price(c):
        facts.append(_seo_price_txt(c, lang))
    sp = _seo_speed_fact(c["id"], models, lb_by_model)
    if sp:
        facts.append(d["ver" if sp[2] else "roof"].format(m=sp[0], t=_fmt_tps(sp[1])))
    q = d["q35"].get(q35 or "")
    if q:
        facts.append(q)
    disp = re.sub(r"\s*\([^)]*\bNDA\b[^)]*\)", "", c["name"]).strip()
    return f"{disp}{d['colon']}{d['sep'].join(facts)}{d['end']}"


def _seo_entry(cid, mid, lb_by_model):
    if mid not in lb_by_model:
        return None
    return next((e for e in lb_by_model[mid]["entries"] if e["chip_id"] == cid), None)


def _seo_vs_desc(ca, cb, label_a, label_b, lang, models, lb_by_model, wins_a, wins_b) -> str:
    d = _SEO_DESC[lang]
    facts = []
    bwa, bwb = _seo_num(ca.get("mem_bw_eff_gbs")), _seo_num(cb.get("mem_bw_eff_gbs"))
    if bwa and bwb:
        facts.append(d["vs_bw"].format(a=f"{bwa:g}", b=f"{bwb:g}"))
    if _seo_has_price(ca) and _seo_has_price(cb):
        facts.append(d["vs_price"].format(a=_seo_price_txt(ca, lang, False), b=_seo_price_txt(cb, lang, False)))
    ta, tb = _seo_num(ca.get("tdp_w")), _seo_num(cb.get("tdp_w"))
    if ta and tb:
        facts.append(d["vs_tdp"].format(a=f"{ta:g}", b=f"{tb:g}"))
    ea, eb = _seo_entry(ca["id"], "qwen35_2b", lb_by_model), _seo_entry(cb["id"], "qwen35_2b", lb_by_model)
    if ea and eb:
        sa = "OOM" if ea["oom"] else f"{_fmt_tps(ea['decode_tps'])} tok/s"
        sb = "OOM" if eb["oom"] else f"{_fmt_tps(eb['decode_tps'])} tok/s"
        facts.append(d["vs_speed"].format(a=sa, b=sb))
    facts.append(d["vs_verdict"].format(n=len(models), la=label_a, lb=label_b, wa=wins_a, wb=wins_b))
    label_a = re.sub(r"\s*\([^)]*\bNDA\b[^)]*\)", "", label_a).strip()
    label_b = re.sub(r"\s*\([^)]*\bNDA\b[^)]*\)", "", label_b).strip()
    return f"{label_a} vs {label_b}{d['colon']}{d['sep'].join(facts)}{d['end']}"


_SEO_CTA = {
    "en": {
        "h2": "Need a verified benchmark or an on-device model for {name}?",
        "bench_h3": "Submit a board or request a verified benchmark",
        "bench_p": "Have {name} hardware, or want an independent llama-bench / NPU run on it? Open a structured GitHub issue with the board, model, quantization and raw output. Silicon vendors can also request data calibration.",
        "bench_btn": "Open a benchmark request",
        "rush_h3": "On-device voice / omni model deployment & customization",
        "rush_p": "Rush is an Apache-2.0 family of native full-duplex speech and omni models (0.3B–4B) built for edge devices. Ask about porting, quantization or custom models for {name}.",
        "rush_btn": "Rush on GitHub",
        "rush_btn2": "Ask about deployment",
    },
    "zh": {
        "h2": "需要 {name} 的实测数据或端侧模型落地？",
        "bench_h3": "提交开发板 / 申请定向实测",
        "bench_p": "手上有 {name} 硬件，或希望获得独立的 llama-bench / NPU 实测？在 GitHub Issue 中填写板卡、模型、量化方式和原始输出即可。芯片厂商也可以申请数据校准。",
        "bench_btn": "提交实测需求",
        "rush_h3": "端侧语音 / 全模态模型部署与定制",
        "rush_p": "Rush 是 Apache-2.0 开源的原生全双工语音 / 全模态模型系列（0.3B–4B），面向端侧设备。可咨询在 {name} 上的移植、量化或模型定制。",
        "rush_btn": "查看 Rush（GitHub）",
        "rush_btn2": "咨询部署与定制",
    },
    "ja": {
        "h2": "{name} の実測ベンチマークやオンデバイスモデルが必要ですか？",
        "bench_h3": "ボードの提出・検証済みベンチマークの依頼",
        "bench_p": "{name} のハードウェアをお持ちの方、または独立した llama-bench / NPU 計測をご希望の方は、ボード・モデル・量子化・生の出力を GitHub Issue にご記入ください。半導体ベンダーのデータ校正依頼も受け付けています。",
        "bench_btn": "ベンチマークを依頼する",
        "rush_h3": "オンデバイス音声 / Omni モデルの導入・カスタマイズ",
        "rush_p": "Rush はエッジデバイス向けの Apache-2.0 ネイティブ全二重音声 / Omni モデルシリーズ（0.3B〜4B）です。{name} への移植・量子化・モデルカスタマイズについてご相談ください。",
        "rush_btn": "Rush を GitHub で見る",
        "rush_btn2": "導入について相談する",
    },
    "ko": {
        "h2": "{name}의 검증된 벤치마크나 온디바이스 모델이 필요하신가요?",
        "bench_h3": "보드 제출 / 검증된 벤치마크 요청",
        "bench_p": "{name} 하드웨어를 보유하고 있거나 독립적인 llama-bench / NPU 측정을 원하시면 보드, 모델, 양자화, 원시 출력을 GitHub Issue에 적어 주세요. 반도체 벤더의 데이터 보정 요청도 받습니다.",
        "bench_btn": "벤치마크 요청하기",
        "rush_h3": "온디바이스 음성 / Omni 모델 배포 및 커스터마이징",
        "rush_p": "Rush는 엣지 디바이스를 위한 Apache-2.0 네이티브 풀듀플렉스 음성 / Omni 모델 제품군(0.3B–4B)입니다. {name} 포팅, 양자화, 모델 커스터마이징을 문의하세요.",
        "rush_btn": "GitHub에서 Rush 보기",
        "rush_btn2": "배포 문의하기",
    },
}


def _seo_issue_url(template: str, title: str) -> str:
    return f"{GITHUB_ISSUES_URL}/new?" + urllib.parse.urlencode({"template": template, "title": title})


def _seo_cta_block(lang: str, subject: str, bench_subject: str = "") -> str:
    t = _SEO_CTA[lang]
    bench_url = _seo_issue_url(BENCHMARK_ISSUE_TEMPLATE, f"[Benchmark request] {bench_subject or subject}")
    deploy_url = _seo_issue_url(DEPLOY_ISSUE_TEMPLATE, f"[Model deployment] {subject}")
    return f"""
<section class="inquiry-cta" id="request-benchmark" aria-labelledby="inquiry-cta-h">
<h2 id="inquiry-cta-h">{_esc(t["h2"].format(name=subject))}</h2>
<div class="grid-2">
  <div class="card">
    <h3 style="margin-top:0;">{_esc(t["bench_h3"])}</h3>
    <p style="font-size:13.5px;color:var(--ink2);">{_esc(t["bench_p"].format(name=subject))}</p>
    <a class="btn btn-dark" href="{_esc(bench_url)}" target="_blank" rel="noopener">{_esc(t["bench_btn"])} →</a>
  </div>
  <div class="card">
    <h3 style="margin-top:0;">{_esc(t["rush_h3"])}</h3>
    <p style="font-size:13.5px;color:var(--ink2);">{_esc(t["rush_p"].format(name=subject))}</p>
    <a class="btn" href="{_esc(RUSH_URL)}" target="_blank" rel="noopener">{_esc(t["rush_btn"])}</a>
    <a class="btn" href="{_esc(deploy_url)}" target="_blank" rel="noopener">{_esc(t["rush_btn2"])} →</a>
  </div>
</div>
</section>
"""


def _seo_model_desc(m, lang: str, fp, n_chips: int, n_verified: int, oom_count: int) -> str:
    """Factual model-page description: params, active params, Q4 RSS, Roofline framing, OOM count."""
    label = _short_model(m.get("name", ""))
    tot = m.get("total_params_b")
    act = m.get("active_params_b")
    rss_gb = fp["rss_mb"] / 1024.0
    sparse = m.get("architecture") in ("sparse_moe_hybrid", "sparse_moe_gqa")
    if lang == "zh":
        params = f"{tot}B 总参数 / {act}B 激活" if sparse else f"{tot}B 参数"
        ver = f"，{n_verified} 款芯片有实测" if n_verified else "，目前为 Roofline 模拟估算"
        return f"{label}：{params}，Q4 约 {rss_gb:.1f} GB 内存占用。{n_chips} 款端侧芯片的 decode tok/s 排行{ver}；{oom_count} 款芯片内存不足（OOM）。XChips."
    if lang == "ja":
        params = f"総 {tot}B / アクティブ {act}B" if sparse else f"{tot}B パラメータ"
        ver = f"、{n_verified} チップで実測あり" if n_verified else "、現在は Roofline シミュレーション推定"
        return f"{label}：{params}、Q4 メモリ使用量 約 {rss_gb:.1f} GB。{n_chips} 種のエッジチップの decode tok/s 順位{ver}。{oom_count} チップはメモリ不足（OOM）。XChips."
    if lang == "ko":
        params = f"총 {tot}B / 활성 {act}B" if sparse else f"{tot}B 파라미터"
        ver = f", {n_verified}개 칩 실측 포함" if n_verified else ", 현재 Roofline 시뮬레이션 추정치"
        return f"{label}: {params}, Q4 메모리 사용량 약 {rss_gb:.1f} GB. {n_chips}개 엣지 칩 decode tok/s 순위{ver}. {oom_count}개 칩은 메모리 부족(OOM). XChips."
    params = f"{tot}B total / {act}B active" if sparse else f"{tot}B params"
    ver = f", {n_verified} chips with verified runs" if n_verified else ", currently Roofline-simulated estimates"
    return f"{label}: {params}, ~{rss_gb:.1f} GB Q4 memory footprint. Decode tok/s leaderboard across {n_chips} edge chips{ver}; {oom_count} chips OOM. XChips."


def _svg_chip_profile_bars(cid: str, models, lb_by_model, lang: str) -> str:
    rows = []
    for m in models:
        e = next(x for x in lb_by_model[m["id"]]["entries"] if x["chip_id"] == cid)
        rows.append((_short_model(m["name"]), 0.0 if e["oom"] else float(e["decode_tps"]), e["verification_tier"], e["oom"]))
    max_v = max([20.0] + [r[1] for r in rows]) * 1.12
    W, pad_l, pad_r, pad_t, row_h = 920, 175, 92, 24, 24
    H = pad_t + len(rows) * row_h + 14
    iw = W - pad_l - pad_r
    parts = [f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block;" role="img" aria-label="Model speed chart">']
    if max_v >= 18:
        fx = pad_l + (15.0 / max_v) * iw
        flbl = {"en": "15 tok/s fluent", "zh": "15 tok/s 流畅线", "ja": "15 tok/s 快適線", "ko": "15 tok/s 쾌적선"}[lang]
        parts.append(f'<line x1="{fx:.1f}" y1="14" x2="{fx:.1f}" y2="{H-8}" stroke="#059669" stroke-width="1.3" stroke-dasharray="4,3" opacity="0.7"/>')
        parts.append(f'<text x="{fx+4:.1f}" y="13" font-size="10.5" font-weight="600" fill="#059669">{_esc(flbl)}</text>')
    for i, (mlbl, tps, tier, oom) in enumerate(rows):
        y = pad_t + i * row_h
        is_ver = tier != "sim_baseline"
        col = "#059669" if tier == "lab_verified" else ("#2563eb" if is_ver else "#94a3b8")
        parts.append(f'<text x="{pad_l-10}" y="{y+14}" text-anchor="end" font-size="11.5" font-weight="{"700" if is_ver else "500"}" fill="#111827">{_esc(mlbl[:22])}</text>')
        if oom:
            parts.append(f'<rect x="{pad_l}" y="{y+3}" width="44" height="15" rx="4" fill="#fff1f2" stroke="#fecdd3"/>')
            parts.append(f'<text x="{pad_l+22}" y="{y+14}" text-anchor="middle" font-size="10.5" font-weight="700" fill="#e11d48">OOM</text>')
        else:
            bw = max(4.0, (tps / max_v) * iw)
            fill = f'fill="{col}" opacity="0.9"' if is_ver else f'fill="{col}" fill-opacity="0.24" stroke="{col}" stroke-width="1.1" stroke-dasharray="3,2"'
            parts.append(f'<rect x="{pad_l}" y="{y+3}" width="{bw:.1f}" height="15" rx="4" {fill}/>')
            parts.append(f'<text x="{pad_l+bw+7:.1f}" y="{y+14}" font-size="11" font-weight="700" font-family="monospace" fill="#111827">{_fmt_tps(tps)} tok/s</text>')
    parts.append("</svg>")
    return f'<div class="card" style="margin-bottom:18px;">{"".join(parts)}</div>'


def _svg_model_top_bars(entries, lang: str) -> str:
    valid = [e for e in entries if not e["oom"] and float(e["decode_tps"]) > 0]
    ver = [e for e in valid if e["verification_tier"] != "sim_baseline"]
    sim_only = [e for e in valid if e["verification_tier"] == "sim_baseline"]
    picked = sorted(ver, key=lambda x: -float(x["decode_tps"]))[:12]
    if len(picked) < 10:
        picked += sorted(sim_only, key=lambda x: -float(x["decode_tps"]))[: 12 - len(picked)]
    if not picked:
        return ""
    max_v = max([20.0] + [float(e["decode_tps"]) for e in picked]) * 1.14
    W, pad_l, pad_r, pad_t, row_h = 920, 215, 96, 24, 25
    H = pad_t + len(picked) * row_h + 14
    iw = W - pad_l - pad_r
    parts = [f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block;" role="img" aria-label="Top chips speed chart">']
    if max_v >= 18:
        fx = pad_l + (15.0 / max_v) * iw
        flbl = {"en": "15 tok/s fluent", "zh": "15 tok/s 流畅线", "ja": "15 tok/s 快適線", "ko": "15 tok/s 쾌적선"}[lang]
        parts.append(f'<line x1="{fx:.1f}" y1="14" x2="{fx:.1f}" y2="{H-8}" stroke="#059669" stroke-width="1.3" stroke-dasharray="4,3" opacity="0.7"/>')
        parts.append(f'<text x="{fx+4:.1f}" y="13" font-size="10.5" font-weight="600" fill="#059669">{_esc(flbl)}</text>')
    for i, e in enumerate(picked):
        y = pad_t + i * row_h
        tps = float(e["decode_tps"])
        tier = e["verification_tier"]
        is_ver = tier != "sim_baseline"
        col = "#059669" if tier == "lab_verified" else ("#2563eb" if is_ver else "#94a3b8")
        cc = f" ({e['chip_count']}×)" if e.get("chip_count", 1) > 1 else ""
        cname = (e["chip"]["name"] + cc)[:28]
        bw = max(4.0, (tps / max_v) * iw)
        fill = f'fill="{col}" opacity="0.9"' if is_ver else f'fill="{col}" fill-opacity="0.24" stroke="{col}" stroke-width="1.1" stroke-dasharray="3,2"'
        parts.append(f'<text x="{pad_l-10}" y="{y+15}" text-anchor="end" font-size="11.5" font-weight="{"700" if is_ver else "500"}" fill="#111827">{_esc(cname)}</text>')
        parts.append(f'<rect x="{pad_l}" y="{y+3}" width="{bw:.1f}" height="16" rx="4" {fill}/>')
        parts.append(f'<text x="{pad_l+bw+7:.1f}" y="{y+15}" font-size="11" font-weight="700" font-family="monospace" fill="#111827">{_fmt_tps(tps)} tok/s</text>')
    parts.append("</svg>")
    return f'<div class="card" style="margin-bottom:18px;">{"".join(parts)}</div>'


def _svg_vs_grouped_bars(ca: dict, cb: dict, models, lb_by_model) -> str:
    rows = []
    for m in models:
        ea = next(x for x in lb_by_model[m["id"]]["entries"] if x["chip_id"] == ca["id"])
        eb = next(x for x in lb_by_model[m["id"]]["entries"] if x["chip_id"] == cb["id"])
        va = 0.0 if ea["oom"] else float(ea["decode_tps"])
        vb = 0.0 if eb["oom"] else float(eb["decode_tps"])
        if va > 0 or vb > 0:
            rows.append((_short_model(m["name"]), va, vb))
    if not rows:
        return ""
    max_v = max([20.0] + [max(r[1], r[2]) for r in rows]) * 1.14
    W, pad_l, pad_r, pad_t, row_h = 920, 175, 92, 34, 34
    H = pad_t + len(rows) * row_h + 12
    iw = W - pad_l - pad_r
    parts = [f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block;" role="img" aria-label="Head-to-head speed comparison">']
    parts.append(f'<rect x="{pad_l}" y="6" width="12" height="12" rx="3" fill="#059669"/><text x="{pad_l+17}" y="16" font-size="12" font-weight="700" fill="#111827">{_esc(ca["name"][:32])}</text>')
    parts.append(f'<rect x="{pad_l+290}" y="6" width="12" height="12" rx="3" fill="#2563eb"/><text x="{pad_l+307}" y="16" font-size="12" font-weight="700" fill="#111827">{_esc(cb["name"][:32])}</text>')
    for i, (mlbl, va, vb) in enumerate(rows):
        y = pad_t + i * row_h
        parts.append(f'<text x="{pad_l-10}" y="{y+18}" text-anchor="end" font-size="11.5" font-weight="600" fill="#111827">{_esc(mlbl[:22])}</text>')
        if va > 0:
            wa = max(3.0, (va / max_v) * iw)
            parts.append(f'<rect x="{pad_l}" y="{y+2}" width="{wa:.1f}" height="11" rx="3" fill="#059669" opacity="0.9"/>')
            parts.append(f'<text x="{pad_l+wa+6:.1f}" y="{y+11}" font-size="10.5" font-weight="700" font-family="monospace" fill="#059669">{_fmt_tps(va)}</text>')
        else:
            parts.append(f'<text x="{pad_l+4}" y="{y+11}" font-size="10" font-weight="700" fill="#e11d48">OOM</text>')
        if vb > 0:
            wb = max(3.0, (vb / max_v) * iw)
            parts.append(f'<rect x="{pad_l}" y="{y+16}" width="{wb:.1f}" height="11" rx="3" fill="#2563eb" opacity="0.9"/>')
            parts.append(f'<text x="{pad_l+wb+6:.1f}" y="{y+25}" font-size="10.5" font-weight="700" font-family="monospace" fill="#2563eb">{_fmt_tps(vb)}</text>')
        else:
            parts.append(f'<text x="{pad_l+4}" y="{y+25}" font-size="10" font-weight="700" fill="#e11d48">OOM</text>')
    parts.append("</svg>")
    return f'<div class="card" style="margin-bottom:18px;">{"".join(parts)}</div>'


def _render_links_bar(links) -> str:
    norm = arena.normalize_links(links)
    if not norm:
        return ""
    items = []
    for lk in norm:
        kind = str(lk.get("kind") or "docs").upper()
        label = lk.get("label") or kind
        url = lk.get("url") or ""
        if not url.startswith("https://"):
            continue
        items.append(
            f'<a class="chip-link" href="{_esc(url)}" target="_blank" rel="noopener noreferrer">'
            f'<span class="pill pill-gray">{_esc(kind)}</span> {_esc(label)} ↗</a>'
        )
    return f'<div class="link-row">{"".join(items)}</div>' if items else ""


def _build_chip_pages(lang: str, base_dir: pathlib.Path, chips, models, subs, lb_by_model):
    u = UI[lang]
    chips_dir = base_dir / "chips"
    _clean_subdir(chips_dir)

    subs_by_chip = {}
    for s in subs:
        subs_by_chip.setdefault(s["chip_id"], []).append(s)

    vs_by_chip = {}
    for slug, a_id, b_id, label in VS_PAIRS:
        vs_by_chip.setdefault(a_id, []).append((slug, label))
        vs_by_chip.setdefault(b_id, []).append((slug, label))

    dir_rows = []
    for c in sorted(chips, key=lambda x: (x.get("vendor", ""), x.get("name", ""))):
        cid = c["id"]
        usage = c.get("usage") or {}
        q35 = usage.get("qwen35_npu_status", "nda_unverified")
        c_subs = subs_by_chip.get(cid, [])
        top_q35 = next((e for e in lb_by_model["qwen35_2b"]["entries"] if e["chip_id"] == cid), None)
        q35_2b_txt = "OOM" if (top_q35 and top_q35["oom"]) else (f"{_fmt_tps(top_q35['decode_tps'])} tok/s" if top_q35 else "—")
        row_cls = ' class="verified-row"' if c_subs else ""
        dir_rows.append(
            f"<tr{row_cls}>"
            f'<td><a href="{_lp(lang, f"/chips/{cid}/")}"><strong>{_esc(c["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(c.get("category", ""))}</div></td>'
            f'<td>{_esc(c.get("vendor", ""))}</td>'
            f'<td class="num">{_esc(c.get("ram_gb_default", ""))} GB</td>'
            f'<td class="num">{_esc(c.get("mem_bw_eff_gbs", ""))} GB/s</td>'
            f'<td class="num">{_esc(c.get("npu_tops_int8", 0))} TOPS</td>'
            f'<td class="num">{_fmt_price_html(c.get("price_usd"), c.get("price_basis", "undisclosed"), lang, c.get("price_status", ""), c.get("price_source_url", ""), c.get("price_source_label", ""))}</td>'
            f'<td class="num">{_esc(q35_2b_txt)}</td>'
            f'<td>{_q35_pill(q35, lang)}</td>'
            f'<td class="num">{len(c_subs)}</td>'
            f"</tr>"
        )

    dir_body = f"""
<div class="crumb"><a href="{_lp(lang, '/')}">XChips</a> / <span>{_esc(u["nav_chips"])}</span></div>
<h1>{_esc(u["chips_h1"])}</h1>
<p class="lead">{_esc(u["chips_lead"])}</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="{_lp(lang, '/')}">{_esc(u["btn_open_lb"])}</a>
  <a class="btn" href="{_lp(lang, '/vs/')}">{_esc(u["btn_vs"])}</a>
  <a class="btn" href="{_lp(lang, '/models/')}">{_esc(u["btn_browse_models"])}</a>
</div>
<div class="table-wrap">
  <table>
    <thead>
      <tr>
        <th>{_esc(u["th_chip"])}</th><th>{_esc(u["th_vendor"])}</th><th>{_esc(u["th_ram"])}</th><th>{_esc(u["th_bw"])}</th><th>{_esc(u["th_npu"])}</th><th>{_esc(u["th_price"])}</th><th>Qwen3.5-2B</th><th>{_esc(u["th_q35_npu"])}</th><th>{_esc(u["th_subs"])}</th>
      </tr>
    </thead>
    <tbody>{"".join(dir_rows)}</tbody>
  </table>
</div>
"""
    dir_jsonld = [
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "XChips", "item": SITE_URL + _lp(lang, "/")},
                {"@type": "ListItem", "position": 2, "name": u["nav_chips"], "item": SITE_URL + _lp(lang, "/chips/")},
            ],
        }
    ]
    (chips_dir / "index.html").write_text(
        _render_shell(
            lang=lang,
            title=u["chips_title"],
            description=u["chips_desc"],
            rel_path="/chips/",
            active_nav="chips",
            body_html=dir_body,
            jsonld_list=dir_jsonld,
            keywords=u["home_kw"],
        ),
        encoding="utf-8",
    )

    for c in chips:
        cid = c["id"]
        c_dir = chips_dir / cid
        c_dir.mkdir(parents=True, exist_ok=True)
        usage = arena._normalize_usage(c.get("usage"))
        q35 = usage.get("qwen35_npu_status", "nda_unverified")
        c_subs = sorted(
            [arena._normalize_submission_view(s) for s in subs_by_chip.get(cid, [])],
            key=lambda x: (-float(x["decode_tps"]), x["model_id"]),
        )

        m_rows = []
        best_verified_entry = None
        for m in models:
            mid = m["id"]
            e = next(x for x in lb_by_model[mid]["entries"] if x["chip_id"] == cid)
            is_ver = e["verification_tier"] != "sim_baseline"
            if is_ver and (best_verified_entry is None or float(e["decode_tps"]) > float(best_verified_entry[0]["decode_tps"])):
                best_verified_entry = (e, m)
            tps_cell = '<span class="oom">OOM</span>' if e["oom"] else f'<strong>{_fmt_tps(e["decode_tps"])} tok/s</strong>'
            cc_note = f' <span class="pill pill-blue">{_esc(u["cascade"].format(n=e["chip_count"]))}</span>' if e.get("chip_count", 1) > 1 else ""
            pareto_note = f' <span class="pill pill-green">{_esc(u["pareto"])}</span>' if e.get("is_pareto") else ""
            cpu_note = f' <span class="pill pill-amber">{_esc(u["cpu_fb"])}</span>' if e.get("cpu_fallback") else ""
            row_cls = ' class="verified-row"' if is_ver else ""
            p_lbl = PARADIGM_LABELS[lang].get(m.get("paradigm", ""), m.get("paradigm", ""))
            m_rows.append(
                f"<tr{row_cls}>"
                f'<td><a href="{_lp(lang, f"/models/{mid}/")}"><strong>{_esc(m["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(p_lbl)}</div></td>'
                f'<td class="num">{tps_cell}{cc_note}</td>'
                f'<td class="num">{_fmt_tps(e["sim_ar_tps"])} tok/s</td>'
                f'<td class="num">{_esc(e["arena_elo"])}</td>'
                f'<td class="num">{e["tps_per_dollar"]:.2f}</td>'
                f'<td class="num">{e["tps_per_watt"]:.2f}</td>'
                f'<td>{_tier_pill(e["verification_tier"], lang)}{pareto_note}{cpu_note}</td>'
                f'<td><a href="{_lp(lang, "/")}?chip={_esc(cid)}&amp;model={_esc(mid)}">{_esc(u["inspect"])}</a></td>'
                f"</tr>"
            )

        if best_verified_entry:
            be, bm = best_verified_entry
            badge_img, badge_md = _shields_badge(c["name"], bm["name"], f"{be['decode_tps']} tok/s", cid, verified=True)
        else:
            q25 = next(x for x in lb_by_model["qwen25_15b"]["entries"] if x["chip_id"] == cid)
            spd = "OOM" if q25["oom"] else f"{q25['sim_ar_tps']} tok/s (Sim)"
            badge_img, badge_md = _shields_badge(c["name"], "Qwen2.5-1.5B", spd, cid, verified=False, oom=q25["oom"])

        if c_subs:
            rec_cards = []
            for s in c_subs:
                links_html = _render_links_bar(s.get("links"))
                repro = s.get("repro_cmd") or ""
                parity = s.get("parity") or ""
                repro_html = f"<pre>{_esc(repro)}</pre>" if repro else ""
                notes_val = s.get("notes") or ""
                notes_html = f'<p style="font-size:13px;color:var(--ink2);margin:6px 0 0;">{_esc(notes_val)}</p>' if notes_val else ""
                ap = u["author_parity"].format(author=s.get("author", ""), parity=parity)
                rec_cards.append(
                    f'<div class="card">'
                    f'<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center;">'
                    f'<div><strong>{_esc(s["model_id"])}</strong> · {_esc(s.get("engine", ""))} · <code>{_esc(s.get("quant", ""))}</code></div>'
                    f'<div>{_tier_pill(s["verification_tier"], lang)} <strong class="num" style="margin-left:6px">{_esc(s["decode_tps"])} tok/s</strong></div>'
                    f'</div>'
                    f'<div style="font-size:12.5px;color:var(--muted);margin-top:4px;">{_esc(ap)}</div>'
                    f'{repro_html}{notes_html}{links_html}'
                    f"</div>"
                )
            recipes_section = f'<h2>{_esc(u["recipes_h2"].format(n=len(c_subs)))}</h2><div style="display:flex;flex-direction:column;gap:12px;">{"".join(rec_cards)}</div>'
        else:
            recipes_section = (
                f'<h2>{_esc(u["recipes_empty_h2"])}</h2>'
                f'<div class="card"><p style="margin:0;"><a href="{_lp(lang, "/")}?chip={_esc(cid)}">{_esc(u["recipes_empty_p"])}</a></p></div>'
            )

        usage_links = _render_links_bar(usage.get("links"))
        gotchas = usage.get("gotchas") or []
        gotchas_html = f'<ul class="gotchas">{"".join(f"<li>{_esc(g)}</li>" for g in gotchas)}</ul>' if gotchas else ""
        quickstart_html = f'<pre>{_esc(usage.get("quickstart_cmd"))}</pre>' if usage.get("quickstart_cmd") else ""

        rel_vs = vs_by_chip.get(cid, [])
        vs_html = ""
        if rel_vs:
            vs_links = "".join(f'<a class="chip-link" href="{_lp(lang, f"/vs/{slug}/")}">{_esc(lbl)} →</a>' for slug, lbl in rel_vs)
            vs_html = f'<h2>{_esc(u["vs_rel_h2"])}</h2><div class="link-row">{vs_links}</div>'

        ram_opts = ", ".join(f"{r}GB" for r in (c.get("ram_gb_options") or [c.get("ram_gb_default")]))
        q35_lbl = Q35_LABELS[lang].get(q35, q35)
        meta_desc = _seo_chip_desc(c, lang, q35, models, lb_by_model)
        ver_pill = f'<span class="pill pill-green">{_esc(u["verified_n"].format(n=len(c_subs)))}</span>' if c_subs else f'<span class="pill pill-gray">{_esc(u["roofline_proj"])}</span>'

        body = f"""
<div class="crumb"><a href="{_lp(lang, '/')}">XChips</a> / <a href="{_lp(lang, '/chips/')}">{_esc(u["nav_chips"])}</a> / <span>{_esc(c["name"])}</span></div>
<h1>{_esc(u["chip_h1"].format(name=c["name"]))}</h1>
<p class="lead">{_esc(c.get("notes") or meta_desc)}</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="{_lp(lang, '/')}?chip={_esc(cid)}">{_esc(u["chip_open"].format(name=c["name"]))}</a>
  {_q35_pill(q35, lang)}
  {ver_pill}
</div>

<div class="grid">
  <div class="card"><div class="stat-k">{_esc(u["stat_vendor"])}</div><div class="stat-v" style="font-size:16px">{_esc(c.get("vendor", ""))}</div><div class="stat-s">{_esc(c.get("process_nm", "—"))} nm · {_esc(c.get("category", ""))}</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_bw"])}</div><div class="stat-v">{_esc(c.get("mem_bw_eff_gbs", "—"))} GB/s</div><div class="stat-s">{_esc(u["stat_peak"].format(peak=c.get("mem_bw_peak_gbs", "—")))} · {_esc(c.get("mem_type", ""))}</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_mem"])}</div><div class="stat-v">{_esc(c.get("ram_gb_default", "—"))} GB</div><div class="stat-s">{_esc(u["stat_opts"].format(opts=ram_opts))}</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_npu"])}</div><div class="stat-v">{_esc(c.get("npu_tops_int8", 0))} TOPS</div><div class="stat-s">INT4: {_esc(c.get("npu_tops_int4", 0))} TOPS · GPU {_esc(c.get("gpu_tflops_fp16", 0))} TF</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_tdp_price"])}</div><div class="stat-v">{_fmt_price_html(c.get("price_usd"), c.get("price_basis", "undisclosed"), lang, c.get("price_status", ""), c.get("price_source_url", ""), c.get("price_source_label", ""))}</div><div class="stat-s">{_esc(c.get("tdp_w", "—"))} W TDP{(" · " + _esc(c["price_note"])) if c.get("price_note") else ""}{(" · Checked " + _esc(c["price_checked_at"])) if c.get("price_checked_at") else ""}</div></div>
</div>

<h2>{_esc(u["chip_tbl_h2"].format(name=c["name"]))}</h2>
{_svg_chip_profile_bars(cid, models, lb_by_model, lang)}
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>{_esc(u["th_model"])}</th><th>{_esc(u["th_best"])}</th><th>{_esc(u["th_sim"])}</th><th>{_esc(u["th_score"])}</th><th>tok/s/$</th><th>tok/s/W</th><th>{_esc(u["th_prov"])}</th><th>{_esc(u["th_live"])}</th></tr>
    </thead>
    <tbody>{"".join(m_rows)}</tbody>
  </table>
</div>

{recipes_section}

<h2>{_esc(u["sdk_h2"])}</h2>
<div class="card">
  <div><strong>{_esc(u["sdk_lbl"])}</strong> {_esc(usage.get("sdk_name") or "—")} · <strong>{_esc(u["rt_lbl"])}</strong> {_esc(", ".join(usage.get("supported_runtimes") or []))}</div>
  <div style="font-size:13px;color:var(--muted);margin-top:4px;"><strong>{_esc(u["os_lbl"])}</strong> {_esc(", ".join(usage.get("os_support") or []))} · <strong>{_esc(u["quant_lbl"])}</strong> {_esc(", ".join(usage.get("quant_formats") or []))}</div>
  {usage_links}
  {quickstart_html}
  {f"<h3>{_esc(u['pitfalls_h3'])}</h3>{gotchas_html}" if gotchas_html else ""}
</div>

{vs_html}

<h2>{_esc(u["badge_h2"])}</h2>
<div class="badge-box">
  <div><img src="{_esc(badge_img)}" alt="XChips badge for {_esc(c['name'])}" /></div>
  <pre>{_esc(badge_md)}</pre>
</div>
""" + _seo_cta_block(lang, _seo_chip_name(c["name"]), c["name"])
        jsonld = [
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "XChips", "item": SITE_URL + _lp(lang, "/")},
                    {"@type": "ListItem", "position": 2, "name": u["nav_chips"], "item": SITE_URL + _lp(lang, "/chips/")},
                    {"@type": "ListItem", "position": 3, "name": c["name"], "item": SITE_URL + _lp(lang, f"/chips/{cid}/")},
                ],
            },
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "inLanguage": HTML_LANG[lang],
                "headline": u["chip_h1"].format(name=c["name"]),
                "description": meta_desc,
                "url": SITE_URL + _lp(lang, f"/chips/{cid}/"),
                "publisher": {"@type": "Organization", "name": "XChips", "url": f"{SITE_URL}/"},
            },
        ]
        (c_dir / "index.html").write_text(
            _render_shell(
                lang=lang,
                title=_seo_chip_title(c, lang),
                description=meta_desc,
                rel_path=f"/chips/{cid}/",
                active_nav="chips",
                body_html=body,
                jsonld_list=jsonld,
                keywords=f"{c['name']}, {c.get('vendor', '')}, LLM benchmark, tok/s, Qwen3.5 NPU, XChips",
            ),
            encoding="utf-8",
        )


def _build_model_pages(lang: str, base_dir: pathlib.Path, models, lb_by_model):
    u = UI[lang]
    models_dir = base_dir / "models"
    _clean_subdir(models_dir)

    dir_rows = []
    for m in models:
        mid = m["id"]
        lb = lb_by_model[mid]
        ver = [e for e in lb["entries"] if e["verification_tier"] != "sim_baseline"]
        top_v = max(ver, key=lambda x: float(x["decode_tps"])) if ver else None
        fp = sim.model_footprint(m, kv_len=m.get("default_kv_len", 256))
        top_str = f"{top_v['chip']['name']} ({_fmt_tps(top_v['decode_tps'])} tok/s)" if top_v else u["roofline_only"]
        p_lbl = PARADIGM_LABELS[lang].get(m.get("paradigm", ""), m.get("paradigm", ""))
        dir_rows.append(
            f'<tr class="{"verified-row" if ver else ""}">'
            f'<td><a href="{_lp(lang, f"/models/{mid}/")}"><strong>{_esc(m["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(m.get("family", ""))}</div></td>'
            f'<td>{_esc(p_lbl)}</td>'
            f'<td class="num">{_esc(m.get("total_params_b", "—"))}B / {_esc(m.get("active_params_b", "—"))}B</td>'
            f'<td class="num">{fp["rss_mb"]:.0f} MB</td>'
            f'<td class="num">{len(ver)}</td>'
            f'<td>{_esc(top_str)}</td>'
            f"</tr>"
        )

    dir_body = f"""
<div class="crumb"><a href="{_lp(lang, '/')}">XChips</a> / <span>{_esc(u["nav_models"])}</span></div>
<h1>{_esc(u["models_h1"])}</h1>
<p class="lead">{_esc(u["models_lead"])}</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="{_lp(lang, '/')}">{_esc(u["btn_open_lb"])}</a>
  <a class="btn" href="{_lp(lang, '/chips/')}">{_esc(u["btn_browse_chips"])}</a>
  <a class="btn" href="{_lp(lang, '/vs/')}">{_esc(u["btn_vs"])}</a>
</div>
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>{_esc(u["th_model"])}</th><th>{_esc(u["th_paradigm"])}</th><th>{_esc(u["th_params"])}</th><th>{_esc(u["th_rss"])}</th><th>{_esc(u["th_vchips"])}</th><th>{_esc(u["th_fastest"])}</th></tr>
    </thead>
    <tbody>{"".join(dir_rows)}</tbody>
  </table>
</div>
"""
    (models_dir / "index.html").write_text(
        _render_shell(
            lang=lang,
            title=u["models_title"],
            description=u["models_desc"],
            rel_path="/models/",
            active_nav="models",
            body_html=dir_body,
            jsonld_list=[
                {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "XChips", "item": SITE_URL + _lp(lang, "/")},
                        {"@type": "ListItem", "position": 2, "name": u["nav_models"], "item": SITE_URL + _lp(lang, "/models/")},
                    ],
                }
            ],
        ),
        encoding="utf-8",
    )

    for m in models:
        mid = m["id"]
        m_dir = models_dir / mid
        m_dir.mkdir(parents=True, exist_ok=True)
        lb = lb_by_model[mid]
        entries = lb["entries"]
        ver_entries = [e for e in entries if e["verification_tier"] != "sim_baseline"]
        oom_count = sum(1 for e in entries if e["oom"])
        fp = sim.model_footprint(m, kv_len=m.get("default_kv_len", 256))
        mlinks = _render_links_bar(m.get("links"))
        p_lbl = PARADIGM_LABELS[lang].get(m.get("paradigm", ""), m.get("paradigm", ""))

        rows = []
        for e in entries:
            is_ver = e["verification_tier"] != "sim_baseline"
            ecid = e["chip_id"]
            chip_href = _lp(lang, f"/chips/{ecid}/")
            tps_txt = '<span class="oom">OOM</span>' if e["oom"] else f'<strong>{_fmt_tps(e["decode_tps"])} tok/s</strong>'
            cc = f' <span class="pill pill-blue">{e["chip_count"]}×</span>' if e.get("chip_count", 1) > 1 else ""
            par = f' <span class="pill pill-green">{_esc(u["pareto"])}</span>' if e.get("is_pareto") else ""
            cpu = f' <span class="pill pill-amber">{_esc(u["cpu_fb"])}</span>' if e.get("cpu_fallback") else ""
            rows.append(
                f'<tr class="{"verified-row" if is_ver else ""}">'
                f'<td class="num">#{e["rank"]}</td>'
                f'<td><a href="{chip_href}"><strong>{_esc(e["chip"]["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(e["chip"]["vendor"])} · {_fmt_price_html(e["effective_price_usd"], e["chip"].get("price_basis", "undisclosed"), lang, e["chip"].get("price_status", ""), e["chip"].get("price_source_url", ""), e["chip"].get("price_source_label", ""))}</div></td>'
                f'<td class="num">{tps_txt}{cc}</td>'
                f'<td class="num">{e["arena_elo"]}</td>'
                f'<td class="num">{e["tps_per_dollar"]:.2f}</td>'
                f'<td class="num">{e["tps_per_watt"]:.2f}</td>'
                f'<td>{_tier_pill(e["verification_tier"], lang)}{par}{cpu}</td>'
                f'<td><a href="{_lp(lang, "/")}?chip={_esc(ecid)}&amp;model={_esc(mid)}">{_esc(u["inspect"])}</a></td>'
                f"</tr>"
            )

        meta_desc = _seo_model_desc(m, lang, fp, len(entries), len(ver_entries), oom_count)
        body = f"""
<div class="crumb"><a href="{_lp(lang, '/')}">XChips</a> / <a href="{_lp(lang, '/models/')}">{_esc(u["nav_models"])}</a> / <span>{_esc(m["name"])}</span></div>
<h1>{_esc(u["model_h1"].format(name=m["name"]))}</h1>
<p class="lead">{_esc(p_lbl)} · {_esc(m.get("family", ""))} · {_esc(", ".join(m.get("modalities") or ["text"]))}</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="{_lp(lang, '/')}?model={_esc(mid)}">{_esc(u["model_filter_btn"].format(name=m["name"]))}</a>
  <span class="pill pill-green">{_esc(u["verified_chips_n"].format(n=len(ver_entries)))}</span>
  <span class="pill pill-rose">{_esc(u["oom_chips_n"].format(n=oom_count))}</span>
</div>
{mlinks}

<div class="grid">
  <div class="card"><div class="stat-k">{_esc(u["stat_params"])}</div><div class="stat-v">{_esc(m.get("total_params_b", "—"))}B / {_esc(m.get("active_params_b", "—"))}B</div><div class="stat-s">Vocab {_esc(m.get("vocab_size", "—"))}</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_rss"])}</div><div class="stat-v">{fp["rss_mb"]:.0f} MB</div><div class="stat-s">Weights {fp.get("total_weights_mb", fp["weights_mb"]):.0f} MB</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_read"])}</div><div class="stat-v">{fp["weights_mb"]:.0f} MB</div><div class="stat-s">KV @ {m.get("default_kv_len", 256)}: {fp["kv_mb"]:.1f} MB</div></div>
  <div class="card"><div class="stat-k">{_esc(u["stat_layers"])}</div><div class="stat-v">{_esc(m.get("n_layers", "—"))}L</div><div class="stat-s">d_model {_esc(m.get("d_model", "—"))} · {_esc(m.get("architecture", ""))}</div></div>
</div>

<h2>{_esc(u["model_tbl_h2"].format(name=m["name"]))}</h2>
{_svg_model_top_bars(entries, lang)}
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>{_esc(u["th_rank"])}</th><th>{_esc(u["th_chip"])}</th><th>{_esc(u["th_speed"])}</th><th>{_esc(u["th_score"])}</th><th>tok/s/$</th><th>tok/s/W</th><th>{_esc(u["th_prov"])}</th><th>{_esc(u["th_live"])}</th></tr>
    </thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
""" + _seo_cta_block(lang, _short_model(m["name"]), m["name"])
        jsonld = [
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "XChips", "item": SITE_URL + _lp(lang, "/")},
                    {"@type": "ListItem", "position": 2, "name": u["nav_models"], "item": SITE_URL + _lp(lang, "/models/")},
                    {"@type": "ListItem", "position": 3, "name": m["name"], "item": SITE_URL + _lp(lang, f"/models/{mid}/")},
                ],
            },
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "inLanguage": HTML_LANG[lang],
                "headline": u["model_h1"].format(name=m["name"]),
                "description": meta_desc,
                "url": SITE_URL + _lp(lang, f"/models/{mid}/"),
                "publisher": {"@type": "Organization", "name": "XChips", "url": f"{SITE_URL}/"},
            },
        ]
        (m_dir / "index.html").write_text(
            _render_shell(
                lang=lang,
                title=u["model_title"].format(name=_short_model(m["name"])),
                description=meta_desc,
                rel_path=f"/models/{mid}/",
                active_nav="models",
                body_html=body,
                jsonld_list=jsonld,
                keywords=f"{m['name']}, benchmark, tok/s, NPU, XChips",
            ),
            encoding="utf-8",
        )


def _build_vs_pages(lang: str, base_dir: pathlib.Path, chips, models, lb_by_model):
    u = UI[lang]
    vs_dir = base_dir / "vs"
    _clean_subdir(vs_dir)
    chip_map = {c["id"]: c for c in chips}

    cards_html = []
    for slug, a_id, b_id, label in VS_PAIRS:
        ca = chip_map[a_id]
        cb = chip_map[b_id]
        qa = next(e for e in lb_by_model["qwen35_2b"]["entries"] if e["chip_id"] == a_id)
        qb = next(e for e in lb_by_model["qwen35_2b"]["entries"] if e["chip_id"] == b_id)
        sa = "OOM" if qa["oom"] else f"{_fmt_tps(qa['decode_tps'])} tok/s"
        sb = "OOM" if qb["oom"] else f"{_fmt_tps(qb['decode_tps'])} tok/s"
        cards_html.append(
            f'<div class="card">'
            f'<h3 style="margin-top:0;"><a href="{_lp(lang, f"/vs/{slug}/")}">{_esc(label)}</a></h3>'
            f'<div style="font-size:13px;color:var(--ink2);margin-bottom:8px;">'
            f'<strong>{_esc(ca["name"])}</strong> ({_fmt_price_html(ca.get("price_usd"), ca.get("price_basis", "undisclosed"), lang, ca.get("price_status", ""), ca.get("price_source_url", ""), ca.get("price_source_label", ""))}, {_esc(ca.get("mem_bw_eff_gbs"))} GB/s) vs '
            f'<strong>{_esc(cb["name"])}</strong> ({_fmt_price_html(cb.get("price_usd"), cb.get("price_basis", "undisclosed"), lang, cb.get("price_status", ""), cb.get("price_source_url", ""), cb.get("price_source_label", ""))}, {_esc(cb.get("mem_bw_eff_gbs"))} GB/s)'
            f'</div>'
            f'<div style="font-size:12.5px;color:var(--muted);">Qwen3.5-2B: <span class="num">{_esc(sa)}</span> vs <span class="num">{_esc(sb)}</span></div>'
            f"</div>"
        )

        pair_dir = vs_dir / slug
        pair_dir.mkdir(parents=True, exist_ok=True)
        ua = arena._normalize_usage(ca.get("usage"))
        ub = arena._normalize_usage(cb.get("usage"))

        wins_a, wins_b, ties = 0, 0, 0
        m_rows = []
        for m in models:
            mid = m["id"]
            ea = next(e for e in lb_by_model[mid]["entries"] if e["chip_id"] == a_id)
            eb = next(e for e in lb_by_model[mid]["entries"] if e["chip_id"] == b_id)
            a_val = 0.0 if ea["oom"] else float(ea["decode_tps"])
            b_val = 0.0 if eb["oom"] else float(eb["decode_tps"])

            if a_val == 0.0 and b_val == 0.0:
                winner = u["both_oom"]
                ratio = "—"
                ties += 1
            elif a_val > b_val * 1.02:
                winner = ca["name"]
                ratio = f"{a_val / b_val:.2f}×" if b_val > 0 else u["only_fit"]
                wins_a += 1
            elif b_val > a_val * 1.02:
                winner = cb["name"]
                ratio = f"{b_val / a_val:.2f}×" if a_val > 0 else u["only_fit"]
                wins_b += 1
            else:
                winner = u["tie"]
                ratio = "~1.0×"
                ties += 1

            a_cell = '<span class="oom">OOM</span>' if ea["oom"] else f'<span class="{"win" if winner == ca["name"] else ""}">{_fmt_tps(a_val)} tok/s</span>'
            b_cell = '<span class="oom">OOM</span>' if eb["oom"] else f'<span class="{"win" if winner == cb["name"] else ""}">{_fmt_tps(b_val)} tok/s</span>'
            m_rows.append(
                f"<tr>"
                f'<td><a href="{_lp(lang, f"/models/{mid}/")}"><strong>{_esc(m["name"])}</strong></a></td>'
                f'<td class="num">{a_cell} {_tier_pill(ea["verification_tier"], lang)}</td>'
                f'<td class="num">{b_cell} {_tier_pill(eb["verification_tier"], lang)}</td>'
                f'<td class="num">{_esc(ratio)}</td>'
                f'<td><strong>{_esc(winner)}</strong></td>'
                f"</tr>"
            )

        lead_txt = u["vs_lead"].format(a=ca["name"], b=cb["name"], wa=wins_a, wb=wins_b, ties=ties)
        meta_desc = _seo_vs_desc(ca, cb, _seo_chip_name(ca["name"]), _seo_chip_name(cb["name"]), lang, models, lb_by_model, wins_a, wins_b)
        vs_body = f"""
<div class="crumb"><a href="{_lp(lang, '/')}">XChips</a> / <a href="{_lp(lang, '/vs/')}">{_esc(u["nav_vs"])}</a> / <span>{_esc(label)}</span></div>
<h1>{_esc(u["vs_h1"].format(a=ca["name"], b=cb["name"]))}</h1>
<p class="lead">{_esc(lead_txt)}</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="{_lp(lang, '/')}?view=compare">{_esc(u["vs_open_pk"])}</a>
  <a class="btn" href="{_lp(lang, f'/chips/{a_id}/')}">{_esc(u["vs_page_btn"].format(name=ca["name"]))}</a>
  <a class="btn" href="{_lp(lang, f'/chips/{b_id}/')}">{_esc(u["vs_page_btn"].format(name=cb["name"]))}</a>
</div>

<div class="grid-2">
  <div class="card">
    <h3 style="margin-top:0;"><a href="{_lp(lang, f'/chips/{a_id}/')}">{_esc(ca["name"])}</a> ({_esc(ca.get("vendor", ""))})</h3>
    <div style="margin-bottom:8px;">{_q35_pill(ua.get("qwen35_npu_status", "nda_unverified"), lang)}</div>
    <div style="font-size:13.5px;color:var(--ink2);">
      <strong>{_esc(u["th_ram"])}:</strong> {_esc(ca.get("ram_gb_default"))} GB · <strong>{_esc(u["th_bw"])}:</strong> {_esc(ca.get("mem_bw_eff_gbs"))} GB/s<br/>
      <strong>NPU:</strong> {_esc(ca.get("npu_tops_int8", 0))} TOPS INT8 · <strong>TDP:</strong> {_esc(ca.get("tdp_w"))} W · <strong>{_esc(u["th_price"])}:</strong> {_fmt_price_html(ca.get("price_usd"), ca.get("price_basis", "undisclosed"), lang, ca.get("price_status", ""), ca.get("price_source_url", ""), ca.get("price_source_label", ""))}<br/>
      <strong>{_esc(u["sdk_lbl"])}</strong> {_esc(ua.get("sdk_name") or "—")}
    </div>
  </div>
  <div class="card">
    <h3 style="margin-top:0;"><a href="{_lp(lang, f'/chips/{b_id}/')}">{_esc(cb["name"])}</a> ({_esc(cb.get("vendor", ""))})</h3>
    <div style="margin-bottom:8px;">{_q35_pill(ub.get("qwen35_npu_status", "nda_unverified"), lang)}</div>
    <div style="font-size:13.5px;color:var(--ink2);">
      <strong>{_esc(u["th_ram"])}:</strong> {_esc(cb.get("ram_gb_default"))} GB · <strong>{_esc(u["th_bw"])}:</strong> {_esc(cb.get("mem_bw_eff_gbs"))} GB/s<br/>
      <strong>NPU:</strong> {_esc(cb.get("npu_tops_int8", 0))} TOPS INT8 · <strong>TDP:</strong> {_esc(cb.get("tdp_w"))} W · <strong>{_esc(u["th_price"])}:</strong> {_fmt_price_html(cb.get("price_usd"), cb.get("price_basis", "undisclosed"), lang, cb.get("price_status", ""), cb.get("price_source_url", ""), cb.get("price_source_label", ""))}<br/>
      <strong>{_esc(u["sdk_lbl"])}</strong> {_esc(ub.get("sdk_name") or "—")}
    </div>
  </div>
</div>

<h2>{_esc(u["vs_tbl_h2"])}</h2>
{_svg_vs_grouped_bars(ca, cb, models, lb_by_model)}
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>{_esc(u["th_model"])}</th><th>{_esc(ca["name"])}</th><th>{_esc(cb["name"])}</th><th>{_esc(u["th_margin"])}</th><th>{_esc(u["th_faster"])}</th></tr>
    </thead>
    <tbody>{"".join(m_rows)}</tbody>
  </table>
</div>
""" + _seo_cta_block(lang, label)
        jsonld = [
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "XChips", "item": SITE_URL + _lp(lang, "/")},
                    {"@type": "ListItem", "position": 2, "name": u["nav_vs"], "item": SITE_URL + _lp(lang, "/vs/")},
                    {"@type": "ListItem", "position": 3, "name": label, "item": SITE_URL + _lp(lang, f"/vs/{slug}/")},
                ],
            },
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "inLanguage": HTML_LANG[lang],
                "headline": u["vs_h1"].format(a=ca["name"], b=cb["name"]),
                "description": meta_desc,
                "url": SITE_URL + _lp(lang, f"/vs/{slug}/"),
                "publisher": {"@type": "Organization", "name": "XChips", "url": f"{SITE_URL}/"},
            },
        ]
        (pair_dir / "index.html").write_text(
            _render_shell(
                lang=lang,
                title=_seo_vs_title(label, lang),
                description=meta_desc,
                rel_path=f"/vs/{slug}/",
                active_nav="vs",
                body_html=vs_body,
                jsonld_list=jsonld,
                keywords=f"{ca['name']} vs {cb['name']}, LLM benchmark, tok/s, XChips",
            ),
            encoding="utf-8",
        )

    vs_idx_body = f"""
<div class="crumb"><a href="{_lp(lang, '/')}">XChips</a> / <span>{_esc(u["nav_vs"])}</span></div>
<h1>{_esc(u["vs_idx_h1"])}</h1>
<p class="lead">{_esc(u["vs_idx_lead"])}</p>
<div class="grid-2">{"".join(cards_html)}</div>
"""
    (vs_dir / "index.html").write_text(
        _render_shell(
            lang=lang,
            title=u["vs_idx_title"],
            description=u["vs_idx_desc"],
            rel_path="/vs/",
            active_nav="vs",
            body_html=vs_idx_body,
            jsonld_list=[
                {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "XChips", "item": SITE_URL + _lp(lang, "/")},
                        {"@type": "ListItem", "position": 2, "name": u["nav_vs"], "item": SITE_URL + _lp(lang, "/vs/")},
                    ],
                }
            ],
        ),
        encoding="utf-8",
    )


def _write_sitemap(chips, models):
    today = datetime.date.today().isoformat()
    rel_pages = [
        ("/", "1.0"),
        ("/chips/", "0.9"),
        ("/models/", "0.9"),
        ("/vs/", "0.9"),
    ]
    for m in models:
        rel_pages.append((f"/models/{m['id']}/", "0.85"))
    for slug, _a, _b, _lbl in VS_PAIRS:
        rel_pages.append((f"/vs/{slug}/", "0.85"))
    for c in chips:
        rel_pages.append((f"/chips/{c['id']}/", "0.8"))

    entries = []
    for rel, prio in rel_pages:
        alts = "\n".join(
            f'    <xhtml:link rel="alternate" hreflang="{HREFLANG[lc]}" href="{_esc(SITE_URL + _lp(lc, rel))}"/>'
            for lc in LOCALES
        ) + f'\n    <xhtml:link rel="alternate" hreflang="x-default" href="{_esc(SITE_URL + _lp("en", rel))}"/>'
        for lc in LOCALES:
            loc = SITE_URL + _lp(lc, rel)
            entries.append(
                f"  <url>\n"
                f"    <loc>{_esc(loc)}</loc>\n"
                f"    <lastmod>{today}</lastmod>\n"
                f"    <priority>{prio}</priority>\n"
                f"{alts}\n"
                f"  </url>"
            )

    for txt_path in ("/llms.txt", "/zh/llms.txt"):
        entries.append(
            f"  <url>\n"
            f"    <loc>{_esc(SITE_URL + txt_path)}</loc>\n"
            f"    <lastmod>{today}</lastmod>\n"
            f"    <priority>0.8</priority>\n"
            f"  </url>"
        )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    (DOCS_DIR / "sitemap.xml").write_text(xml, encoding="utf-8")
    return len(entries)


def _apply_counts(text: str, n_chips: int, n_models: int) -> str:
    """Replace {NC}/{NM} count placeholders with the live chip/model counts."""
    return text.replace("{NC}", str(n_chips)).replace("{NM}", str(n_models))


def _apply_ui_counts(n_chips: int, n_models: int) -> None:
    for lang_ui in UI.values():
        for k, v in list(lang_ui.items()):
            if isinstance(v, str) and ("{NC}" in v or "{NM}" in v):
                lang_ui[k] = _apply_counts(v, n_chips, n_models)


def build():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    chips, models, subs = arena.load_arena_db()
    ov = arena.get_overview()
    _apply_ui_counts(len(chips), len(models))
    _arena_src = ROOT / "web" / "arena.html"
    _arena_txt = _arena_src.read_text(encoding="utf-8")
    if "{NC}" in _arena_txt or "{NM}" in _arena_txt:
        _arena_src.write_text(_apply_counts(_arena_txt, len(chips), len(models)), encoding="utf-8")

    sim_cells = {}
    for c in chips:
        for m in models:
            sim_cells[f"{c['id']}__{m['id']}"] = arena._sim_summary(c, m)

    bundle_models = []
    for m in models:
        mv = dict(m)
        mv["paradigm"] = m.get("paradigm") or m.get("architecture") or "dense_gqa"
        mv["family"] = m.get("family", "")
        mv["modalities"] = list(m.get("modalities") or ["text"])
        mv["total_params_b"] = m.get("total_params_b")
        mv["active_params_b"] = m.get("active_params_b")
        mv["links"] = arena.normalize_links(m.get("links"))
        bundle_models.append(mv)

    bundle_subs = [arena._normalize_submission_view(s) for s in subs]

    bundle = {
        "schema_version": "2.0",
        "chips": [
            {
                **arena._chip_brief(c),
                "chip_full": {
                    "cpu_clusters": c.get("cpu_clusters", []),
                    "isa": c.get("isa", {}),
                    "mem_type": c.get("mem_type", ""),
                    "mem_bus_bits": c.get("mem_bus_bits"),
                    "mem_bw_peak_gbs": c.get("mem_bw_peak_gbs"),
                    "notes": c.get("notes", ""),
                    "supply": c.get("supply", {}),
                    "packaging": c.get("packaging", {}),
                    "usage": arena._normalize_usage(c.get("usage")),
                },
            }
            for c in chips
        ],
        "models": bundle_models,
        "vendors": sorted({c.get("vendor", "Unknown") for c in chips}),
        "prompts": arena.BATTLE_PROMPTS,
        "submissions": bundle_subs,
        "sim_cells": sim_cells,
    }

    bundle_path = DATA_DIR / "arena_bundle.json"
    bundle_path.write_text(
        json.dumps(bundle, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )
    shutil.copy2(ROOT / "web" / "arena.html", DOCS_DIR / "index.html")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    (DOCS_DIR / "CNAME").write_text("xchips.org\n", encoding="utf-8")
    (DOCS_DIR / f"{INDEXNOW_KEY}.txt").write_text(f"{INDEXNOW_KEY}\n", encoding="utf-8")

    lb_by_model = {m["id"]: arena.get_leaderboard(model_id=m["id"], sort_by="arena_elo") for m in models}

    _write_favicon()
    og_ok = _write_og_card(ov["stats"])
    _write_robots()
    _write_localized_app_entries()
    _write_llms_txt(chips, models, ov["stats"], lb_by_model)

    for lang in LOCALES:
        base_dir = DOCS_DIR if lang == "en" else (DOCS_DIR / lang)
        base_dir.mkdir(parents=True, exist_ok=True)
        _build_chip_pages(lang, base_dir, chips, models, subs, lb_by_model)
        _build_model_pages(lang, base_dir, models, lb_by_model)
        _build_vs_pages(lang, base_dir, chips, models, lb_by_model)

    sitemap_count = _write_sitemap(chips, models)

    # Resolve any remaining {NC}/{NM} count placeholders in generated text artifacts.
    for _p in DOCS_DIR.rglob("*"):
        if _p.is_file() and _p.suffix in {".html", ".txt", ".xml"}:
            _t = _p.read_text(encoding="utf-8")
            if "{NC}" in _t or "{NM}" in _t:
                _p.write_text(_apply_counts(_t, len(chips), len(models)), encoding="utf-8")

    print(
        f"Built XChips multilingual site ({', '.join(LOCALES)}) into docs/: "
        f"index.html + arena_bundle.json ({bundle_path.stat().st_size:,} bytes) "
        f"+ 4×({len(chips)} chips + {len(models)} models + {len(VS_PAIRS)} vs + app) "
        f"+ sitemap.xml ({sitemap_count} URLs) + llms.txt + zh/llms.txt + robots.txt + favicon.svg"
        + (" + og-card.png" if og_ok else " (PIL missing: skipped og-card.png)")
    )


if __name__ == "__main__":
    build()
