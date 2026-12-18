#!/usr/bin/env python3
"""
Build static GitHub Pages site for XChips (https://xchips.org) into docs/.
Outputs:
  - docs/index.html (byte-identical copy of web/arena.html)
  - docs/data/arena_bundle.json (100% physics & data parity with server.py)
  - docs/CNAME, docs/.nojekyll, docs/favicon.svg, docs/og-card.png
  - docs/robots.txt, docs/sitemap.xml, docs/llms.txt
  - docs/chips/index.html + 82 programmatic chip pages (docs/chips/<chip_id>/index.html)
  - docs/models/index.html + 15 programmatic model pages (docs/models/<model_id>/index.html)
  - docs/vs/index.html + 16 head-to-head comparison pages (docs/vs/<slug>/index.html)
"""

import datetime
import html
import json
import pathlib
import shutil
import urllib.parse

import arena
import sim

ROOT = pathlib.Path(__file__).resolve().parent
DOCS_DIR = ROOT / "docs"
DATA_DIR = DOCS_DIR / "data"
SITE_URL = "https://xchips.org"
GITHUB_URL = "https://github.com/Shiyao-Huang/hardware-arena"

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
]

Q35_META = {
    "verified_native": ("Verified Native NPU / GPU", "pill-green"),
    "cpu_gpu_only": ("CPU / GPU Only (No NPU)", "pill-amber"),
    "partial_constrained": ("Partial / Constrained", "pill-blue"),
    "unsupported": ("Unsupported (Fallback)", "pill-rose"),
    "nda_unverified": ("NDA / Unverified", "pill-gray"),
}

PARADIGM_META = {
    "dense_gqa": "Dense GQA Transformer",
    "hybrid_deltanet": "Hybrid GatedDeltaNet + GQA",
    "multimodal_omni": "Multimodal Omni / PLE",
    "sparse_moe_hybrid": "Sparse MoE + Hybrid Attention",
}

TIER_EN = {
    "lab_verified": "Lab Verified",
    "vendor_reported": "Vendor Measured",
    "vendor_repo": "Vendor Repo",
    "community_verified": "Community Verified",
    "community_pr": "Community PR",
    "community_repo": "Community Repo",
    "sim_baseline": "Roofline Sim",
}

PAGE_CSS = """
:root {
  --bg:#ffffff; --surface:#ffffff; --subtle:#f8fafc; --border:#e5e7eb; --border-strong:#cbd5e1;
  --ink:#111827; --ink2:#374151; --muted:#6b7280; --accent:#111827;
  --green:#059669; --green-bg:#ecfdf5; --green-bd:#a7f3d0;
  --blue:#2563eb; --blue-bg:#eff6ff; --blue-bd:#bfdbfe;
  --amber:#d97706; --amber-bg:#fffbeb; --amber-bd:#fde68a;
  --rose:#e11d48; --rose-bg:#fff1f2; --rose-bd:#fecdd3;
  --font:-apple-system,BlinkMacSystemFont,"Inter","SF Pro Text","PingFang SC","Segoe UI",Roboto,sans-serif;
  --mono:"JetBrains Mono",ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace;
}
*{box-sizing:border-box}
body{margin:0;font-family:var(--font);color:var(--ink);background:var(--bg);line-height:1.55;-webkit-font-smoothing:antialiased}
a{color:var(--blue);text-decoration:none}
a:hover{text-decoration:underline}
.topbar{position:sticky;top:0;z-index:20;background:rgba(255,255,255,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--border)}
.topbar-in{max-width:1160px;margin:0 auto;padding:12px 20px;display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);font-weight:800;font-size:16px;letter-spacing:-.02em}
.brand:hover{text-decoration:none}
.brand-mark{width:26px;height:26px;border-radius:7px;background:#111827;color:#10b981;display:inline-flex;align-items:center;justify-content:center;font-family:var(--mono);font-size:14px;font-weight:800}
.nav{display:flex;gap:14px;align-items:center;flex-wrap:wrap;font-size:13px;font-weight:600}
.nav a{color:var(--ink2)}
.nav a.active{color:var(--ink);text-decoration:underline;text-underline-offset:4px}
.btn{display:inline-flex;align-items:center;gap:6px;padding:7px 12px;border-radius:8px;border:1px solid var(--border-strong);background:var(--surface);color:var(--ink);font-size:13px;font-weight:600;cursor:pointer;text-decoration:none}
.btn:hover{background:var(--subtle);text-decoration:none}
.btn-dark{background:#111827;color:#fff;border-color:#111827}
.btn-dark:hover{background:#1f2937;color:#fff}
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


def _jsonld_script(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, allow_nan=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{raw}</script>'


def _fmt_price(price) -> str:
    try:
        p = float(price or 0)
    except (TypeError, ValueError):
        return "Undisclosed"
    if p <= 0:
        return "Undisclosed"
    return f"${p:g}"


def _fmt_tps(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return "—"
    if f <= 0:
        return "—"
    return f"{f:.2f}" if f < 10 else f"{f:.1f}"


def _q35_pill(status: str) -> str:
    lbl, cls = Q35_META.get(status or "", ("Unknown", "pill-gray"))
    return f'<span class="pill {cls}">{_esc(lbl)}</span>'


def _tier_pill(tier: str) -> str:
    lbl = TIER_EN.get(tier, tier)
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


def _render_shell(title: str, description: str, canonical_path: str, active_nav: str, body_html: str, jsonld_list=None, keywords: str = "") -> str:
    canonical = f"{SITE_URL}{canonical_path}"
    jsonld_html = "\n".join(_jsonld_script(j) for j in (jsonld_list or []))
    kw_meta = f'\n<meta name="keywords" content="{_esc(keywords)}" />' if keywords else ""
    nav_items = [
        ("/", "Live App", "home"),
        ("/chips/", "Chips (82)", "chips"),
        ("/models/", "Models (15)", "models"),
        ("/vs/", "VS Comparisons", "vs"),
        ("/llms.txt", "llms.txt", "llms"),
    ]
    nav_html = "".join(
        f'<a href="{href}" class="{"active" if key == active_nav else ""}">{_esc(label)}</a>'
        for href, label, key in nav_items
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{_esc(title)}</title>
<meta name="description" content="{_esc(description)}" />{kw_meta}
<link rel="canonical" href="{_esc(canonical)}" />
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
<style>{PAGE_CSS}</style>
</head>
<body>
<header class="topbar">
  <div class="topbar-in">
    <a class="brand" href="/"><span class="brand-mark">X</span><span>XChips</span></a>
    <nav class="nav">
      {nav_html}
      <a class="btn btn-dark" href="{_esc(GITHUB_URL)}" target="_blank" rel="noopener">GitHub ↗</a>
    </nav>
  </div>
</header>
<main class="wrap">
{body_html}
<footer class="footer">
  <div><strong>XChips (xchips.org)</strong> — Open Edge AI Chip Speed &amp; Score Benchmark · Calibrated Roofline (2.00% MAPE)</div>
  <div>
    <a href="/">Interactive Leaderboard</a> ·
    <a href="/chips/">82 Chips</a> ·
    <a href="/models/">15 Models</a> ·
    <a href="/vs/">VS</a> ·
    <a href="/llms.txt">llms.txt</a> ·
    <a href="/data/arena_bundle.json">JSON API</a> ·
    <a href="{_esc(GITHUB_URL)}" target="_blank" rel="noopener">Submit via PR</a>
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

    # Subtle engineering grid
    for x in range(0, W, 48):
        draw.line([(x, 0), (x, H)], fill="#141e33", width=1)
    for y in range(0, H, 48):
        draw.line([(0, y), (W, y)], fill="#141e33", width=1)

    # Emerald top accent stripe
    draw.rectangle([(0, 0), (W, 8)], fill="#10b981")

    # Brand pill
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

    # Dynamic real verified highlights from arena DB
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
        "Qwen3.5 GatedDeltaNet NPU Matrix  ·  Gemma 4 E2B  ·  35B MoE  ·  ModelScope / HuggingFace / GitHub",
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


def _write_llms_txt(chips, models, subs, ov_stats, lb_by_model):
    q35_groups = {k: [] for k in arena.VALID_QWEN35_NPU_STATUSES}
    for c in chips:
        st = (c.get("usage") or {}).get("qwen35_npu_status", "nda_unverified")
        q35_groups.setdefault(st, []).append(c["name"])

    lines = [
        "# XChips — Edge AI Chip Speed & Score Benchmark",
        "",
        f"> Canonical URL: {SITE_URL}/",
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
        "- Unified 0.85 RAM OOM cap across simulation and community submission validation (multi-chip cascades compute `effective_ram_gb = ram_gb * chip_count` and `effective_price_usd = price_usd * chip_count`).",
        "- Strict provenance separation: `lab_verified`, `vendor_reported`, `vendor_repo`, `community_verified`, `community_pr`, and `community_repo` are never conflated with `sim_baseline` Roofline projections.",
        "- Multi-hub reproducibility: 100% of verified submissions carry `https://` links (ModelScope, HuggingFace, GitHub, Modelers, Gitee), `repro_cmd`, and `parity` checks.",
        "- Tracks `Qwen3.5` Hybrid GatedDeltaNet NPU vs CPU fallback reality (`verified_native`, `partial_constrained`, `cpu_gpu_only`, `unsupported`, `nda_unverified`).",
        "",
        "## Verified Highlights by Headline Model",
    ]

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
    for mid in headline_models:
        m = model_map.get(mid)
        if not m:
            continue
        lb = lb_by_model[mid]
        verified = [e for e in lb["entries"] if e["verification_tier"] != "sim_baseline"]
        verified.sort(key=lambda e: -float(e["decode_tps"]))
        lines.append(f"### {m['name']} ({SITE_URL}/models/{mid}/)")
        if not verified:
            lines.append("- Roofline projection only (no verified submissions yet).")
        else:
            for e in verified[:8]:
                cc = f" ({e['chip_count']}x)" if e.get("chip_count", 1) > 1 else ""
                price = _fmt_price(e["effective_price_usd"])
                eng = (e.get("best_recipe") or {}).get("engine", "")
                lines.append(
                    f"- {e['chip']['name']}{cc}: {e['decode_tps']} tok/s | "
                    f"Tier: {e['verification_tier']} | Engine: {eng} | Price: {price} | "
                    f"{SITE_URL}/chips/{e['chip_id']}/"
                )
        lines.append("")

    lines.extend([
        "## Qwen3.5 GatedDeltaNet NPU Support Summary (82 Chips)",
        f"- Verified Native NPU / GPU ({len(q35_groups['verified_native'])}): " + ", ".join(q35_groups["verified_native"]),
        f"- Partial / Constrained ({len(q35_groups['partial_constrained'])}): " + ", ".join(q35_groups["partial_constrained"]),
        f"- CPU / GPU Fallback Only ({len(q35_groups['cpu_gpu_only'])}): " + ", ".join(q35_groups["cpu_gpu_only"]),
        f"- Unsupported on NPU ({len(q35_groups['unsupported'])}): " + ", ".join(q35_groups["unsupported"]),
        f"- NDA / Unverified ({len(q35_groups['nda_unverified'])}): " + ", ".join(q35_groups["nda_unverified"]),
        "",
        "## Site Sections & Head-to-Head Comparisons",
        f"- Interactive App: {SITE_URL}/",
        f"- All 82 Chips Directory: {SITE_URL}/chips/",
        f"- All 15 Models Directory: {SITE_URL}/models/",
        f"- Head-to-Head Comparisons: {SITE_URL}/vs/",
    ])
    for slug, _a, _b, label in VS_PAIRS:
        lines.append(f"- {label}: {SITE_URL}/vs/{slug}/")
    lines.append("")

    (DOCS_DIR / "llms.txt").write_text("\n".join(lines), encoding="utf-8")


def _clean_subdir(path: pathlib.Path):
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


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


def _build_chip_pages(chips, models, subs, lb_by_model):
    chips_dir = DOCS_DIR / "chips"
    _clean_subdir(chips_dir)

    subs_by_chip = {}
    for s in subs:
        subs_by_chip.setdefault(s["chip_id"], []).append(s)

    vs_by_chip = {}
    for slug, a_id, b_id, label in VS_PAIRS:
        vs_by_chip.setdefault(a_id, []).append((slug, label))
        vs_by_chip.setdefault(b_id, []).append((slug, label))

    # Build index table rows
    dir_rows = []
    for c in sorted(chips, key=lambda x: (x.get("vendor", ""), x.get("name", ""))):
        cid = c["id"]
        u = c.get("usage") or {}
        q35 = u.get("qwen35_npu_status", "nda_unverified")
        c_subs = subs_by_chip.get(cid, [])
        top_q35 = next((e for e in lb_by_model["qwen35_2b"]["entries"] if e["chip_id"] == cid), None)
        q35_2b_txt = "OOM" if (top_q35 and top_q35["oom"]) else (f"{_fmt_tps(top_q35['decode_tps'])} tok/s" if top_q35 else "—")
        row_cls = ' class="verified-row"' if c_subs else ""
        dir_rows.append(
            f"<tr{row_cls}>"
            f'<td><a href="/chips/{_esc(cid)}/"><strong>{_esc(c["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(c.get("category", ""))}</div></td>'
            f'<td>{_esc(c.get("vendor", ""))}</td>'
            f'<td class="num">{_esc(c.get("ram_gb_default", ""))} GB</td>'
            f'<td class="num">{_esc(c.get("mem_bw_eff_gbs", ""))} GB/s</td>'
            f'<td class="num">{_esc(c.get("npu_tops_int8", 0))} TOPS</td>'
            f'<td class="num">{_esc(_fmt_price(c.get("price_usd")))}</td>'
            f'<td class="num">{_esc(q35_2b_txt)}</td>'
            f'<td>{_q35_pill(q35)}</td>'
            f'<td class="num">{len(c_subs)}</td>'
            f"</tr>"
        )

    dir_body = f"""
<div class="crumb"><a href="/">XChips</a> / <span>Chips</span></div>
<h1>All 82 Edge AI Chips &amp; NPU SoCs</h1>
<p class="lead">Every edge SoC, NPU coprocessor, SBC, and unified-memory desktop chip tracked by XChips, with effective DRAM bandwidth, TOPS, reference pricing, Qwen3.5 GatedDeltaNet NPU compatibility, and verified benchmark counts.</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="/">Open Interactive Leaderboard →</a>
  <a class="btn" href="/vs/">Head-to-Head Comparisons</a>
  <a class="btn" href="/models/">Browse 15 Models</a>
</div>
<div class="table-wrap">
  <table>
    <thead>
      <tr>
        <th>Chip</th><th>Vendor</th><th>RAM</th><th>Eff. BW</th><th>NPU (INT8)</th><th>Price</th><th>Qwen3.5-2B</th><th>Qwen3.5 NPU</th><th>Verified Subs</th>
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
                {"@type": "ListItem", "position": 1, "name": "XChips", "item": f"{SITE_URL}/"},
                {"@type": "ListItem", "position": 2, "name": "Chips", "item": f"{SITE_URL}/chips/"},
            ],
        }
    ]
    (chips_dir / "index.html").write_text(
        _render_shell(
            title="All 82 Edge AI Chips & NPU Benchmarks | XChips",
            description="Compare 82 edge AI chips, NPU SoCs, SBCs, and unified-memory accelerators: effective DRAM bandwidth, Qwen3.5 GatedDeltaNet NPU support, and verified LLM tok/s.",
            canonical_path="/chips/",
            active_nav="chips",
            body_html=dir_body,
            jsonld_list=dir_jsonld,
            keywords="edge AI chips, NPU SoC list, RK3588, RK3576, RK1828, AX8860, CIX P1, Jetson, Apple Silicon, Qwen3.5 NPU",
        ),
        encoding="utf-8",
    )

    # Individual chip pages
    for c in chips:
        cid = c["id"]
        c_dir = chips_dir / cid
        c_dir.mkdir(parents=True, exist_ok=True)
        u = arena._normalize_usage(c.get("usage"))
        q35 = u.get("qwen35_npu_status", "nda_unverified")
        c_subs = sorted(
            [arena._normalize_submission_view(s) for s in subs_by_chip.get(cid, [])],
            key=lambda x: (-float(x["decode_tps"]), x["model_id"]),
        )

        # Build 15-model table for this chip
        m_rows = []
        best_verified_entry = None
        for m in models:
            mid = m["id"]
            e = next(x for x in lb_by_model[mid]["entries"] if x["chip_id"] == cid)
            is_ver = e["verification_tier"] != "sim_baseline"
            if is_ver and (best_verified_entry is None or float(e["decode_tps"]) > float(best_verified_entry[0]["decode_tps"])):
                best_verified_entry = (e, m)
            tps_cell = '<span class="oom">OOM</span>' if e["oom"] else f'<strong>{_fmt_tps(e["decode_tps"])} tok/s</strong>'
            cc_note = f' <span class="pill pill-blue">{e["chip_count"]}× cascade</span>' if e.get("chip_count", 1) > 1 else ""
            pareto_note = ' <span class="pill pill-green">Pareto</span>' if e.get("is_pareto") else ""
            cpu_note = ' <span class="pill pill-amber">CPU Fallback</span>' if e.get("cpu_fallback") else ""
            row_cls = ' class="verified-row"' if is_ver else ""
            m_rows.append(
                f"<tr{row_cls}>"
                f'<td><a href="/models/{_esc(mid)}/"><strong>{_esc(m["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(PARADIGM_META.get(m.get("paradigm", ""), m.get("paradigm", "")))}</div></td>'
                f'<td class="num">{tps_cell}{cc_note}</td>'
                f'<td class="num">{_fmt_tps(e["sim_ar_tps"])} tok/s</td>'
                f'<td class="num">{_esc(e["arena_elo"])}</td>'
                f'<td class="num">{e["tps_per_dollar"]:.2f}</td>'
                f'<td class="num">{e["tps_per_watt"]:.2f}</td>'
                f'<td>{_tier_pill(e["verification_tier"])}{pareto_note}{cpu_note}</td>'
                f'<td><a href="/?chip={_esc(cid)}&amp;model={_esc(mid)}">Inspect →</a></td>'
                f"</tr>"
            )

        # Pick badge headline
        if best_verified_entry:
            be, bm = best_verified_entry
            badge_img, badge_md = _shields_badge(c["name"], bm["name"], f"{be['decode_tps']} tok/s", cid, verified=True)
        else:
            q25 = next(x for x in lb_by_model["qwen25_15b"]["entries"] if x["chip_id"] == cid)
            spd = "OOM" if q25["oom"] else f"{q25['sim_ar_tps']} tok/s (Sim)"
            badge_img, badge_md = _shields_badge(c["name"], "Qwen2.5-1.5B", spd, cid, verified=False, oom=q25["oom"])

        # Verified recipes section
        if c_subs:
            rec_cards = []
            for s in c_subs:
                links_html = _render_links_bar(s.get("links"))
                repro = s.get("repro_cmd") or ""
                parity = s.get("parity") or ""
                repro_html = f"<pre>{_esc(repro)}</pre>" if repro else ""
                notes_val = s.get("notes") or ""
                notes_html = f'<p style="font-size:13px;color:var(--ink2);margin:6px 0 0;">{_esc(notes_val)}</p>' if notes_val else ""
                rec_cards.append(
                    f'<div class="card">'
                    f'<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;align-items:center;">'
                    f'<div><strong>{_esc(s["model_id"])}</strong> · {_esc(s.get("engine", ""))} · <code>{_esc(s.get("quant", ""))}</code></div>'
                    f'<div>{_tier_pill(s["verification_tier"])} <strong class="num" style="margin-left:6px">{_esc(s["decode_tps"])} tok/s</strong></div>'
                    f'</div>'
                    f'<div style="font-size:12.5px;color:var(--muted);margin-top:4px;">Author: {_esc(s.get("author", ""))} · Parity: {_esc(parity)}</div>'
                    f'{repro_html}'
                    f'{notes_html}'
                    f'{links_html}'
                    f"</div>"
                )
            recipes_section = f'<h2>Verified Recipes &amp; Repro Commands ({len(c_subs)})</h2><div style="display:flex;flex-direction:column;gap:12px;">{"".join(rec_cards)}</div>'
        else:
            recipes_section = (
                '<h2>Verified Recipes (0 yet — Roofline Projected)</h2>'
                '<div class="card"><p style="margin:0;">Have this board on your desk? '
                f'<a href="/?chip={_esc(cid)}">Submit a verified tok/s measurement with a GitHub / ModelScope link</a> '
                'to turn this chip green on XChips.</p></div>'
            )

        # SDK & Gotchas
        usage_links = _render_links_bar(u.get("links"))
        gotchas = u.get("gotchas") or []
        gotchas_html = f'<ul class="gotchas">{"".join(f"<li>{_esc(g)}</li>" for g in gotchas)}</ul>' if gotchas else ""
        quickstart_html = f'<pre>{_esc(u.get("quickstart_cmd"))}</pre>' if u.get("quickstart_cmd") else ""

        # Related VS links
        rel_vs = vs_by_chip.get(cid, [])
        vs_html = ""
        if rel_vs:
            vs_links = "".join(f'<a class="chip-link" href="/vs/{_esc(slug)}/">{_esc(lbl)} →</a>' for slug, lbl in rel_vs)
            vs_html = f'<h2>Head-to-Head Comparisons</h2><div class="link-row">{vs_links}</div>'

        ram_opts = ", ".join(f"{r}GB" for r in (c.get("ram_gb_options") or [c.get("ram_gb_default")]))
        meta_desc = (
            f"{c['name']} ({c.get('vendor', '')}) edge AI LLM benchmark: {c.get('mem_bw_eff_gbs')} GB/s effective DRAM BW, "
            f"{c.get('npu_tops_int8', 0)} TOPS INT8, {_fmt_price(c.get('price_usd'))}, "
            f"Qwen3.5 NPU status: {Q35_META.get(q35, ('Unknown',))[0]}. "
            f"{len(c_subs)} verified recipes across 15 models on XChips."
        )

        body = f"""
<div class="crumb"><a href="/">XChips</a> / <a href="/chips/">Chips</a> / <span>{_esc(c["name"])}</span></div>
<h1>{_esc(c["name"])} — Edge AI LLM Benchmark &amp; Specs</h1>
<p class="lead">{_esc(c.get("notes") or f"{c['name']} by {c.get('vendor', '')}: Roofline-calibrated and community-verified LLM decode speeds across 15 edge models.")}</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="/?chip={_esc(cid)}">Open {_esc(c["name"])} in Live App →</a>
  {_q35_pill(q35)}
  {f'<span class="pill pill-green">{len(c_subs)} Verified Recipes</span>' if c_subs else '<span class="pill pill-gray">Roofline Projected</span>'}
</div>

<div class="grid">
  <div class="card"><div class="stat-k">Vendor &amp; Process</div><div class="stat-v" style="font-size:16px">{_esc(c.get("vendor", ""))}</div><div class="stat-s">{_esc(c.get("process_nm", "—"))} nm · {_esc(c.get("category", ""))}</div></div>
  <div class="card"><div class="stat-k">Effective DRAM BW</div><div class="stat-v">{_esc(c.get("mem_bw_eff_gbs", "—"))} GB/s</div><div class="stat-s">Peak {_esc(c.get("mem_bw_peak_gbs", "—"))} GB/s · {_esc(c.get("mem_type", ""))}</div></div>
  <div class="card"><div class="stat-k">Memory</div><div class="stat-v">{_esc(c.get("ram_gb_default", "—"))} GB</div><div class="stat-s">Options: {_esc(ram_opts)}</div></div>
  <div class="card"><div class="stat-k">NPU / GPU</div><div class="stat-v">{_esc(c.get("npu_tops_int8", 0))} TOPS</div><div class="stat-s">INT4: {_esc(c.get("npu_tops_int4", 0))} TOPS · GPU {_esc(c.get("gpu_tflops_fp16", 0))} TF</div></div>
  <div class="card"><div class="stat-k">TDP &amp; Ref. Price</div><div class="stat-v">{_esc(_fmt_price(c.get("price_usd")))}</div><div class="stat-s">{_esc(c.get("tdp_w", "—"))} W TDP</div></div>
</div>

<h2>15-Model LLM Speed Table ({_esc(c["name"])})</h2>
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>Model</th><th>Best Decode</th><th>Roofline Sim</th><th>ChipScore</th><th>tok/s/$</th><th>tok/s/W</th><th>Provenance</th><th>Live</th></tr>
    </thead>
    <tbody>{"".join(m_rows)}</tbody>
  </table>
</div>

{recipes_section}

<h2>SDK, Runtime &amp; Deployment Guide</h2>
<div class="card">
  <div><strong>SDK:</strong> {_esc(u.get("sdk_name") or "—")} · <strong>Runtimes:</strong> {_esc(", ".join(u.get("supported_runtimes") or []))}</div>
  <div style="font-size:13px;color:var(--muted);margin-top:4px;"><strong>OS:</strong> {_esc(", ".join(u.get("os_support") or []))} · <strong>Quant:</strong> {_esc(", ".join(u.get("quant_formats") or []))}</div>
  {usage_links}
  {quickstart_html}
  {f"<h3>Known Pitfalls &amp; Notes</h3>{gotchas_html}" if gotchas_html else ""}
</div>

{vs_html}

<h2>Embed XChips Benchmark Badge</h2>
<div class="badge-box">
  <div><img src="{_esc(badge_img)}" alt="XChips badge for {_esc(c['name'])}" /></div>
  <pre>{_esc(badge_md)}</pre>
</div>
"""
        jsonld = [
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "XChips", "item": f"{SITE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Chips", "item": f"{SITE_URL}/chips/"},
                    {"@type": "ListItem", "position": 3, "name": c["name"], "item": f"{SITE_URL}/chips/{cid}/"},
                ],
            },
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "headline": f"{c['name']} Edge AI LLM Benchmark & NPU Speeds",
                "description": meta_desc,
                "url": f"{SITE_URL}/chips/{cid}/",
                "publisher": {"@type": "Organization", "name": "XChips", "url": f"{SITE_URL}/"},
            },
        ]
        (c_dir / "index.html").write_text(
            _render_shell(
                title=f"{c['name']} LLM Benchmark — Decode tok/s, Qwen3.5 NPU & Specs | XChips",
                description=meta_desc,
                canonical_path=f"/chips/{cid}/",
                active_nav="chips",
                body_html=body,
                jsonld_list=jsonld,
                keywords=f"{c['name']} LLM benchmark, {c['name']} tok/s, {c['name']} Qwen3.5, {c.get('vendor', '')} NPU, XChips",
            ),
            encoding="utf-8",
        )


def _build_model_pages(chips, models, lb_by_model):
    models_dir = DOCS_DIR / "models"
    _clean_subdir(models_dir)

    dir_rows = []
    for m in models:
        mid = m["id"]
        lb = lb_by_model[mid]
        ver = [e for e in lb["entries"] if e["verification_tier"] != "sim_baseline"]
        top_v = max(ver, key=lambda x: float(x["decode_tps"])) if ver else None
        fp = sim.model_footprint(m, kv_len=m.get("default_kv_len", 256))
        top_str = f"{top_v['chip']['name']} ({_fmt_tps(top_v['decode_tps'])} tok/s)" if top_v else "Roofline only"
        dir_rows.append(
            f'<tr class="{"verified-row" if ver else ""}">'
            f'<td><a href="/models/{_esc(mid)}/"><strong>{_esc(m["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(m.get("family", ""))}</div></td>'
            f'<td>{_esc(PARADIGM_META.get(m.get("paradigm", ""), m.get("paradigm", "")))}</td>'
            f'<td class="num">{_esc(m.get("total_params_b", "—"))}B / {_esc(m.get("active_params_b", "—"))}B</td>'
            f'<td class="num">{fp["rss_mb"]:.0f} MB</td>'
            f'<td class="num">{len(ver)}</td>'
            f'<td>{_esc(top_str)}</td>'
            f"</tr>"
        )

    dir_body = f"""
<div class="crumb"><a href="/">XChips</a> / <span>Models</span></div>
<h1>All 15 Benchmarked Edge AI Models</h1>
<p class="lead">Four model paradigms tracked across 82 edge chips: Dense GQA Transformers, Qwen3.5 Hybrid GatedDeltaNet, Gemma 4 / Edge-v2.3 Multimodal Omni, and Qwen3.5-35B-A3B Sparse MoE.</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="/">Open Interactive Leaderboard →</a>
  <a class="btn" href="/chips/">Browse 82 Chips</a>
  <a class="btn" href="/vs/">Head-to-Head Comparisons</a>
</div>
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>Model</th><th>Paradigm</th><th>Total / Active</th><th>Est. RSS</th><th>Verified Chips</th><th>Fastest Verified</th></tr>
    </thead>
    <tbody>{"".join(dir_rows)}</tbody>
  </table>
</div>
"""
    (models_dir / "index.html").write_text(
        _render_shell(
            title="All 15 Edge AI Models — Qwen3.5, Gemma 4, 35B MoE Leaderboards | XChips",
            description="Compare edge chip decode speed (tok/s) across 15 LLMs and multimodal models including Qwen3.5-0.8B/2B/4B, Qwen3.5-35B-A3B MoE, Gemma 4 E2B, and Qwen3-4B.",
            canonical_path="/models/",
            active_nav="models",
            body_html=dir_body,
            jsonld_list=[
                {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "XChips", "item": f"{SITE_URL}/"},
                        {"@type": "ListItem", "position": 2, "name": "Models", "item": f"{SITE_URL}/models/"},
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

        rows = []
        for e in entries:
            is_ver = e["verification_tier"] != "sim_baseline"
            tps_txt = '<span class="oom">OOM</span>' if e["oom"] else f'<strong>{_fmt_tps(e["decode_tps"])} tok/s</strong>'
            cc = f' <span class="pill pill-blue">{e["chip_count"]}×</span>' if e.get("chip_count", 1) > 1 else ""
            par = ' <span class="pill pill-green">Pareto</span>' if e.get("is_pareto") else ""
            cpu = ' <span class="pill pill-amber">CPU Fallback</span>' if e.get("cpu_fallback") else ""
            rows.append(
                f'<tr class="{"verified-row" if is_ver else ""}">'
                f'<td class="num">#{e["rank"]}</td>'
                f'<td><a href="/chips/{_esc(e["chip_id"])}/"><strong>{_esc(e["chip"]["name"])}</strong></a><div style="font-size:12px;color:var(--muted)">{_esc(e["chip"]["vendor"])} · {_esc(_fmt_price(e["effective_price_usd"]))}</div></td>'
                f'<td class="num">{tps_txt}{cc}</td>'
                f'<td class="num">{e["arena_elo"]}</td>'
                f'<td class="num">{e["tps_per_dollar"]:.2f}</td>'
                f'<td class="num">{e["tps_per_watt"]:.2f}</td>'
                f'<td>{_tier_pill(e["verification_tier"])}{par}{cpu}</td>'
                f'<td><a href="/?chip={_esc(e["chip_id"])}&amp;model={_esc(mid)}">Inspect →</a></td>'
                f"</tr>"
            )

        meta_desc = (
            f"{m['name']} edge hardware leaderboard across 82 SoCs & NPUs: {len(ver_entries)} verified chip benchmarks, "
            f"{fp['rss_mb']:.0f} MB footprint, {oom_count} OOM chips, tok/s/$, and Qwen3.5/Gemma 4 NPU compatibility on XChips."
        )
        body = f"""
<div class="crumb"><a href="/">XChips</a> / <a href="/models/">Models</a> / <span>{_esc(m["name"])}</span></div>
<h1>{_esc(m["name"])} — Edge Chip Leaderboard (82 SoCs)</h1>
<p class="lead">{_esc(PARADIGM_META.get(m.get("paradigm", ""), m.get("paradigm", "")))} · {_esc(m.get("family", ""))} · Modalities: {_esc(", ".join(m.get("modalities") or ["text"]))}.</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="/?model={_esc(mid)}">Filter {_esc(m["name"])} in Live App →</a>
  <span class="pill pill-green">{len(ver_entries)} Verified Chips</span>
  <span class="pill pill-rose">{oom_count} Chips OOM</span>
</div>
{mlinks}

<div class="grid">
  <div class="card"><div class="stat-k">Total / Active Params</div><div class="stat-v">{_esc(m.get("total_params_b", "—"))}B / {_esc(m.get("active_params_b", "—"))}B</div><div class="stat-s">Vocab {_esc(m.get("vocab_size", "—"))}</div></div>
  <div class="card"><div class="stat-k">Est. Resident RSS</div><div class="stat-v">{fp["rss_mb"]:.0f} MB</div><div class="stat-s">Weights {fp.get("total_weights_mb", fp["weights_mb"]):.0f} MB</div></div>
  <div class="card"><div class="stat-k">1-Token Read Bytes</div><div class="stat-v">{fp["weights_mb"]:.0f} MB</div><div class="stat-s">KV @ {m.get("default_kv_len", 256)}: {fp["kv_mb"]:.1f} MB</div></div>
  <div class="card"><div class="stat-k">Layers / Width</div><div class="stat-v">{_esc(m.get("n_layers", "—"))}L</div><div class="stat-s">d_model {_esc(m.get("d_model", "—"))} · {_esc(m.get("architecture", ""))}</div></div>
</div>

<h2>All 82 Chips Ranked for {_esc(m["name"])}</h2>
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>Rank</th><th>Chip</th><th>Decode Speed</th><th>ChipScore</th><th>tok/s/$</th><th>tok/s/W</th><th>Provenance</th><th>Live</th></tr>
    </thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
"""
        jsonld = [
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "XChips", "item": f"{SITE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "Models", "item": f"{SITE_URL}/models/"},
                    {"@type": "ListItem", "position": 3, "name": m["name"], "item": f"{SITE_URL}/models/{mid}/"},
                ],
            },
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "headline": f"{m['name']} Edge AI Chip Benchmark Leaderboard",
                "description": meta_desc,
                "url": f"{SITE_URL}/models/{mid}/",
                "publisher": {"@type": "Organization", "name": "XChips", "url": f"{SITE_URL}/"},
            },
        ]
        (m_dir / "index.html").write_text(
            _render_shell(
                title=f"{m['name']} Edge Chip Leaderboard — Real tok/s on 82 SoCs | XChips",
                description=meta_desc,
                canonical_path=f"/models/{mid}/",
                active_nav="models",
                body_html=body,
                jsonld_list=jsonld,
                keywords=f"{m['name']} benchmark, {m['name']} tok/s, {m['name']} NPU, edge AI leaderboard, XChips",
            ),
            encoding="utf-8",
        )


def _build_vs_pages(chips, models, lb_by_model):
    vs_dir = DOCS_DIR / "vs"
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
            f'<h3 style="margin-top:0;"><a href="/vs/{_esc(slug)}/">{_esc(label)}</a></h3>'
            f'<div style="font-size:13px;color:var(--ink2);margin-bottom:8px;">'
            f'<strong>{_esc(ca["name"])}</strong> ({_esc(_fmt_price(ca.get("price_usd")))}, {_esc(ca.get("mem_bw_eff_gbs"))} GB/s) vs '
            f'<strong>{_esc(cb["name"])}</strong> ({_esc(_fmt_price(cb.get("price_usd")))}, {_esc(cb.get("mem_bw_eff_gbs"))} GB/s)'
            f'</div>'
            f'<div style="font-size:12.5px;color:var(--muted);">Qwen3.5-2B: <span class="num">{_esc(sa)}</span> vs <span class="num">{_esc(sb)}</span></div>'
            f"</div>"
        )

        # Individual VS page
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
                winner = "Both OOM"
                ratio = "—"
                ties += 1
            elif a_val > b_val * 1.02:
                winner = ca["name"]
                ratio = f"{a_val / b_val:.2f}×" if b_val > 0 else "Only fit"
                wins_a += 1
            elif b_val > a_val * 1.02:
                winner = cb["name"]
                ratio = f"{b_val / a_val:.2f}×" if a_val > 0 else "Only fit"
                wins_b += 1
            else:
                winner = "Tie"
                ratio = "~1.0×"
                ties += 1

            a_cell = '<span class="oom">OOM</span>' if ea["oom"] else f'<span class="{"win" if winner == ca["name"] else ""}">{_fmt_tps(a_val)} tok/s</span>'
            b_cell = '<span class="oom">OOM</span>' if eb["oom"] else f'<span class="{"win" if winner == cb["name"] else ""}">{_fmt_tps(b_val)} tok/s</span>'
            m_rows.append(
                f"<tr>"
                f'<td><a href="/models/{_esc(mid)}/"><strong>{_esc(m["name"])}</strong></a></td>'
                f'<td class="num">{a_cell} {_tier_pill(ea["verification_tier"])}</td>'
                f'<td class="num">{b_cell} {_tier_pill(eb["verification_tier"])}</td>'
                f'<td class="num">{_esc(ratio)}</td>'
                f'<td><strong>{_esc(winner)}</strong></td>'
                f"</tr>"
            )

        meta_desc = (
            f"{ca['name']} vs {cb['name']} LLM inference benchmark across 15 models: decode tok/s, "
            f"effective DRAM bandwidth ({ca.get('mem_bw_eff_gbs')} vs {cb.get('mem_bw_eff_gbs')} GB/s), "
            f"price ({_fmt_price(ca.get('price_usd'))} vs {_fmt_price(cb.get('price_usd'))}), TDP, and Qwen3.5 NPU support."
        )

        vs_body = f"""
<div class="crumb"><a href="/">XChips</a> / <a href="/vs/">VS</a> / <span>{_esc(label)}</span></div>
<h1>{_esc(ca["name"])} vs {_esc(cb["name"])} — Edge AI LLM Benchmark</h1>
<p class="lead">Data-backed comparison across all 15 XChips models. Head-to-head decode speed tally: <strong>{_esc(ca["name"])} wins {wins_a}</strong> · <strong>{_esc(cb["name"])} wins {wins_b}</strong> · Ties/Both OOM: {ties}.</p>
<div class="hero-actions">
  <a class="btn btn-dark" href="/?view=compare">Open Live PK View →</a>
  <a class="btn" href="/chips/{_esc(a_id)}/">{_esc(ca["name"])} Page</a>
  <a class="btn" href="/chips/{_esc(b_id)}/">{_esc(cb["name"])} Page</a>
</div>

<div class="grid-2">
  <div class="card">
    <h3 style="margin-top:0;"><a href="/chips/{_esc(a_id)}/">{_esc(ca["name"])}</a> ({_esc(ca.get("vendor", ""))})</h3>
    <div style="margin-bottom:8px;">{_q35_pill(ua.get("qwen35_npu_status", "nda_unverified"))}</div>
    <div style="font-size:13.5px;color:var(--ink2);">
      <strong>RAM:</strong> {_esc(ca.get("ram_gb_default"))} GB · <strong>Eff. BW:</strong> {_esc(ca.get("mem_bw_eff_gbs"))} GB/s<br/>
      <strong>NPU:</strong> {_esc(ca.get("npu_tops_int8", 0))} TOPS INT8 · <strong>TDP:</strong> {_esc(ca.get("tdp_w"))} W · <strong>Price:</strong> {_esc(_fmt_price(ca.get("price_usd")))}<br/>
      <strong>SDK:</strong> {_esc(ua.get("sdk_name") or "—")}
    </div>
  </div>
  <div class="card">
    <h3 style="margin-top:0;"><a href="/chips/{_esc(b_id)}/">{_esc(cb["name"])}</a> ({_esc(cb.get("vendor", ""))})</h3>
    <div style="margin-bottom:8px;">{_q35_pill(ub.get("qwen35_npu_status", "nda_unverified"))}</div>
    <div style="font-size:13.5px;color:var(--ink2);">
      <strong>RAM:</strong> {_esc(cb.get("ram_gb_default"))} GB · <strong>Eff. BW:</strong> {_esc(cb.get("mem_bw_eff_gbs"))} GB/s<br/>
      <strong>NPU:</strong> {_esc(cb.get("npu_tops_int8", 0))} TOPS INT8 · <strong>TDP:</strong> {_esc(cb.get("tdp_w"))} W · <strong>Price:</strong> {_esc(_fmt_price(cb.get("price_usd")))}<br/>
      <strong>SDK:</strong> {_esc(ub.get("sdk_name") or "—")}
    </div>
  </div>
</div>

<h2>15-Model Decode Speed Comparison</h2>
<div class="table-wrap">
  <table>
    <thead>
      <tr><th>Model</th><th>{_esc(ca["name"])}</th><th>{_esc(cb["name"])}</th><th>Margin</th><th>Faster Chip</th></tr>
    </thead>
    <tbody>{"".join(m_rows)}</tbody>
  </table>
</div>
"""
        jsonld = [
            {
                "@context": "https://schema.org",
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "XChips", "item": f"{SITE_URL}/"},
                    {"@type": "ListItem", "position": 2, "name": "VS", "item": f"{SITE_URL}/vs/"},
                    {"@type": "ListItem", "position": 3, "name": label, "item": f"{SITE_URL}/vs/{slug}/"},
                ],
            },
            {
                "@context": "https://schema.org",
                "@type": "TechArticle",
                "headline": f"{label} Edge AI LLM Benchmark Comparison",
                "description": meta_desc,
                "url": f"{SITE_URL}/vs/{slug}/",
                "publisher": {"@type": "Organization", "name": "XChips", "url": f"{SITE_URL}/"},
            },
        ]
        (pair_dir / "index.html").write_text(
            _render_shell(
                title=f"{label} LLM Benchmark — tok/s, Bandwidth & Qwen3.5 NPU | XChips",
                description=meta_desc,
                canonical_path=f"/vs/{slug}/",
                active_nav="vs",
                body_html=vs_body,
                jsonld_list=jsonld,
                keywords=f"{ca['name']} vs {cb['name']}, {ca['name']} LLM, {cb['name']} LLM, edge AI chip comparison, XChips",
            ),
            encoding="utf-8",
        )

    vs_idx_body = f"""
<div class="crumb"><a href="/">XChips</a> / <span>VS Comparisons</span></div>
<h1>Head-to-Head Edge AI Chip Comparisons</h1>
<p class="lead">Side-by-side LLM decode speeds, DRAM bandwidth ceilings, Qwen3.5 GatedDeltaNet NPU support, and pricing across the most debated edge AI chips and local LLM boards.</p>
<div class="grid-2">{"".join(cards_html)}</div>
"""
    (vs_dir / "index.html").write_text(
        _render_shell(
            title="Edge AI Chip Comparisons (RK3588, RK3576, Jetson, Apple M4/M6, AX8860) | XChips",
            description="Head-to-head LLM tok/s comparisons for edge AI hardware: RK3588 vs RK3576, RK1828 vs AX8860, Jetson Orin Nano Super vs Apple M4, DGX Spark vs M5 Max, Pi 5 vs RK3588.",
            canonical_path="/vs/",
            active_nav="vs",
            body_html=vs_idx_body,
            jsonld_list=[
                {
                    "@context": "https://schema.org",
                    "@type": "BreadcrumbList",
                    "itemListElement": [
                        {"@type": "ListItem", "position": 1, "name": "XChips", "item": f"{SITE_URL}/"},
                        {"@type": "ListItem", "position": 2, "name": "VS", "item": f"{SITE_URL}/vs/"},
                    ],
                }
            ],
        ),
        encoding="utf-8",
    )


def _write_sitemap(chips, models):
    today = datetime.date.today().isoformat()
    urls = [
        ("/", "1.0"),
        ("/chips/", "0.9"),
        ("/models/", "0.9"),
        ("/vs/", "0.9"),
        ("/llms.txt", "0.8"),
    ]
    for m in models:
        urls.append((f"/models/{m['id']}/", "0.85"))
    for slug, _a, _b, _lbl in VS_PAIRS:
        urls.append((f"/vs/{slug}/", "0.85"))
    for c in chips:
        urls.append((f"/chips/{c['id']}/", "0.8"))

    entries = [
        f"  <url><loc>{_esc(SITE_URL + path)}</loc><lastmod>{today}</lastmod><priority>{prio}</priority></url>"
        for path, prio in urls
    ]
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    (DOCS_DIR / "sitemap.xml").write_text(xml, encoding="utf-8")
    return len(urls)


def build():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    chips, models, subs = arena.load_arena_db()
    ov = arena.get_overview()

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

    # Precompute leaderboards for programmatic SEO pages
    lb_by_model = {m["id"]: arena.get_leaderboard(model_id=m["id"], sort_by="arena_elo") for m in models}

    _write_favicon()
    og_ok = _write_og_card(ov["stats"])
    _write_robots()
    _write_llms_txt(chips, models, subs, ov["stats"], lb_by_model)
    _build_chip_pages(chips, models, subs, lb_by_model)
    _build_model_pages(chips, models, lb_by_model)
    _build_vs_pages(chips, models, lb_by_model)
    sitemap_count = _write_sitemap(chips, models)

    print(
        f"Built XChips static site into docs/: index.html + arena_bundle.json ({bundle_path.stat().st_size:,} bytes) "
        f"+ {len(chips)} chip pages + {len(models)} model pages + {len(VS_PAIRS)} vs pages "
        f"+ sitemap.xml ({sitemap_count} URLs) + llms.txt + robots.txt + favicon.svg"
        + (" + og-card.png" if og_ok else " (PIL missing: skipped og-card.png)")
    )


if __name__ == "__main__":
    build()
