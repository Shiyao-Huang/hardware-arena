#!/usr/bin/env python3
"""
Build static GitHub Pages site into docs/ (docs/index.html + docs/data/arena_bundle.json).
Reuses arena.py and sim.py directly so GitHub Pages has 100% physics & data parity with server.py.
"""

import json
import pathlib
import shutil

import arena

ROOT = pathlib.Path(__file__).resolve().parent
DOCS_DIR = ROOT / "docs"
DATA_DIR = DOCS_DIR / "data"


def build():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    chips, models, subs = arena.load_arena_db()

    sim_cells = {}
    for c in chips:
        for m in models:
            sim_cells[f"{c['id']}__{m['id']}"] = arena._sim_summary(c, m)

    bundle = {
        "schema_version": "1.0",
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
                    "usage": c.get("usage") or {},
                },
            }
            for c in chips
        ],
        "models": models,
        "vendors": sorted({c.get("vendor", "Unknown") for c in chips}),
        "prompts": arena.BATTLE_PROMPTS,
        "submissions": subs,
        "sim_cells": sim_cells,
    }

    bundle_path = DATA_DIR / "arena_bundle.json"
    bundle_path.write_text(json.dumps(bundle, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    shutil.copy2(ROOT / "web" / "arena.html", DOCS_DIR / "index.html")
    (DOCS_DIR / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Built docs/index.html + docs/data/arena_bundle.json ({bundle_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()
