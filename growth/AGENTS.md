# XChips (`xchips.org`) — 4-Agent SEO & Growth Architecture

Adapted from the proven multi-agent shared-SQLite growth pattern (separate task queue / verified results / probe pool / verified page assets) with **Day-0 domain pacing** and **strict ToS & zero-CAPTCHA-bypass compliance**.

## Agent Roster & Write Boundaries

| # | Agent Role | Scope & Ownership | Allowed Writes | Hard Boundaries |
|---|---|---|---|---|
| 1 | **`seo-builder`** | On-page / technical / multilingual SEO (`EN / 中文 / 日本語 / 한국어`), `build_pages.py`, `web/arena.html`, `hreflang`, `sitemap.xml` (`470` URLs), `llms.txt` + `zh/llms.txt`, `og-card.png` | `web/arena.html`, `build_pages.py`, `server.py`, `docs/`, `tests/test_arena.py` | Must preserve `diff -q web/arena.html docs/index.html`, `MAPE = 2.00%`, `DIFF_COUNT=0` static parity, and 100% `https://` URLs. |
| 2 | **`growth-coordinator`** | Sole schema owner & dispatcher; reconciles exact SQLite row counts, enforces Day-0 pacing quotas, and tracks 7-day `pending_review -> listed` verification | Owns `growth/schema.sql`, `growth/ledger.py`, `init`, `status`, schedule reconciliation | Never trusts prose self-reports — always verifies SQLite counts and screenshot evidence paths. |
| 3 | **`backlink-collector`** | Read-only public discovery: `dev.to` public API, GitHub `awesome-*` Edge AI / Local LLM repos, optional DataForSEO MCP (`referring_domains` / `domain_intersection`) | `devto_outbound_links`, `ai_tool_sites`, `referrer_targets` (`status='pending'`) | Always deduplicates against `referrer_success`; excludes social giants, spam blogs, and low-quality comment farms. |
| 4 | **`asset-and-outreach`** | Captures REAL desktop screenshots of `https://xchips.org/` pages (never sample charts!), maintains EN/ZH/JA/KO submit kits, executes compliant free submissions or prepares 1-click human handoffs | `xchips_site_knowledge`, `referrer_success`, `referrer_probes`, `referrer_targets` (`pending -> sending -> sent/skipped/failed`) | **Zero paid directory spend**; **NEVER bypass CAPTCHA/anti-bot/login gates** (route to `referrer_probes` `mode=captcha/manual_only`); **ZERO plaintext passwords** in SQLite/git/chat. |

## Day-0 Domain Pacing Guardrails (`xchips.org`, registered 2026-12-19)

> High-frequency automated directory blasting on a brand-new domain risks Google Link Spam de-indexing. Scale cadence strictly with domain age & Google Search Console (GSC) trust:

- **Month 1 (Day 0–30):** Focus on **Priority 1** organic authority — `Show HN`, `r/LocalLLaMA`, `V2EX`, `GeekNews`, `Zenn/Qiita`, `llms.txt` directories, GitHub `awesome-local-llm` / `awesome-edge-ai` PRs, and Shields.io README badges (`5–10` curated submissions/week).
- **Month 2–3 (Day 31–90):** Add **Priority 2** free open-source & developer tool directories (`10–20`/week) once GSC shows steady impressions across `en/zh/ja/ko` pages.
- **Month 4+ (Mature Domain):** Optionally enable DataForSEO MCP `domain_intersection` on `ai_tool_sites` seeds (≥3 shared referring domains) and paced batches (`≤30–40`/batch) with weekly `listed_status` re-verification.

## Shared 6-Table SQLite Flow (`growth/xchips_growth.db`)

```text
devto_outbound_links (dev.to raw outbound links)
        │  semantic filter (strip social/CDN/noise)
        ▼
ai_tool_sites (independent Edge AI / Dev / AI tool seed domains)
        │  curated high-DR list + optional DataForSEO intersection
        ▼
referrer_targets (task queue: pending -> sending -> sent / failed / skipped)
        │  asset-and-outreach claims with xchips_site_knowledge assets
   ┌────┴─────────────────────┐
   ▼                          ▼
referrer_success        referrer_probes
(listed_status audit)   (captcha / manual_only / paid_only / recheck pool)
```

## Executable SOP & Daily Operations

- **Full Battle-Tested Growth & Verification SOP:** See [GROWTH_SOP.md](GROWTH_SOP.md) (covers single-primary-account reputation policy vs. zero multi-account farming, GSC/Bing/IndexNow setup, GitHub PR compliance gates, high-DR community launch cadence, Star/age revisit triggers, and 4-column end-to-end verification).

## Quick Commands

```bash
python3 growth/ledger.py init
python3 growth/ledger.py seed-knowledge
python3 growth/ledger.py seed-targets
python3 growth/ledger.py harvest-devto --max-articles 45
python3 growth/ledger.py status
```
