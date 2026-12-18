-- XChips (https://xchips.org) — 6-Table Shared Growth & Backlink SQLite Schema
-- Owned exclusively by `growth-coordinator`. Workers read/write only via `growth/ledger.py`.
-- Architecture adapted from multi-agent SEO ledger separation:
--   devto_outbound_links -> ai_tool_sites -> referrer_targets (task queue)
--     -> referrer_success (long-term verified results)
--     -> referrer_probes  (skipped / manual-handoff / recheck pool)
--   xchips_site_knowledge (verified EN/ZH/JA/KO copy + real page screenshots)

PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

-- 1. Cleaned independent Edge AI / Local LLM / Dev Tool seed domains
CREATE TABLE IF NOT EXISTS ai_tool_sites (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  site_name TEXT,
  domain TEXT NOT NULL UNIQUE,
  url TEXT,
  category TEXT,
  source_domain TEXT,
  source_article_url TEXT,
  anchor_text TEXT,
  why_included TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_ai_tool_sites_category ON ai_tool_sites(category);

-- 2. Raw outbound link ledger harvested from dev.to public articles & open feeds
CREATE TABLE IF NOT EXISTS devto_outbound_links (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  article_id INTEGER,
  article_title TEXT,
  article_url TEXT,
  author TEXT,
  tags TEXT,
  outbound_url TEXT NOT NULL,
  domain TEXT,
  link_text TEXT,
  is_social INTEGER NOT NULL DEFAULT 0,
  is_directory INTEGER NOT NULL DEFAULT 0,
  is_candidate INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(article_id, outbound_url)
);
CREATE INDEX IF NOT EXISTS idx_devto_domain ON devto_outbound_links(domain);
CREATE INDEX IF NOT EXISTS idx_devto_candidate ON devto_outbound_links(is_candidate);

-- 3. Backlink opportunity task queue (NOT results ledger)
CREATE TABLE IF NOT EXISTS referrer_targets (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  target_domain TEXT NOT NULL,
  source_site TEXT,
  link_page_url TEXT,
  anchor_text TEXT,
  link_type TEXT,
  channel_type TEXT NOT NULL DEFAULT 'directory',
  priority INTEGER NOT NULL DEFAULT 2,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sending','sent','failed','skipped')),
  claimed_by TEXT,
  attempts INTEGER NOT NULL DEFAULT 0,
  last_error TEXT,
  notes TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(target_domain, link_page_url)
);
CREATE INDEX IF NOT EXISTS idx_referrer_targets_status ON referrer_targets(status);

-- 4. Long-term verified submission & listing results ledger
CREATE TABLE IF NOT EXISTS referrer_success (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  target_id INTEGER,
  target_domain TEXT NOT NULL,
  submit_entry_url TEXT,
  submit_method TEXT,
  source_site TEXT,
  link_page_url TEXT,
  anchor_text TEXT,
  link_type TEXT,
  listed_status TEXT NOT NULL DEFAULT 'pending_review' CHECK (listed_status IN ('pending_review','listed','rejected','removed')),
  listed_url TEXT,
  listed_verified_at TEXT,
  evidence_path TEXT,
  notes TEXT,
  submitted_by TEXT,
  submitted_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(target_domain, submit_entry_url)
);
CREATE INDEX IF NOT EXISTS idx_referrer_success_domain ON referrer_success(target_domain);
CREATE INDEX IF NOT EXISTS idx_referrer_success_listed ON referrer_success(listed_status);

-- 5. Skipped / CAPTCHA / manual-handoff / recheck probe pool
CREATE TABLE IF NOT EXISTS referrer_probes (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  target_id INTEGER,
  target_domain TEXT NOT NULL,
  link_page_url TEXT,
  skip_reason TEXT,
  probe_mode TEXT,
  page_bytes INTEGER,
  submit_links TEXT,
  has_mailto INTEGER,
  has_form INTEGER,
  recheck_count INTEGER NOT NULL DEFAULT 0,
  recheck_notes TEXT,
  probed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(target_id, target_domain)
);
CREATE INDEX IF NOT EXISTS idx_referrer_probes_domain ON referrer_probes(target_domain);
CREATE INDEX IF NOT EXISTS idx_referrer_probes_mode ON referrer_probes(probe_mode);

-- 6. Verified site knowledge base (EN/ZH/JA/KO copy, URLs, and real page screenshots)
CREATE TABLE IF NOT EXISTS xchips_site_knowledge (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  kind TEXT NOT NULL CHECK (kind IN ('profile','screenshot','submit_kit')),
  category TEXT NOT NULL DEFAULT '',
  item_key TEXT NOT NULL,
  item_value TEXT,
  source_url TEXT,
  page_url TEXT,
  file_path TEXT,
  width INTEGER,
  height INTEGER,
  notes TEXT,
  verified_at TEXT,
  captured_at TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(kind, category, item_key)
);
CREATE INDEX IF NOT EXISTS idx_xchips_kind_category ON xchips_site_knowledge(kind, category);
