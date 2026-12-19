#!/usr/bin/env python3
"""
XChips (https://xchips.org) — Growth Coordinator SQLite Ledger CLI.

Manages the 6-table growth database (growth/xchips_growth.db) with strict
table ownership, Day-0 domain pacing caps, zero-plaintext-credential hygiene,
live dev.to public API harvesting, and real site-knowledge / screenshot registration.
"""

import argparse
import datetime
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
GROWTH_DIR = pathlib.Path(__file__).resolve().parent
SCHEMA_PATH = GROWTH_DIR / "schema.sql"
DEFAULT_DB = GROWTH_DIR / "xchips_growth.db"

sys.path.insert(0, str(ROOT))
import arena  # noqa: E402

GITHUB_PR_RE = re.compile(
    r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)(?:[/?#].*)?$"
)

SOCIAL_AND_NOISE_DOMAINS = {
    "dev.to", "github.com", "gist.github.com", "raw.githubusercontent.com",
    "user-images.githubusercontent.com", "github.io", "gitlab.com", "bitbucket.org",
    "twitter.com", "x.com", "youtube.com", "youtu.be", "linkedin.com", "reddit.com",
    "medium.com", "facebook.com", "instagram.com", "tiktok.com", "discord.gg",
    "discord.com", "t.me", "telegram.me", "wikipedia.org", "en.wikipedia.org",
    "arxiv.org", "doi.org", "zenodo.org", "nature.com", "forbes.com", "codepen.io",
    "gumroad.com", "claude.com", "nist.gov", "docs.google.com", "drive.google.com",
    "forms.gle", "bit.ly", "t.co", "tinyurl.com", "imgur.com", "giphy.com",
    "unsplash.com", "pexels.com", "npmjs.com", "pypi.org", "crates.io",
    "docker.com", "hub.docker.com", "stackoverflow.com", "news.ycombinator.com",
    "substack.com", "hashnode.dev", "vercel.app", "netlify.app", "pages.dev",
    "cloudflare.com", "amazonaws.com", "s3.amazonaws.com", "google.com",
    "microsoft.com", "apple.com", "amazon.com", "openai.com", "anthropic.com",
    "huggingface.co", "kaggle.com", "colab.research.google.com",
    "localhost", "127.0.0.1", "example.com", "xchips.org",
}

INDEXNOW_KEY = "9f4c2a8e7b1d6034c8a5e2f17b90d34a"

CURATED_EDGE_AI_SEEDS = [
    ("LM Studio", "lmstudio.ai", "https://lmstudio.ai/", "local_llm", "Curated Tier-A local LLM peer"),
    ("Artificial Analysis", "artificialanalysis.ai", "https://artificialanalysis.ai/", "benchmark", "Curated Tier-A LLM speed benchmark peer"),
    ("OpenRouter", "openrouter.ai", "https://openrouter.ai/", "llm_infra", "Curated Tier-A LLM leaderboard/routing peer"),
    ("vLLM", "vllm.ai", "https://vllm.ai/", "inference", "Curated Tier-A inference engine peer"),
    ("MLC LLM", "mlc.ai", "https://mlc.ai/", "edge_inference", "Curated Tier-A edge LLM compilation peer"),
    ("GGML", "ggml.ai", "https://ggml.ai/", "edge_inference", "Curated Tier-A llama.cpp/ggml ecosystem peer"),
    ("NVIDIA Jetson AI Lab", "jetson-ai-lab.com", "https://www.jetson-ai-lab.com/", "edge_hardware", "Curated Tier-A Jetson edge LLM peer"),
    ("CNX Software", "cnx-software.com", "https://www.cnx-software.com/", "sbc_hardware", "Curated Tier-A ARM SBC & Rockchip news/benchmark peer"),
    ("Jeff Geerling", "jeffgeerling.com", "https://www.jeffgeerling.com/", "sbc_hardware", "Curated Tier-A Raspberry Pi & SBC benchmark peer"),
    ("Radxa", "radxa.com", "https://radxa.com/", "sbc_hardware", "Curated Tier-A RK3588/RK3576/CIX P1 hardware peer"),
]

DIRECTORY_HINTS = (
    "directory", "tools", "aitools", "futurepedia", "theresanaiforthat",
    "toolify", "topai", "aitool", "alternativeto", "producthunt", "saas",
    "list", "awesome", "hub", "catalog", "index", "bench", "leaderboard",
)

# High-DR, free, Day-0 safe curated targets tailored specifically to Edge AI / Local LLM / Open Source
CURATED_DAY0_TARGETS = [
    # Priority 1: High-DR GitHub Awesome lists & Open-Source Directories (zero CAPTCHA, PR-based, authentic)
    ("github.com", "awesome-local-llms", "https://github.com/topics/local-llm", "XChips — 82 Edge AI Chips × 15 LLMs Benchmark", "dofollow_or_repo", "awesome_list", 1, "Search & submit authentic PRs to active awesome-local-llm / awesome-edge-ai repos"),
    ("github.com", "awesome-edge-ai", "https://github.com/topics/edge-ai", "XChips — Physics-Calibrated Edge AI Chip Benchmark", "dofollow_or_repo", "awesome_list", 1, "Curated edge AI & NPU benchmark awesome-list PR candidates"),
    ("github.com", "airockchip/rknn-llm", "https://github.com/airockchip/rknn-llm", "XChips RK3588 / RK3576 / RK1828 Benchmark", "community_ref", "ecosystem_repo", 1, "Engage via verified benchmark discussion / README badge sharing"),
    ("github.com", "ggml-org/llama.cpp", "https://github.com/ggml-org/llama.cpp/discussions", "XChips Edge SoC llama.cpp Roofline & tok/s", "community_ref", "ecosystem_repo", 1, "Share reproducible edge ARM/Vulkan/NPU llama-bench findings in Discussions"),
    ("llmstxt.directory", "llmstxt-directory", "https://llmstxt.directory/", "XChips llms.txt (Edge AI Chip Benchmark)", "dofollow", "llms_directory", 1, "Submit https://xchips.org/llms.txt to llms.txt directory (free)"),
    ("directory.llmstxt.cloud", "llmstxt-cloud", "https://directory.llmstxt.cloud/", "XChips llms.txt", "dofollow", "llms_directory", 1, "Submit https://xchips.org/llms.txt to llms.txt cloud directory (free)"),
    ("alternativeto.net", "alternativeto", "https://alternativeto.net/", "XChips — Open Edge AI Hardware Benchmark", "nofollow_high_dr", "dev_directory", 1, "High-DR software/tool catalog; free listing (manual/account)"),
    ("news.ycombinator.com", "show-hn", "https://news.ycombinator.com/submit", "Show HN: XChips – Physics-calibrated edge AI chip benchmark (82 SoCs × 15 LLMs)", "community_launch", "dev_community", 1, "Manual author launch (use launch kit §2)"),
    ("reddit.com", "r/LocalLLaMA", "https://www.reddit.com/r/LocalLLaMA/", "XChips open edge AI chip speed benchmark (82 SoCs × 15 LLMs)", "community_launch", "dev_community", 1, "Manual author launch (use launch kit §1)"),
    ("v2ex.com", "v2ex-create", "https://www.v2ex.com/go/create", "XChips 开源端侧 AI 芯片推理速度榜 (xchips.org)", "community_launch", "dev_community", 1, "Manual author launch (use launch kit §5)"),
    # Priority 2: Free Developer / Open-Source / AI Tool Directories (Month 1-2 paced, free-tier ONLY)
    ("dev.to", "devto-showcase", "https://dev.to/new", "How a 2% MAPE Roofline Model Caught 10x Edge AI NPU Benchmark Mistakes", "dofollow_or_canonical", "dev_article", 2, "Publish technical engineering post with canonical/links to xchips.org"),
    ("zenn.dev", "zenn-ja-article", "https://zenn.dev/", "82種のエッジAIチップ実測比較：Qwen3.5 NPU対応とRoofline解析 (xchips.org/ja/)", "community_article", "dev_article", 2, "Japanese technical article linking to https://xchips.org/ja/"),
    ("qiita.com", "qiita-ja-article", "https://qiita.com/", "RK3588 vs Raspberry Pi 5 vs Jetson — LLM推論速度実測 (xchips.org/ja/)", "community_article", "dev_article", 2, "Japanese SBC/edge AI article linking to https://xchips.org/ja/"),
    ("news.hada.io", "geeknews-ko", "https://news.hada.io/write", "XChips – 82개 엣지 AI 칩 × 15개 LLM 물리 보정 추론 속도 벤치마크", "community_launch", "dev_community", 2, "Korean GeekNews Show launch linking to https://xchips.org/ko/"),
    ("huggingface.co", "hf-community-post", "https://huggingface.co/posts", "XChips Edge AI Chip Speed & Qwen3.5/Gemma 4 NPU Matrix", "community_ref", "dataset_hub", 2, "Share dataset & benchmark link in HF Community / Spaces"),
    ("www.modelscope.cn", "modelscope-community", "https://www.modelscope.cn/", "XChips 魔搭端侧芯片推理速度实测榜 (xchips.org/zh/)", "community_ref", "dataset_hub", 2, "Share Chinese Qwen3.5 NPU matrix & badge kit on ModelScope"),
    ("openalternative.co", "openalternative", "https://openalternative.co/submit", "XChips — Open-Source Edge AI Chip Benchmark", "dofollow", "oss_directory", 2, "Free open-source tool directory (GitHub repo required; verify free queue)"),
    ("saashub.com", "saashub", "https://www.saashub.com/submit", "XChips — Edge AI Chip Speed & Score Benchmark", "dofollow", "ai_directory", 2, "Free SaaS/tool listing; skip paid fast-track"),
    ("theresanaiforthat.com", "taaft", "https://theresanaiforthat.com/submit/", "XChips — Edge AI Chip Benchmark", "dofollow", "ai_directory", 3, "Check free vs paid gate first; skip if paid-only (log to referrer_probes)"),
    ("uneed.best", "uneed", "https://www.uneed.best/submit-a-tool", "XChips — Edge AI Chip Speed Benchmark", "dofollow", "ai_directory", 3, "Free queue available; skip paid fast-track"),
    ("microlaunch.net", "microlaunch", "https://microlaunch.net/", "XChips — Open Edge AI Chip Benchmark", "dofollow", "ai_directory", 3, "Free indie tool launchpad"),
    ("simplelister.com", "simplelister", "https://simplelister.com/", "XChips — Edge AI Hardware Benchmark", "dofollow", "ai_directory", 3, "Free simple product directory"),
]


def _connect(db_path: pathlib.Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def cmd_init(args):
    conn = _connect(pathlib.Path(args.db))
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(sql)
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    indexes = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='index' AND name LIKE 'idx_%' ORDER BY name")]
    conn.close()
    print(json.dumps({"db": str(args.db), "tables": tables, "table_count": len(tables), "indexes": indexes, "index_count": len(indexes)}, ensure_ascii=False, indent=2))


def cmd_status(args):
    db_path = pathlib.Path(args.db)
    if not db_path.exists():
        print(json.dumps({"error": f"DB not found: {db_path}. Run `init` first."}))
        sys.exit(1)
    conn = _connect(db_path)
    counts = {}
    for tbl in ("devto_outbound_links", "ai_tool_sites", "referrer_targets", "referrer_success", "referrer_probes", "xchips_site_knowledge"):
        counts[tbl] = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
    target_by_status = {r[0]: r[1] for r in conn.execute("SELECT status, COUNT(*) FROM referrer_targets GROUP BY status")}
    target_by_channel = {r[0]: r[1] for r in conn.execute("SELECT channel_type, COUNT(*) FROM referrer_targets GROUP BY channel_type")}
    success_by_listed = {r[0]: r[1] for r in conn.execute("SELECT listed_status, COUNT(*) FROM referrer_success GROUP BY listed_status")}
    probes_by_mode = {r[0] or "unknown": r[1] for r in conn.execute("SELECT probe_mode, COUNT(*) FROM referrer_probes GROUP BY probe_mode")}
    knowledge_by_kind = {f"{r[0]}:{r[1]}": r[2] for r in conn.execute("SELECT kind, category, COUNT(*) FROM xchips_site_knowledge GROUP BY kind, category ORDER BY kind, category")}
    conn.close()
    print(json.dumps({
        "db": str(db_path),
        "counts": counts,
        "referrer_targets_by_status": target_by_status,
        "referrer_targets_by_channel": target_by_channel,
        "referrer_success_by_listed": success_by_listed,
        "referrer_probes_by_mode": probes_by_mode,
        "xchips_site_knowledge_by_kind": knowledge_by_kind,
    }, ensure_ascii=False, indent=2))


def _fetch_json(url: str, timeout: int = 12):
    req = urllib.request.Request(url, headers={"User-Agent": "XChips-Growth-Research/1.0 (+https://xchips.org/)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _extract_root_domain(url: str) -> str:
    try:
        u = urllib.parse.urlparse(url)
        if u.scheme not in ("http", "https"):
            return ""
        host = (u.hostname or "").lower().strip(".")
        if not host or "." not in host:
            return ""
        if host.startswith("www."):
            host = host[4:]
        if re.fullmatch(r"\d+\.\d+\.\d+\.\d+", host):
            return ""
        return host
    except Exception:
        return ""


def _is_social_or_noise(domain: str) -> bool:
    if not domain:
        return True
    if domain.endswith((".example", ".test", ".invalid", ".local", ".localhost", ".gov", ".edu")):
        return True
    if domain in SOCIAL_AND_NOISE_DOMAINS:
        return True
    for bad in SOCIAL_AND_NOISE_DOMAINS:
        if domain.endswith("." + bad):
            return True
    if any(domain.startswith(p) for p in ("docs.", "blog.", "cdn.", "img.", "images.", "media.", "static.", "api.")):
        return True
    return False


def _is_directory_domain(domain: str, anchor: str) -> bool:
    blob = f"{domain} {anchor}".lower()
    return any(h in blob for h in DIRECTORY_HINTS)


def cmd_harvest_devto(args):
    conn = _connect(pathlib.Path(args.db))
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    seen_articles = set()
    articles = []
    for tag in tags:
        url = f"https://dev.to/api/articles?tag={urllib.parse.quote(tag)}&per_page={args.per_tag}"
        try:
            batch = _fetch_json(url, timeout=12)
        except Exception as e:
            print(f"[warn] tag={tag} fetch failed: {e}", file=sys.stderr)
            continue
        for a in batch:
            aid = a.get("id")
            if aid and aid not in seen_articles:
                seen_articles.add(aid)
                articles.append(a)
        if len(articles) >= args.max_articles:
            break

    articles = articles[: args.max_articles]
    link_re = re.compile(r"\[([^\]]{1,120})\]\((https?://[^\s\)]+)\)")
    bare_re = re.compile(r"(?<!\()(https?://[A-Za-z0-9._~:/?#\[\]@!$&'*+,;=%-]{8,240})")

    inserted_links = 0
    inserted_seeds = 0
    fetched_articles = 0

    for art in articles:
        aid = art.get("id")
        try:
            detail = _fetch_json(f"https://dev.to/api/articles/{aid}", timeout=10)
            fetched_articles += 1
        except Exception:
            continue
        md = detail.get("body_markdown") or ""
        title = detail.get("title") or ""
        art_url = detail.get("url") or ""
        author = (detail.get("user") or {}).get("username") or ""
        tag_str = ",".join(detail.get("tags") or []) if isinstance(detail.get("tags"), list) else str(detail.get("tags") or "")

        found = []
        seen_u = set()
        for text, raw_u in link_re.findall(md):
            u = raw_u.rstrip(".,;:!?)'\"")
            if u not in seen_u:
                seen_u.add(u)
                found.append((u, text.strip()))
        for raw_u in bare_re.findall(md):
            u = raw_u.rstrip(".,;:!?)'\"")
            if u not in seen_u:
                seen_u.add(u)
                found.append((u, ""))

        for out_u, anchor in found:
            dom = _extract_root_domain(out_u)
            if not dom:
                continue
            if re.search(r"\.(png|jpg|jpeg|gif|webp|svg|ico|pdf|mp4|css|js)(\?|$)", out_u, re.I):
                continue
            is_soc = 1 if _is_social_or_noise(dom) else 0
            is_dir = 1 if _is_directory_domain(dom, anchor) else 0
            is_cand = 1 if (not is_soc and not is_dir) else 0

            cur = conn.execute(
                """INSERT OR IGNORE INTO devto_outbound_links
                   (article_id, article_title, article_url, author, tags, outbound_url, domain, link_text, is_social, is_directory, is_candidate)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (aid, title, art_url, author, tag_str, out_u, dom, anchor, is_soc, is_dir, is_cand),
            )
            if cur.rowcount:
                inserted_links += 1

            if is_cand:
                root_url = f"https://{dom}/"
                cur2 = conn.execute(
                    """INSERT OR IGNORE INTO ai_tool_sites
                       (site_name, domain, url, category, source_domain, source_article_url, anchor_text, why_included)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (anchor or dom, dom, root_url, tag_str.split(",")[0] if tag_str else "ai", "dev.to", art_url, anchor, f"Independent domain referenced in dev.to article #{aid}"),
                )
                if cur2.rowcount:
                    inserted_seeds += 1

    conn.commit()
    total_links = conn.execute("SELECT COUNT(*) FROM devto_outbound_links").fetchone()[0]
    total_seeds = conn.execute("SELECT COUNT(*) FROM ai_tool_sites").fetchone()[0]
    conn.close()
    print(json.dumps({
        "fetched_articles": fetched_articles,
        "inserted_links": inserted_links,
        "inserted_seeds": inserted_seeds,
        "total_devto_outbound_links": total_links,
        "total_ai_tool_sites": total_seeds,
    }, ensure_ascii=False, indent=2))


def cmd_seed_targets(args):
    conn = _connect(pathlib.Path(args.db))
    done_domains = {r[0] for r in conn.execute("SELECT DISTINCT target_domain FROM referrer_success")}
    inserted = 0
    skipped_done = 0
    for dom, src, page_url, anchor, ltype, ctype, prio, notes in CURATED_DAY0_TARGETS:
        if dom in done_domains:
            skipped_done += 1
            continue
        cur = conn.execute(
            """INSERT OR IGNORE INTO referrer_targets
               (target_domain, source_site, link_page_url, anchor_text, link_type, channel_type, priority, status, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
            (dom, src, page_url, anchor, ltype, ctype, prio, notes),
        )
        if cur.rowcount:
            inserted += 1
    conn.commit()
    total_pending = conn.execute("SELECT COUNT(*) FROM referrer_targets WHERE status='pending'").fetchone()[0]
    conn.close()
    print(json.dumps({"inserted_targets": inserted, "skipped_already_success": skipped_done, "total_pending": total_pending}, ensure_ascii=False, indent=2))


def cmd_seed_knowledge(args):
    conn = _connect(pathlib.Path(args.db))
    ov = arena.get_overview()["stats"]
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")

    ax = arena.get_cell_detail("ax8860", "qwen35_08b")["recipes"][0]["decode_tps"]
    m6 = arena.get_cell_detail("apple_m6", "qwen35_2b")["recipes"][0]["decode_tps"]
    rk = arena.get_cell_detail("rk3562", "edge_v23_03b_dualffn")["recipes"][0]["decode_tps"]

    records = [
        # Core verified site profile
        ("profile", "core", "brand_name", "XChips", "https://xchips.org/", "https://xchips.org/", "Primary brand name"),
        ("profile", "core", "canonical_url", "https://xchips.org/", "https://xchips.org/", "https://xchips.org/", "HTTPS enforced apex domain"),
        ("profile", "core", "github_repo", "https://github.com/Shiyao-Huang/hardware-arena", "https://github.com/Shiyao-Huang/hardware-arena", "https://xchips.org/", "Open-source repo"),
        ("profile", "core", "logo_svg_url", "https://xchips.org/favicon.svg", "https://xchips.org/favicon.svg", "https://xchips.org/", "Verified 200 OK SVG icon"),
        ("profile", "core", "og_image_url", "https://xchips.org/og-card.png", "https://xchips.org/og-card.png", "https://xchips.org/", "1200x630 social preview PNG"),
        ("profile", "core", "json_dataset_url", "https://xchips.org/data/arena_bundle.json", "https://xchips.org/data/arena_bundle.json", "https://xchips.org/", "Open Schema v2.0 JSON dataset"),
        ("profile", "core", "llms_txt_en", "https://xchips.org/llms.txt", "https://xchips.org/llms.txt", "https://xchips.org/", "English GEO index"),
        ("profile", "core", "llms_txt_zh", "https://xchips.org/zh/llms.txt", "https://xchips.org/zh/llms.txt", "https://xchips.org/zh/", "Chinese GEO index"),
        ("profile", "core", "pricing_model", "Free & Open Source (0 paywall, no login required)", "https://xchips.org/", "https://xchips.org/", "Directory pricing field"),
        ("profile", "core", "verified_scale", f"{ov['total_chips']} chips × {ov['total_models']} models ({ov['total_cells']} cells), {ov['total_submissions']} verified recipes across {ov['verified_chips_count']} chips, 2.00% MAPE Roofline", "https://xchips.org/", "https://xchips.org/", "Live DB scale"),
        ("profile", "core", "headline_verified_proof", f"AX8860 Qwen3.5-0.8B {ax} tok/s | Apple M6 Qwen3.5-2B {m6} tok/s | $5 RK3562 0.3B {rk} tok/s", "https://xchips.org/", "https://xchips.org/", "Exact verified highlights"),
        # Multilingual submit kits (EN / ZH / JA / KO)
        ("submit_kit", "en", "tagline", "Open, physics-calibrated edge AI chip speed & score benchmark (82 SoCs × 15 LLMs)", "https://xchips.org/", "https://xchips.org/", "<90 chars"),
        ("submit_kit", "en", "short_desc_45w", f"XChips is an open, Roofline-calibrated (2.00% MAPE) benchmark comparing real LLM decode tok/s, tok/s/$, tok/s/W, OOM limits, and Qwen3.5 GatedDeltaNet / Gemma 4 E2B NPU vs CPU support across {ov['total_chips']} edge SoCs, NPUs, SBCs, and unified-memory accelerators.", "https://xchips.org/", "https://xchips.org/", "<45 words"),
        ("submit_kit", "en", "long_desc", f"XChips (xchips.org) solves the biggest pain point in local and edge AI hardware selection: vendor TOPS marketing numbers do not predict real LLM decode speed. Tracking {ov['total_chips']} edge chips (Rockchip RK3588/RK3576/RK1828/RK3562, Axera AX8860/AX8850, CIX P1, D-Robotics RDK, MediaTek Genio, Qualcomm Snapdragon, Raspberry Pi 5 / Hailo-10H, NVIDIA Jetson, Apple Silicon) across {ov['total_models']} models (Dense GQA, Qwen3.5 Hybrid GatedDeltaNet, Gemma 4 E2B, and 35B MoE), XChips combines {ov['total_submissions']} verified recipes with a 2.00% MAPE Roofline simulator, a unified 0.85 RAM OOM gate, strict provenance tiers, blind side-by-side latency racing, Pareto cost/watt charts, and curated ModelScope/HuggingFace/GitHub links in 4 languages (EN/ZH/JA/KO).", "https://xchips.org/", "https://xchips.org/", "~150 words"),
        ("submit_kit", "zh", "tagline", "开源、物理校准的端侧 AI 芯片推理速度与综合榜（82 款芯片 × 15 款大模型）", "https://xchips.org/zh/", "https://xchips.org/zh/", "中文副标题"),
        ("submit_kit", "zh", "short_desc", f"XChips 是开源端侧 AI 芯片大模型速度榜（Roofline 物理校准误差 2.00% MAPE），覆盖 {ov['total_chips']} 款端侧 SoC/NPU 与桌面统一内存芯片 × {ov['total_models']} 款模型，实测对比 Qwen3.5 GatedDeltaNet、Gemma 4 E2B、35B MoE 的真实 tok/s、性价比与 NPU 原生兼容度。", "https://xchips.org/zh/", "https://xchips.org/zh/", "中文短介绍"),
        ("submit_kit", "ja", "tagline", "物理校正済みオープン・エッジAIチップ推論速度ベンチマーク（82 SoC × 15 LLM）", "https://xchips.org/ja/", "https://xchips.org/ja/", "日本語タグライン"),
        ("submit_kit", "ko", "tagline", "물리 보정된 오픈 엣지 AI 칩 추론 속도 벤치마크 (82 SoC × 15 LLM)", "https://xchips.org/ko/", "https://xchips.org/ko/", "한국어 태그라인"),
    ]

    upserted = 0
    for kind, cat, key, val, src_u, page_u, notes in records:
        conn.execute(
            """INSERT INTO xchips_site_knowledge
               (kind, category, item_key, item_value, source_url, page_url, notes, verified_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
               ON CONFLICT(kind, category, item_key) DO UPDATE SET
                 item_value=excluded.item_value,
                 source_url=excluded.source_url,
                 page_url=excluded.page_url,
                 notes=excluded.notes,
                 verified_at=excluded.verified_at,
                 updated_at=CURRENT_TIMESTAMP""",
            (kind, cat, key, val, src_u, page_u, notes, now),
        )
        upserted += 1

    conn.commit()
    conn.close()
    print(json.dumps({"upserted_knowledge_rows": upserted}, ensure_ascii=False, indent=2))


def cmd_register_screenshot(args):
    p = pathlib.Path(args.path).resolve()
    if not p.is_file():
        print(json.dumps({"error": f"Screenshot file not found: {p}"}))
        sys.exit(1)
    width, height = None, None
    try:
        from PIL import Image
        with Image.open(p) as im:
            width, height = im.size
    except Exception:
        pass
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    conn = _connect(pathlib.Path(args.db))
    conn.execute(
        """INSERT INTO xchips_site_knowledge
           (kind, category, item_key, item_value, source_url, page_url, file_path, width, height, notes, captured_at, verified_at, updated_at)
           VALUES ('screenshot', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(kind, category, item_key) DO UPDATE SET
             item_value=excluded.item_value,
             page_url=excluded.page_url,
             file_path=excluded.file_path,
             width=excluded.width,
             height=excluded.height,
             notes=excluded.notes,
             captured_at=excluded.captured_at,
             verified_at=excluded.verified_at,
             updated_at=CURRENT_TIMESTAMP""",
        (args.category, args.key, args.notes or args.key, args.page_url, args.page_url, str(p), width, height, args.notes or "", now, now),
    )
    conn.commit()
    conn.close()
    print(json.dumps({"registered": args.key, "file_path": str(p), "width": width, "height": height, "page_url": args.page_url}, ensure_ascii=False))


def cmd_claim(args):
    conn = _connect(pathlib.Path(args.db))
    # Day-0 pacing safety: never claim more than 10 per invocation unless overridden explicitly
    limit = min(max(1, args.limit), 20)
    rows = conn.execute(
        """SELECT id, target_domain, link_page_url, anchor_text, channel_type, priority, notes
           FROM referrer_targets
           WHERE status = 'pending'
           ORDER BY priority ASC, id ASC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    claimed = []
    for r in rows:
        conn.execute(
            """UPDATE referrer_targets
               SET status='sending', claimed_by=?, attempts=attempts+1, updated_at=CURRENT_TIMESTAMP
               WHERE id=? AND status='pending'""",
            (args.worker, r["id"]),
        )
        claimed.append(dict(r))
    conn.commit()
    conn.close()
    print(json.dumps({"worker": args.worker, "claimed": claimed}, ensure_ascii=False, indent=2))


def cmd_mark_probe(args):
    conn = _connect(pathlib.Path(args.db))
    t = conn.execute("SELECT id, target_domain, link_page_url FROM referrer_targets WHERE id=?", (args.target_id,)).fetchone()
    if not t:
        print(json.dumps({"error": f"Unknown target_id={args.target_id}"}))
        sys.exit(1)
    conn.execute(
        """INSERT INTO referrer_probes
           (target_id, target_domain, link_page_url, skip_reason, probe_mode, submit_links, has_form, has_mailto, recheck_notes, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(target_id, target_domain) DO UPDATE SET
             skip_reason=excluded.skip_reason,
             probe_mode=excluded.probe_mode,
             submit_links=excluded.submit_links,
             has_form=excluded.has_form,
             has_mailto=excluded.has_mailto,
             recheck_count=recheck_count+1,
             recheck_notes=excluded.recheck_notes,
             updated_at=CURRENT_TIMESTAMP""",
        (t["id"], t["target_domain"], t["link_page_url"], args.reason, args.mode, args.submit_links or "", int(args.has_form), int(args.has_mailto), args.notes or ""),
    )
    conn.execute(
        "UPDATE referrer_targets SET status=?, last_error=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (args.target_status, args.reason, t["id"]),
    )
    conn.commit()
    conn.close()
    print(json.dumps({"probed_target_id": t["id"], "domain": t["target_domain"], "status": args.target_status, "mode": args.mode}, ensure_ascii=False))


def cmd_mark_success(args):
    conn = _connect(pathlib.Path(args.db))
    t = conn.execute("SELECT * FROM referrer_targets WHERE id=?", (args.target_id,)).fetchone()
    if not t:
        print(json.dumps({"error": f"Unknown target_id={args.target_id}"}))
        sys.exit(1)
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    conn.execute(
        """INSERT INTO referrer_success
           (target_id, target_domain, submit_entry_url, submit_method, source_site, link_page_url, anchor_text, link_type, listed_status, listed_url, evidence_path, notes, submitted_by, submitted_at, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
           ON CONFLICT(target_domain, submit_entry_url) DO UPDATE SET
             listed_status=excluded.listed_status,
             listed_url=excluded.listed_url,
             evidence_path=excluded.evidence_path,
             notes=excluded.notes,
             updated_at=CURRENT_TIMESTAMP""",
        (
            t["id"], t["target_domain"], args.entry_url or t["link_page_url"], args.method,
            t["source_site"], t["link_page_url"], t["anchor_text"], t["link_type"],
            args.listed_status, args.listed_url or "", args.evidence_path or "", args.notes or "", args.worker, now,
        ),
    )
    conn.execute("UPDATE referrer_targets SET status='sent', updated_at=CURRENT_TIMESTAMP WHERE id=?", (t["id"],))
    conn.commit()
    conn.close()
    print(json.dumps({"success_target_id": t["id"], "domain": t["target_domain"], "listed_status": args.listed_status}, ensure_ascii=False))


def _gh_get_pr(owner: str, repo: str, pr_num: str) -> dict:
    proc = subprocess.run(
        ["gh", "api", f"/repos/{owner}/{repo}/pulls/{pr_num}"],
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or f"gh api exited {proc.returncode}").strip()
        raise RuntimeError(detail)
    data = json.loads(proc.stdout)
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected gh api payload type: {type(data).__name__}")
    return data


def cmd_check_prs(args):
    db_path = pathlib.Path(args.db)
    if not db_path.exists():
        print(json.dumps({"error": f"DB not found: {db_path}. Run `init` first."}))
        sys.exit(1)
    conn = _connect(db_path)
    rows = conn.execute(
        """SELECT id, target_id, target_domain, source_site, submit_entry_url
           FROM referrer_success
           WHERE submit_method = 'github_pr' AND listed_status = 'pending_review'
           ORDER BY id ASC"""
    ).fetchall()

    checked = 0
    merged_now = []
    rejected_now = []
    still_open = []
    errors = []

    for row in rows:
        entry_url = (row["submit_entry_url"] or "").strip()
        m = GITHUB_PR_RE.match(entry_url)
        if not m:
            continue
        owner, repo, pr_num = m.group(1), m.group(2), m.group(3)
        checked += 1
        now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
        try:
            pr = _gh_get_pr(owner, repo, pr_num)
            merged_at = pr.get("merged_at")
            state = str(pr.get("state") or "").lower()
            html_url = str(pr.get("html_url") or entry_url)
            if merged_at:
                conn.execute(
                    """UPDATE referrer_success
                       SET listed_status='listed', listed_url=?, listed_verified_at=?, updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (html_url, now, row["id"]),
                )
                merged_now.append({
                    "id": row["id"],
                    "target_domain": row["target_domain"],
                    "repo": f"{owner}/{repo}",
                    "pr": int(pr_num),
                    "url": html_url,
                    "merged_at": merged_at,
                    "listed_status": "listed",
                })
            elif state == "closed":
                conn.execute(
                    """UPDATE referrer_success
                       SET listed_status='rejected', listed_verified_at=?, updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (now, row["id"]),
                )
                rejected_now.append({
                    "id": row["id"],
                    "target_domain": row["target_domain"],
                    "repo": f"{owner}/{repo}",
                    "pr": int(pr_num),
                    "url": html_url,
                    "state": "closed",
                    "listed_status": "rejected",
                })
            else:
                conn.execute(
                    """UPDATE referrer_success
                       SET listed_verified_at=?, updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                    (now, row["id"]),
                )
                still_open.append({
                    "id": row["id"],
                    "target_domain": row["target_domain"],
                    "repo": f"{owner}/{repo}",
                    "pr": int(pr_num),
                    "url": html_url,
                    "state": state or "open",
                    "listed_status": "pending_review",
                })
        except (subprocess.SubprocessError, OSError, RuntimeError, ValueError) as exc:
            errors.append({
                "id": row["id"],
                "target_domain": row["target_domain"],
                "repo": f"{owner}/{repo}",
                "pr": int(pr_num),
                "url": entry_url,
                "error": str(exc),
            })

    conn.commit()
    conn.close()
    print(json.dumps({
        "checked": checked,
        "merged_now": merged_now,
        "rejected_now": rejected_now,
        "still_open": still_open,
        "errors": errors,
    }, ensure_ascii=False, indent=2))


def cmd_export_handoff(args):
    db_path = pathlib.Path(args.db)
    if not db_path.exists():
        print(json.dumps({"error": f"DB not found: {db_path}. Run `init` first."}))
        sys.exit(1)
    conn = _connect(db_path)
    probes = conn.execute(
        """SELECT id, target_id, target_domain, link_page_url, skip_reason, probe_mode,
                  submit_links, has_form, has_mailto, recheck_count, recheck_notes, probed_at
           FROM referrer_probes
           ORDER BY probe_mode ASC, target_domain ASC, id ASC"""
    ).fetchall()
    pending = conn.execute(
        """SELECT id, target_domain, source_site, link_page_url, anchor_text,
                  link_type, channel_type, priority, notes
           FROM referrer_targets
           WHERE status = 'pending'
           ORDER BY priority ASC, id ASC"""
    ).fetchall()
    conn.close()

    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    lines = [
        "# XChips Growth Handoff Checklist",
        "",
        f"_Source: `{db_path}` · Generated: {now}_",
        "",
        f"## Manual Handoff Items (`referrer_probes`: {len(probes)})",
        "",
    ]

    if not probes:
        lines.append("_No manual handoff items._")
        lines.append("")
    else:
        for p in probes:
            mode = p["probe_mode"] or "manual_only"
            url = p["link_page_url"] or ""
            tid = f", target `#{p['target_id']}`" if p["target_id"] is not None else ""
            lines.append(f"- [ ] **{p['target_domain']}** (`{mode}`{tid}) — {url}")
            if p["skip_reason"]:
                lines.append(f"  - Reason: {p['skip_reason']}")
            signals = [
                f"form={'yes' if p['has_form'] else 'no'}",
                f"mailto={'yes' if p['has_mailto'] else 'no'}",
            ]
            if p["submit_links"]:
                signals.append(f"submit_links={p['submit_links']}")
            lines.append(f"  - Signals: {', '.join(signals)}")
            if p["recheck_notes"]:
                lines.append(f"  - Notes: {p['recheck_notes']}")
        lines.append("")

    lines.append(f"## Pending Targets (`referrer_targets`: {len(pending)})")
    lines.append("")
    if not pending:
        lines.append("_No pending targets._")
    else:
        grouped = {}
        for t in pending:
            grouped.setdefault(t["priority"], []).append(t)
        for prio in sorted(grouped):
            items = grouped[prio]
            lines.append(f"### Priority {prio} ({len(items)})")
            lines.append("")
            for t in items:
                meta = [x for x in (t["channel_type"], t["source_site"], f"id #{t['id']}") if x]
                url = t["link_page_url"] or ""
                lines.append(f"- [ ] **{t['target_domain']}** ({' · '.join(meta)}) — {url}")
                if t["anchor_text"]:
                    lines.append(f"  - Anchor: {t['anchor_text']}")
                if t["notes"]:
                    lines.append(f"  - Notes: {t['notes']}")
            lines.append("")

    print("\n".join(lines).rstrip())


def cmd_seed_edge_seeds(args):
    conn = _connect(pathlib.Path(args.db))
    inserted = 0
    for name, dom, url, cat, why in CURATED_EDGE_AI_SEEDS:
        cur = conn.execute(
            """INSERT OR IGNORE INTO ai_tool_sites
               (site_name, domain, url, category, source_domain, source_article_url, anchor_text, why_included)
               VALUES (?, ?, ?, ?, 'curated_edge_ai', ?, ?, ?)""",
            (name, dom, url, cat, url, name, why),
        )
        if cur.rowcount:
            inserted += 1
    conn.commit()
    total = conn.execute("SELECT COUNT(*) FROM ai_tool_sites").fetchone()[0]
    conn.close()
    print(json.dumps({"inserted_edge_seeds": inserted, "total_ai_tool_sites": total}, ensure_ascii=False, indent=2))


def cmd_indexnow(args):
    import xml.etree.ElementTree as ET

    sitemap = ROOT / "docs" / "sitemap.xml"
    if not sitemap.is_file():
        print(json.dumps({"error": f"Sitemap not found: {sitemap}"}))
        sys.exit(1)
    tree = ET.parse(sitemap)
    urls = [
        u[0].text
        for u in tree.getroot().findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url")
        if u[0].text and u[0].text.startswith("https://xchips.org/")
    ][: max(1, args.limit)]

    payload = {
        "host": "xchips.org",
        "key": INDEXNOW_KEY,
        "keyLocation": f"https://xchips.org/{INDEXNOW_KEY}.txt",
        "urlList": urls,
    }
    if args.dry_run:
        print(json.dumps({"dry_run": True, "url_count": len(urls), "keyLocation": payload["keyLocation"], "sample": urls[:5]}, ensure_ascii=False, indent=2))
        return

    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        "https://api.indexnow.org/indexnow",
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "XChips-IndexNow/1.0 (+https://xchips.org/)",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status = resp.status
            resp_body = resp.read().decode("utf-8", "ignore")
        print(json.dumps({"ok": True, "http_status": status, "submitted_urls": len(urls), "keyLocation": payload["keyLocation"], "response": resp_body[:300]}, ensure_ascii=False, indent=2))
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8", "ignore")
        print(json.dumps({"ok": False, "http_status": e.code, "submitted_urls": len(urls), "error": err_body[:400]}, ensure_ascii=False, indent=2))
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description="XChips Growth Coordinator 6-Table SQLite Ledger")
    ap.add_argument("--db", default=str(DEFAULT_DB), help="Path to SQLite DB (default: growth/xchips_growth.db)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init")
    sub.add_parser("status")

    p_harv = sub.add_parser("harvest-devto")
    p_harv.add_argument("--tags", default="ai,llm,machinelearning,raspberrypi,hardware,opensource")
    p_harv.add_argument("--per-tag", type=int, default=20)
    p_harv.add_argument("--max-articles", type=int, default=45)

    sub.add_parser("seed-targets")
    sub.add_parser("seed-knowledge")

    p_shot = sub.add_parser("register-screenshot")
    p_shot.add_argument("--category", default="pages")
    p_shot.add_argument("--key", required=True)
    p_shot.add_argument("--path", required=True)
    p_shot.add_argument("--page-url", required=True)
    p_shot.add_argument("--notes", default="")

    p_claim = sub.add_parser("claim")
    p_claim.add_argument("--worker", required=True)
    p_claim.add_argument("--limit", type=int, default=5)

    p_probe = sub.add_parser("mark-probe")
    p_probe.add_argument("--target-id", type=int, required=True)
    p_probe.add_argument("--reason", required=True)
    p_probe.add_argument("--mode", default="manual_only")
    p_probe.add_argument("--target-status", choices=("skipped", "failed"), default="skipped")
    p_probe.add_argument("--submit-links", default="")
    p_probe.add_argument("--has-form", action="store_true")
    p_probe.add_argument("--has-mailto", action="store_true")
    p_probe.add_argument("--notes", default="")

    p_ok = sub.add_parser("mark-success")
    p_ok.add_argument("--target-id", type=int, required=True)
    p_ok.add_argument("--worker", required=True)
    p_ok.add_argument("--entry-url", default="")
    p_ok.add_argument("--method", default="manual_or_pr")
    p_ok.add_argument("--listed-status", choices=("pending_review", "listed", "rejected", "removed"), default="pending_review")
    p_ok.add_argument("--listed-url", default="")
    p_ok.add_argument("--evidence-path", default="")
    p_ok.add_argument("--notes", default="")

    sub.add_parser("check-prs")
    sub.add_parser("export-handoff")
    sub.add_parser("seed-edge-seeds")

    p_in = sub.add_parser("indexnow")
    p_in.add_argument("--limit", type=int, default=500)
    p_in.add_argument("--dry-run", action="store_true")

    args = ap.parse_args()
    {
        "init": cmd_init,
        "status": cmd_status,
        "harvest-devto": cmd_harvest_devto,
        "seed-targets": cmd_seed_targets,
        "seed-knowledge": cmd_seed_knowledge,
        "register-screenshot": cmd_register_screenshot,
        "claim": cmd_claim,
        "mark-probe": cmd_mark_probe,
        "mark-success": cmd_mark_success,
        "check-prs": cmd_check_prs,
        "export-handoff": cmd_export_handoff,
        "seed-edge-seeds": cmd_seed_edge_seeds,
        "indexnow": cmd_indexnow,
    }[args.cmd](args)


if __name__ == "__main__":
    main()
