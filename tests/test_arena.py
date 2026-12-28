import json
import pathlib
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import arena
import server
import sim


class TestHardwareArena(unittest.TestCase):
    def test_overview_and_counts(self):
        ov = arena.get_overview()
        st = ov["stats"]
        self.assertEqual(st["total_chips"], 83)
        self.assertEqual(st["total_models"], 23)
        self.assertEqual(st["total_cells"], 83 * 23)
        self.assertGreaterEqual(st["total_submissions"], 150)
        self.assertIsNotNone(ov["top_submission"])
        tier_sum = (
            st["lab_verified_count"]
            + st["vendor_reported_count"]
            + st["vendor_repo_count"]
            + st["community_verified_count"]
            + st["community_pr_count"]
            + st["community_repo_count"]
        )
        self.assertEqual(tier_sum, st["total_submissions"], "6 tier counts must sum exactly to total_submissions")
        self.assertEqual(st["vendor_total_count"], st["vendor_reported_count"] + st["vendor_repo_count"])
        self.assertEqual(
            st["community_total_count"],
            st["community_verified_count"] + st["community_pr_count"] + st["community_repo_count"],
        )
        _, _, subs = arena.load_arena_db()
        for s in subs:
            self.assertIn(s.get("verification_tier"), arena.TIER_PRIORITY, f"Unknown verification_tier in {s['id']}")

    def test_leaderboard_and_categories(self):
        lb = arena.get_leaderboard(model_id="qwen25_15b", sort_by="arena_elo")
        self.assertEqual(lb["count"], 83)
        self.assertGreaterEqual(len(lb["pareto_chip_ids"]), 3)
        self.assertGreater(lb["entries"][0]["arena_elo"], lb["entries"][-1]["arena_elo"])

        budget = arena.get_leaderboard(model_id="qwen25_15b", category="ultra_budget")
        self.assertGreater(budget["count"], 0)
        for e in budget["entries"]:
            self.assertGreater(e["chip"]["price_usd"], 0)
            self.assertLessEqual(e["chip"]["price_usd"], 10.0)
            self.assertIn("open_driver_score", e)
            self.assertIn("dram_bw_util_pct", e)
            self.assertIn("cpu_fallback", e)

        # Verify CPU fallback detection on RDK X5 (vision BPU cannot run LLM)
        rdk_x5 = next(e for e in lb["entries"] if e["chip_id"] == "rdk_x5")
        self.assertTrue(rdk_x5["cpu_fallback"])
        self.assertLess(rdk_x5["open_driver_score"], 70)

        # Verify Open-Driver sorting works
        open_lb = arena.get_leaderboard(model_id="qwen25_15b", sort_by="open_driver_score")
        self.assertGreaterEqual(open_lb["entries"][0]["open_driver_score"], open_lb["entries"][-1]["open_driver_score"])

    def test_cell_ladder(self):
        cell = arena.get_cell_detail("rk3562", "edge_v23_03b_dualffn")
        self.assertEqual(len(cell["ladder"]), 4)
        self.assertAlmostEqual(cell["ladder"][-1]["decode_tps"], 43.4, places=1)
        self.assertGreater(cell["ladder"][-1]["speedup_vs_base"], 7.0)

    def test_matrix_and_winrate(self):
        mat = arena.get_matrix()
        self.assertEqual(len(mat["rows"]), 83)
        self.assertEqual(len(mat["models"]), 23)

        wr = arena.get_winrate_matrix("qwen25_15b", limit=8)
        self.assertEqual(len(wr["chips"]), 8)
        self.assertEqual(len(wr["matrix"]), 8)
        self.assertGreater(wr["matrix"][0][-1], 80.0)

    def test_blind_battle_match_hides_identity(self):
        m = arena.create_battle_match(model_id="qwen25_15b")
        self.assertIn("match_id", m)
        self.assertNotIn("chip", m["blind_a"])
        self.assertNotIn("chip", m["blind_b"])
        self.assertGreater(m["blind_a"]["decode_tps"], 0)
        self.assertGreater(m["blind_b"]["decode_tps"], 0)

    def test_calibration_mape(self):
        chips = {c["id"]: c for c in sim.load_json(sim.DB_DIR / "chips.json")["chips"]}
        models = {m["id"]: m for m in sim.load_json(sim.DB_DIR / "models.json")["models"]}
        anchors = sim.load_json(sim.DB_DIR / "calibration.json")["anchors"]
        errs = []
        for a in anchors:
            res = sim.simulate_strategies(chips[a["chip_id"]], models[a["model_id"]])
            st = {s["key"]: s for s in res["strategies"]}[a["strategy"]]
            errs.append(abs((st["tps_expected"] - a["measured_tps"]) / a["measured_tps"] * 100.0))
        mape = sum(errs) / len(errs)
        self.assertLessEqual(mape, 3.0)

    def test_chip_usage_and_submission_integrity(self):
        chips, models, subs = arena.load_arena_db()
        chip_ids = [c["id"] for c in chips]
        model_ids = [m["id"] for m in models]
        sub_ids = [s["id"] for s in subs]
        self.assertEqual(len(chip_ids), len(set(chip_ids)), "Duplicate chip IDs found")
        self.assertEqual(len(model_ids), len(set(model_ids)), "Duplicate model IDs found")
        self.assertEqual(len(sub_ids), len(set(sub_ids)), "Duplicate submission IDs found")

        chip_id_set = set(chip_ids)
        model_id_set = set(model_ids)
        self.assertGreaterEqual(len(subs), 100)
        for s in subs:
            self.assertIn(s["chip_id"], chip_id_set)
            self.assertIn(s["model_id"], model_id_set)
            self.assertGreater(float(s["decode_tps"]), 0.0)

        with_usage = [c for c in chips if c.get("usage")]
        self.assertEqual(len(with_usage), 83, "All 83 chips must carry a usage guide")
        for c in with_usage:
            u = c["usage"]
            self.assertTrue(u.get("sdk_name"))
            self.assertIsInstance(u.get("supported_runtimes"), list)
            self.assertIsInstance(u.get("os_support"), list)
            self.assertIsInstance(u.get("quant_formats"), list)
            self.assertIsInstance(u.get("gotchas"), list)

        cell = arena.get_cell_detail("rk3588", "qwen25_15b")
        self.assertIn("usage", cell)
        self.assertIn("usage", cell["chip"])
        self.assertEqual(cell["usage"]["sdk_name"], cell["chip"]["usage"]["sdk_name"])
        self.assertTrue(cell["usage"]["sdk_repo"].startswith("https://"))

    def test_qwen35_hybrid_gated_deltanet_models(self):
        chips = {c["id"]: c for c in sim.load_json(sim.DB_DIR / "chips.json")["chips"]}
        models = {m["id"]: m for m in sim.load_json(sim.DB_DIR / "models.json")["models"]}
        for mid in ("qwen35_08b", "qwen35_2b", "qwen35_4b"):
            self.assertIn(mid, models)
            m = models[mid]
            self.assertEqual(m.get("vocab_size"), 248320)
            self.assertEqual(m.get("architecture"), "hybrid_gated_deltanet")
            self.assertEqual(m.get("full_attention_interval"), 4)
            for cid in ("rk3588", "apple_m6", "ax8860"):
                self.assertIn(cid, chips)
                res = sim.simulate_strategies(chips[cid], m)
                self.assertGreater(res["rss_mb"], 0.0)
                self.assertGreater(len(res["strategies"]), 0)
                self.assertGreater(res["strategies"][0]["tps_expected"], 0.0)

    def test_apple_m6_qwen35_2b_ladder(self):
        cell = arena.get_cell_detail("apple_m6", "qwen35_2b")
        self.assertNotIn("error", cell)
        self.assertEqual(len(cell["ladder"]), 4)
        self.assertAlmostEqual(cell["ladder"][-1]["decode_tps"], 85.59, places=1)
        for rung in cell["ladder"]:
            self.assertEqual(rung["verification_tier"], "lab_verified")
        by_id = {r["id"]: r for r in cell["recipes"]}
        mtp4 = by_id["sub_apple_m6_qwen35_2b_mtp4_zeroreplay"]
        self.assertAlmostEqual(mtp4["decode_tps"], 84.55, places=2)
        self.assertIsNone(mtp4.get("decode_tps_range"), "mtp4_v2 must not carry cross-version mtp4_v1 decode_tps_range")
        self.assertIn("100.55", mtp4.get("notes", ""))
        mtp3 = by_id["sub_apple_m6_qwen35_2b_mtp3_zeroreplay"]
        self.assertEqual(mtp3.get("decode_tps_range"), [80.95, 98.68])

    def test_ax8860_qwen35_08b_benchmark(self):
        cell = arena.get_cell_detail("ax8860", "qwen35_08b")
        self.assertNotIn("error", cell)
        self.assertGreaterEqual(len(cell["ladder"]), 1)
        self.assertAlmostEqual(cell["ladder"][-1]["decode_tps"], 144.6, places=1)

    def test_mtk_genio_5100_prefill_regression_guard(self):
        _, _, subs = arena.load_arena_db()
        genio5100_subs = [s for s in subs if s["chip_id"] == "mtk_genio_5100"]
        self.assertGreaterEqual(len(genio5100_subs), 2)
        for s in genio5100_subs:
            if s["model_id"] in {"qwen25_3b", "qwen35_4b", "qwen25_7b"}:
                self.assertLess(
                    float(s["decode_tps"]),
                    50.0,
                    f"Regression: mtk_genio_5100 {s['model_id']} claims {s['decode_tps']} tok/s (73.21 prefill misread)",
                )

    def test_no_dead_or_wrong_vendor_urls_in_chips(self):
        chips = sim.load_json(sim.DB_DIR / "chips.json")["chips"]
        for c in chips:
            official = str(c.get("official_url") or "")
            sdk_repo = str((c.get("usage") or {}).get("sdk_repo") or "")
            self.assertNotIn("petayyyy", official, f"Dead petayyyy URL in {c['id']}.official_url")
            self.assertNotIn("petayyyy", sdk_repo, f"Dead petayyyy URL in {c['id']}.usage.sdk_repo")
            if c["id"] == "guangyu_wd1":
                self.assertNotIn("unisoc.com", official, "Wrong-vendor unisoc.com URL in guangyu_wd1.official_url")
                self.assertNotIn("unisoc.com", sdk_repo, "Wrong-vendor unisoc.com URL in guangyu_wd1.usage.sdk_repo")
                self.assertNotIn("aiqicha.baidu.com", official, "Placeholder Aiqicha URL in guangyu_wd1.official_url")

    def test_schema_v2_links_and_provenance(self):
        chips, models, subs = arena.load_arena_db()
        valid_kinds = set(arena.VALID_LINK_KINDS)
        valid_paradigms = set(arena.VALID_MODEL_PARADIGMS)
        valid_q35 = set(arena.VALID_QWEN35_NPU_STATUSES)

        # 100% of submissions have non-empty https:// code_url, valid non-empty links[], parity, repro_cmd, and canonical modelscope URLs
        for s in subs:
            code_url = str(s.get("code_url") or "")
            self.assertTrue(code_url.startswith("https://"), f"Submission {s['id']} missing https:// code_url: {code_url!r}")
            self.assertNotIn("://modelscope.cn/", code_url, f"Bare modelscope.cn URL in {s['id']}.code_url")
            self.assertTrue(str(s.get("parity") or "").strip(), f"Submission {s['id']} missing parity")
            self.assertTrue(str(s.get("repro_cmd") or "").strip(), f"Submission {s['id']} missing repro_cmd")
            links = s.get("links")
            self.assertIsInstance(links, list, f"Submission {s['id']} missing links[]")
            self.assertGreaterEqual(len(links), 1, f"Submission {s['id']} has empty links[]")
            for lk in links:
                self.assertIn(lk.get("kind"), valid_kinds, f"Invalid kind in submission {s['id']}: {lk}")
                self.assertTrue(str(lk.get("label") or "").strip(), f"Empty label in submission {s['id']}: {lk}")
                u_str = str(lk.get("url") or "")
                self.assertTrue(u_str.startswith("https://"), f"Non-https URL in submission {s['id']}: {lk}")
                self.assertNotIn("://modelscope.cn/", u_str, f"Bare modelscope.cn URL in {s['id']}.links: {lk}")

        # 100% of models (18) carry Schema v2.0 metadata and valid links[]
        self.assertEqual(len(models), 23)
        for m in models:
            self.assertIn(m.get("paradigm"), valid_paradigms, f"Model {m['id']} invalid paradigm: {m.get('paradigm')}")
            self.assertIsInstance(m.get("modalities"), list)
            self.assertGreaterEqual(len(m.get("modalities")), 1)
            self.assertGreater(float(m.get("total_params_b") or 0), 0.0)
            self.assertGreater(float(m.get("active_params_b") or 0), 0.0)
            mlinks = m.get("links")
            self.assertIsInstance(mlinks, list, f"Model {m['id']} missing links[]")
            self.assertGreaterEqual(len(mlinks), 1, f"Model {m['id']} has empty links[]")
            for lk in mlinks:
                self.assertIn(lk.get("kind"), valid_kinds, f"Invalid kind in model {m['id']}: {lk}")
                self.assertTrue(str(lk.get("label") or "").strip())
                u_str = str(lk.get("url") or "")
                self.assertTrue(u_str.startswith("https://"))
                self.assertNotIn("://modelscope.cn/", u_str, f"Bare modelscope.cn URL in model {m['id']}: {lk}")

        # 83/83 (100%) chips have valid usage.links[] and usage.qwen35_npu_status, and 0 provenance contradictions
        v2_usage_chips = 0
        for c in chips:
            u = c.get("usage") or {}
            self.assertTrue(u, f"Chip {c['id']} missing usage block")
            ulinks = u.get("links")
            q35 = u.get("qwen35_npu_status")
            self.assertFalse(
                c.get("source") == "public_vendor_spec" and q35 == "nda_unverified",
                f"Provenance contradiction on {c['id']}: public_vendor_spec with nda_unverified",
            )
            self.assertIn(q35, valid_q35, f"Chip {c['id']} invalid qwen35_npu_status: {q35!r}")
            self.assertIsInstance(ulinks, list, f"Chip {c['id']} missing usage.links[]")
            self.assertGreaterEqual(len(ulinks), 1, f"Chip {c['id']} has empty usage.links[]")
            for lk in ulinks:
                self.assertIn(lk.get("kind"), valid_kinds, f"Invalid kind in chip {c['id']}: {lk}")
                self.assertTrue(str(lk.get("label") or "").strip())
                u_str = str(lk.get("url") or "")
                self.assertTrue(u_str.startswith("https://"), f"Non-https URL in chip {c['id']}: {lk}")
                self.assertNotIn("://modelscope.cn/", u_str, f"Bare modelscope.cn URL in chip {c['id']}: {lk}")
            v2_usage_chips += 1
        self.assertEqual(v2_usage_chips, 83, f"Expected 83/83 chips with Schema v2.0 usage.links & qwen35_npu_status, got {v2_usage_chips}")

    def test_submit_benchmark_normalizes_multi_links(self):
        raw = [
            {"url": "https://modelscope.cn/models/Qwen/Qwen3-4B"},
            {"url": "https://www.modelscope.cn/models/Qwen/Qwen3-4B", "label": "Dup After Canon"},
            {"url": "https://huggingface.co/Qwen/Qwen3-4B", "label": "HF Weights"},
            {"url": "https://github.com/airockchip/rknn-llm"},
            {"url": "https://github.com/airockchip/rknn-llm", "label": "Duplicate"},
            {"url": "https://modelers.cn/models/Ascend/foo"},
            {"url": "https://gitee.com/openharmony-sig/device_soc_spreadtrum"},
            {"url": "http://insecure.example.com/model", "label": "Insecure HTTP"},
            {"url": "javascript:alert(1)", "label": "Bad JS"},
            {"url": "data:text/html,<script>alert(1)</script>", "label": "Bad Data"},
            {"url": "ftp://example.com/file"},
            {"url": ""},
        ]
        norm = arena.normalize_links(raw, fallback_url="https://developer.d-robotics.cc/oe_llm_doc/guide/benchmark/s600/llm_benchmark", default_label="S600 Benchmark")
        urls = [x["url"] for x in norm]
        kinds = {x["url"]: x["kind"] for x in norm}
        self.assertEqual(len(urls), len(set(urls)), "Links must be deduplicated after canonicalization")
        self.assertEqual(len(norm), 6)
        self.assertIn("https://www.modelscope.cn/models/Qwen/Qwen3-4B", kinds)
        self.assertNotIn("https://modelscope.cn/models/Qwen/Qwen3-4B", kinds)
        self.assertEqual(kinds["https://www.modelscope.cn/models/Qwen/Qwen3-4B"], "modelscope")
        self.assertEqual(kinds["https://huggingface.co/Qwen/Qwen3-4B"], "huggingface")
        self.assertEqual(kinds["https://github.com/airockchip/rknn-llm"], "github")
        self.assertEqual(kinds["https://modelers.cn/models/Ascend/foo"], "modelers")
        self.assertEqual(kinds["https://gitee.com/openharmony-sig/device_soc_spreadtrum"], "gitee")
        self.assertEqual(kinds["https://developer.d-robotics.cc/oe_llm_doc/guide/benchmark/s600/llm_benchmark"], "benchmark")
        self.assertTrue(hasattr(arena, "submit_benchmark"))

        # Strict https:// netloc validation & :443 canonicalization
        for bad_url in ("https://", "https:///etc/passwd", "https://no-dot-host", "http://example.com", "javascript:alert(1)", "https://user:pass@github.com/a/b"):
            self.assertEqual(arena._canonicalize_https_url(bad_url), "", f"Should reject malformed/unsafe URL: {bad_url!r}")
        self.assertEqual(
            arena._canonicalize_https_url("HTTPS://ModelScope.CN/models/Qwen/Qwen3-4B"),
            "https://www.modelscope.cn/models/Qwen/Qwen3-4B",
        )
        self.assertEqual(
            arena._canonicalize_https_url("https://github.com:443/a/b"),
            "https://github.com/a/b",
        )

        # Test submit_recipe validation & persistence on an isolated temp copy (never mutate disk DB)
        with tempfile.TemporaryDirectory() as td:
            tmp_subs = pathlib.Path(td) / "arena_submissions.json"
            shutil.copy2(arena.SUBMISSIONS_PATH, tmp_subs)
            orig_path = arena.SUBMISSIONS_PATH
            arena.SUBMISSIONS_PATH = tmp_subs
            try:
                base_payload = {
                    "chip_id": "rk3588",
                    "model_id": "qwen3_4b",
                    "engine": "llama.cpp CPU test",
                    "quant": "Q4_K_M",
                    "decode_tps": 5.5,
                    "author": "@unit-test",
                }
                # 0 links / http:// / javascript: / malformed https:// -> 400
                for bad_extra in (
                    {},
                    {"code_url": "http://example.com/repo"},
                    {"code_url": "https://"},
                    {"code_url": "https:///etc/passwd"},
                    {"links": [{"url": "javascript:alert(1)"}]},
                ):
                    code, body = arena.submit_recipe({**base_payload, **bad_extra})
                    self.assertEqual(code, 400, f"Expected 400 for {bad_extra}, got {code}: {body}")

                # Invalid chip_count (0, -1, 1.5, bool) -> 400 (0 must NOT coerce to 1)
                valid_link = {"code_url": "https://github.com/airockchip/rknn-llm"}
                for bad_cc in (0, -1, 1.5, True, "abc"):
                    code, body = arena.submit_recipe({**base_payload, **valid_link, "chip_count": bad_cc})
                    self.assertEqual(code, 400, f"Expected 400 for chip_count={bad_cc!r}, got {code}: {body}")

                # M-R3-1: NaN/Infinity & negative/non-positive numeric floats -> 400
                for bad_num in (
                    {"decode_tps": "NaN"},
                    {"decode_tps": "Infinity"},
                    {"decode_tps": "-Infinity"},
                    {"ttft_ms": "Infinity"},
                    {"ttft_ms": -5},
                    {"rss_mb": "NaN"},
                    {"rss_mb": -1},
                    {"rss_mb": 0},
                    {"power_w": "Infinity"},
                    {"power_w": 0},
                    {"power_w": -2},
                ):
                    code, body = arena.submit_recipe({**base_payload, **valid_link, **bad_num})
                    self.assertEqual(code, 400, f"Expected 400 for {bad_num}, got {code}: {body}")

                # M-R3-3: Unified 0.85 OOM cap (4GB rk3572 x gemma4_e2b 3497.4 MB > 3481.6 MB -> 400; zero dead-zone)
                code, body = arena.submit_recipe({
                    **base_payload,
                    **valid_link,
                    "chip_id": "rk3572",
                    "model_id": "gemma4_e2b",
                    "decode_tps": 8.0,
                })
                self.assertEqual(code, 400, f"Expected 400 for 4GB rk3572 x gemma4_e2b (0.85 OOM cap), got {code}: {body}")

                # Impossible single-chip OOM (2GB rk3562 on 18.7GB 35B MoE) -> 400
                code, body = arena.submit_recipe({
                    **base_payload,
                    **valid_link,
                    "chip_id": "rk3562",
                    "model_id": "qwen35_35b_a3b",
                    "decode_tps": 10.0,
                })
                self.assertEqual(code, 400, f"Expected 400 for single-chip OOM, got {code}: {body}")

                # 5x rk1828 cascade (25 GB effective RAM) on 35B MoE -> 201
                code, body = arena.submit_recipe({
                    **base_payload,
                    **valid_link,
                    "chip_id": "rk1828",
                    "model_id": "qwen35_35b_a3b",
                    "chip_count": 5,
                    "decode_tps": 28.0,
                })
                self.assertEqual(code, 201, f"Expected 201 for 5x rk1828 cascade, got {code}: {body}")

                # Valid https:// modelscope URL -> 201 + canonicalized to www.modelscope.cn
                code, body = arena.submit_recipe({
                    **base_payload,
                    "code_url": "https://modelscope.cn/models/Qwen/Qwen3-4B",
                })
                self.assertEqual(code, 201, f"Expected 201 for valid https:// link, got {code}: {body}")
                self.assertEqual(body["submission"]["code_url"], "https://www.modelscope.cn/models/Qwen/Qwen3-4B")
                self.assertEqual(body["submission"]["links"][0]["url"], "https://www.modelscope.cn/models/Qwen/Qwen3-4B")
            finally:
                arena.SUBMISSIONS_PATH = orig_path

    def test_new_paradigms_physics_and_moe_oom(self):
        chips = {c["id"]: c for c in sim.load_json(sim.DB_DIR / "chips.json")["chips"]}
        models = {m["id"]: m for m in sim.load_json(sim.DB_DIR / "models.json")["models"]}
        for mid in ("qwen3_4b", "gemma4_e2b", "qwen35_35b_a3b"):
            self.assertIn(mid, models)
            res = sim.simulate_strategies(chips["nvidia_dgx_spark_gb10"], models[mid])
            self.assertFalse(res["oom"], f"{mid} should fit on 128GB DGX Spark GB10")
            self.assertGreater(res["strategies"][0]["tps_expected"], 0.0)

        moe = models["qwen35_35b_a3b"]
        fp = sim.model_footprint(moe, kv_len=moe.get("default_kv_len", 256))
        self.assertIn("total_weights_mb", fp)
        self.assertGreater(fp["total_weights_mb"], 10000.0)
        self.assertLess(fp["weights_mb"], fp["total_weights_mb"] * 0.25, "MoE 1-token active decode bytes must be <25% of total stored weights")

        # 8GB RK3576 MUST OOM on 35B MoE; 64-128GB Apple M5 Max / DGX Spark / AX8860 MUST fit
        res_8g = sim.simulate_strategies(chips["rk3576"], moe)
        self.assertTrue(res_8g["oom"], "qwen35_35b_a3b must OOM on 8GB rk3576")
        for cid in ("apple_m5_max", "nvidia_dgx_spark_gb10", "ax8860"):
            res_big = sim.simulate_strategies(chips[cid], moe)
            self.assertFalse(res_big["oom"], f"qwen35_35b_a3b should not OOM on {cid}")
            self.assertGreater(res_big["strategies"][0]["tps_expected"], 0.0)

    def test_qwen3_4b_gemma4_and_moe_submissions(self):
        _, _, subs = arena.load_arena_db()
        for mid in ("qwen3_4b", "gemma4_e2b", "qwen35_35b_a3b"):
            m_subs = [s for s in subs if s["model_id"] == mid]
            self.assertGreaterEqual(len(m_subs), 1, f"Expected verified submissions for {mid}")

        for cid, mid in (("cix_p1", "gemma4_e2b"), ("rk1828", "qwen3_4b"), ("rk1828", "qwen35_35b_a3b")):
            cell = arena.get_cell_detail(cid, mid)
            self.assertNotIn("error", cell)
            self.assertGreaterEqual(len(cell["ladder"]), 1, f"Expected verified ladder for {cid} x {mid}")
            self.assertGreaterEqual(len(cell["ladder"][0].get("links") or []), 1)

        cix_g4 = arena.get_cell_detail("cix_p1", "gemma4_e2b")
        self.assertAlmostEqual(cix_g4["ladder"][-1]["decode_tps"], 12.55, places=1)
        cix_g4_urls = {lk["url"] for r in cix_g4["recipes"] for lk in r.get("links", [])}
        self.assertIn("https://huggingface.co/google/gemma-4-E2B-it-qat-q4_0-gguf", cix_g4_urls)

        # 2.5GB RK1820 OOMs 3.5GB Gemma 4 E2B — must have 0 verified submissions
        rk1820_g4 = arena.get_cell_detail("rk1820", "gemma4_e2b")
        self.assertEqual(len(rk1820_g4["recipes"]), 0)

    def test_elo_monotonicity_and_no_false_spec_badges(self):
        # Faster disclosed apple_m5_max must outrank slower undisclosed ($0) apple_m4_max on qwen35_2b
        lb_q35 = arena.get_leaderboard(model_id="qwen35_2b", sort_by="arena_elo")
        by_id_q35 = {e["chip_id"]: e for e in lb_q35["entries"]}
        self.assertGreater(by_id_q35["apple_m5_max"]["arena_elo"], by_id_q35["apple_m4_max"]["arena_elo"])
        self.assertLess(by_id_q35["apple_m5_max"]["rank"], by_id_q35["apple_m4_max"]["rank"])

        # Pure-AR GPU runs must use accelerator ceiling (no false >105% Spec badges)
        lb_7b = arena.get_leaderboard(model_id="qwen25_7b", sort_by="arena_elo")
        by_id_7b = {e["chip_id"]: e for e in lb_7b["entries"]}
        self.assertLessEqual(by_id_7b["jetson_orin_nano_8g"]["dram_bw_util_pct"], 105.0)
        self.assertLessEqual(by_id_7b["apple_m4_max"]["dram_bw_util_pct"], 105.0)

        # sim_baseline repro_cmd must include `sim.py run` subcommand
        sim_entries = [e for e in lb_q35["entries"] if e["verification_tier"] == "sim_baseline"]
        self.assertGreater(len(sim_entries), 0)
        self.assertTrue(
            sim_entries[0]["best_recipe"]["repro_cmd"].startswith("python3 sim.py run "),
            f"Unexpected sim_baseline repro_cmd: {sim_entries[0]['best_recipe']['repro_cmd']!r}",
        )

        # RDK S100 supports Qwen2.5-1.5B natively on BPU (not CPU fallback)
        lb_15b = arena.get_leaderboard(model_id="qwen25_15b", sort_by="arena_elo")
        rdk_s100 = next(e for e in lb_15b["entries"] if e["chip_id"] == "rdk_s100")
        self.assertFalse(rdk_s100["cpu_fallback"], "rdk_s100 on qwen25_15b should not be marked cpu_fallback")

    def test_multichip_cascade_pareto_and_cost(self):
        lb = arena.get_leaderboard(model_id="qwen35_35b_a3b", sort_by="arena_elo")
        rk1828 = next(e for e in lb["entries"] if e["chip_id"] == "rk1828")
        self.assertEqual(rk1828["chip_count"], 5)
        self.assertAlmostEqual(rk1828["effective_price_usd"], 800.0, places=2)
        self.assertAlmostEqual(rk1828["effective_ram_gb"], 25.0, places=2)
        self.assertFalse(rk1828["oom"])
        self.assertNotEqual(rk1828["bottleneck"], "OOM")
        self.assertLess(abs(rk1828["tps_per_dollar"] - (28.86 / 800.0)), 0.005)
        self.assertNotIn("rk1828", lb["pareto_chip_ids"], "5x multi-chip cascade must be excluded from single-chip Pareto frontier")
        self.assertFalse(rk1828["is_pareto"])

    def test_phase5_m1_m2_m6_primary_source_hygiene(self):
        chips, _, subs = arena.load_arena_db()
        chip_map = {c["id"]: c for c in chips}
        sub_map = {s["id"]: s for s in subs}

        # M1: cix_p1 x qwen35_2b strict primary-source separation & no stale qwen3_17b slugs on qwen35_2b
        self.assertNotIn("sub_cix_p1_qwen3_17b", sub_map)
        self.assertIn("sub_cix_p1_qwen35_2b_official_cpu", sub_map)
        self.assertIn("sub_cix_p1_qwen35_2b_lab_vulkan", sub_map)
        self.assertAlmostEqual(sub_map["sub_cix_p1_qwen35_2b_official_cpu"]["decode_tps"], 21.78, places=2)
        self.assertEqual(sub_map["sub_cix_p1_qwen35_2b_official_cpu"]["verification_tier"], "vendor_repo")
        cix_off_bp = sub_map["sub_cix_p1_qwen35_2b_official_cpu"].get("bench_protocol") or {}
        self.assertIsNone(cix_off_bp.get("prompt_tokens"), "cix official table does not state prompt_tokens")
        self.assertIsNone(cix_off_bp.get("gen_tokens"), "cix official table does not state gen_tokens")
        self.assertAlmostEqual(sub_map["sub_cix_p1_qwen35_2b_lab_vulkan"]["decode_tps"], 22.52, places=2)
        self.assertEqual(sub_map["sub_cix_p1_qwen35_2b_lab_vulkan"]["verification_tier"], "lab_verified")
        self.assertNotIn("16-23 tok/s", chip_map["cix_p1"].get("notes", ""))
        self.assertIn("sub_am810x_qwen35_2b_nda", sub_map)
        self.assertEqual(sub_map["sub_am810x_qwen35_2b_nda"]["verification_tier"], "vendor_reported")
        self.assertIn("sub_genio720_qwen35_2b_neuropilot", sub_map)
        for s in subs:
            if s["model_id"] == "qwen35_2b":
                self.assertNotIn("qwen3_17b", s["id"], f"Stale qwen3_17b ID on qwen35_2b: {s['id']}")

        # M2: ax8860 35B MTP honest 4-category mean 86.53 + [77.9, 97.4]; no 4K AR prompt_tokens contamination
        ax35 = sub_map["sub_ax8860_qwen35_35b_a3b_llamacpp_mtp"]
        self.assertAlmostEqual(ax35["decode_tps"], 86.53, places=2)
        self.assertEqual(ax35.get("decode_tps_range"), [77.9, 97.4])
        self.assertIsNone((ax35.get("bench_protocol") or {}).get("prompt_tokens"))
        for sid in ("sub_ax8860_qwen35_2b_llamacpp_mtp", "sub_ax8860_qwen35_4b_llamacpp_mtp"):
            self.assertIsNone(sub_map[sid].get("decode_tps_range"), f"{sid} must not mix plain-AR into decode_tps_range")

        # M6: rk1820 (2.5GB) gotchas must not advertise OOM-invalid Gemma-4-E2B 75.12 tok/s
        rk1820_gotchas = " ".join((chip_map["rk1820"].get("usage") or {}).get("gotchas") or [])
        self.assertNotIn("Gemma-4-E2B 75.12", rk1820_gotchas)

    def test_phase5_m7_verified_all_pareto_and_tier_label_parity(self):
        # M7: verified_all Pareto must be per-(chip_id, model_id), NOT chip-wide across models
        lb_all = arena.get_leaderboard(model_id="verified_all", sort_by="arena_elo")
        rk3562_rows = {e["model_id"]: e for e in lb_all["entries"] if e["chip_id"] == "rk3562"}
        self.assertTrue(rk3562_rows["edge_v23_03b_dualffn"]["is_pareto"])
        for mid in ("qwen35_08b", "qwen3_06b", "qwen25_05b"):
            if mid in rk3562_rows:
                self.assertFalse(rk3562_rows[mid]["is_pareto"], f"rk3562 must NOT be Pareto on {mid} in verified_all")

        # Unknown sort_by falls back to arena_elo
        lb_unk = arena.get_leaderboard(model_id="qwen35_2b", sort_by="nonexistent_sort_key")
        lb_elo = arena.get_leaderboard(model_id="qwen35_2b", sort_by="arena_elo")
        self.assertEqual([e["chip_id"] for e in lb_unk["entries"]], [e["chip_id"] for e in lb_elo["entries"]])

        # M3/M8: TIER_LBL in web/arena.html must match arena.TIER_LABELS verbatim
        html = (ROOT / "web" / "arena.html").read_text(encoding="utf-8")
        m = re.search(r"const TIER_LBL\s*=\s*\{([\s\S]*?)\};", html)
        self.assertIsNotNone(m, "TIER_LBL block not found in web/arena.html")
        js_pairs = dict(re.findall(r'(\w+)\s*:\s*"([^"]+)"', m.group(1)))
        self.assertEqual(js_pairs, arena.TIER_LABELS)

    def test_phase5_m9_server_invalid_numeric_params(self):
        srv = ThreadingHTTPServer(("127.0.0.1", 0), server.ArenaHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _get(path):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                        return r.status, r.headers.get("Content-Type", ""), json.loads(r.read().decode("utf-8"))
                except urllib.error.HTTPError as e:
                    return e.code, e.headers.get("Content-Type", ""), json.loads(e.read().decode("utf-8"))

            for bad_path in (
                "/api/arena/leaderboard?model_id=qwen35_2b&max_price=notanumber",
                "/api/arena/leaderboard?model_id=qwen35_2b&max_tdp=nan",
                "/api/arena/matrix?max_price=badfloat",
                "/api/arena/winrate?limit=notanint",
            ):
                code, ctype, body = _get(bad_path)
                self.assertEqual(code, 400, f"Expected HTTP 400 for {bad_path}, got {code}: {body}")
                self.assertIn("application/json", ctype)
                self.assertIn("error", body)

            code, ctype, body = _get("/api/arena/cell?chip_id=nonexistent&model_id=qwen35_2b")
            self.assertEqual(code, 404)
            self.assertIn("application/json", ctype)
            self.assertIn("error", body)

            # XChips static SEO assets served cleanly with path-traversal protection
            for spath, expected_ct in (
                ("/robots.txt", "text/plain"),
                ("/llms.txt", "text/plain"),
                ("/zh/llms.txt", "text/plain"),
                ("/sitemap.xml", "application/xml"),
                ("/favicon.svg", "image/svg+xml"),
                ("/chips/rk3588/", "text/html"),
                ("/zh/", "text/html"),
                ("/zh/chips/rk3588/", "text/html"),
                ("/ja/models/qwen35_2b/", "text/html"),
                ("/ko/vs/rk3588-vs-rk3576/", "text/html"),
            ):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{spath}", timeout=5) as r:
                    self.assertEqual(r.status, 200, f"Expected 200 for {spath}")
                    self.assertIn(expected_ct, r.headers.get("Content-Type", ""))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_xchips_rebrand_and_programmatic_seo(self):
        import xml.etree.ElementTree as ET
        import build_pages

        # Zero LMArena / arena.ai brand strings in source docs and code
        for rel in ("README.md", "CONTRIBUTING.md", "db/SCHEMA.md", "server.py", "arena.py", "web/arena.html"):
            txt = (ROOT / rel).read_text(encoding="utf-8")
            self.assertNotRegex(txt, r"(?i)\blmarena\b", f"Stale LMArena reference in {rel}")
            self.assertNotRegex(txt, r"(?i)\barena\.ai\b", f"Stale arena.ai reference in {rel}")

        # web/arena.html auto-enables STATIC_MODE on xchips.org and stays byte-identical to docs/index.html
        web_html = (ROOT / "web" / "arena.html").read_text(encoding="utf-8")
        docs_html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
        self.assertEqual(web_html, docs_html, "docs/index.html must be byte-identical to web/arena.html")
        self.assertIn("xchips.org", web_html)
        self.assertIn('href="https://xchips.org/"', web_html)

        # Custom domain + SEO/GEO artifacts exist and parse cleanly
        docs_dir = ROOT / "docs"
        self.assertEqual((docs_dir / "CNAME").read_text(encoding="utf-8").strip(), "xchips.org")
        self.assertIn("Sitemap: https://xchips.org/sitemap.xml", (docs_dir / "robots.txt").read_text(encoding="utf-8"))
        llms = (docs_dir / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("https://xchips.org/", llms)
        self.assertIn("AX8860", llms)
        self.assertTrue((docs_dir / "favicon.svg").is_file())
        self.assertTrue((docs_dir / "og-card.png").is_file())
        self.assertGreater((docs_dir / "og-card.png").stat().st_size, 10000)

        # Programmatic pages across all 4 locales (en, zh, ja, ko) + hreflang
        chips, models, _ = arena.load_arena_db()
        self.assertTrue((docs_dir / "zh" / "llms.txt").is_file())
        for lang in build_pages.LOCALES:
            base = docs_dir if lang == "en" else (docs_dir / lang)
            self.assertTrue((base / "index.html").is_file(), f"Missing localized app entry: {lang}")
            app_html = (base / "index.html").read_text(encoding="utf-8")
            self.assertIn('hreflang="zh-Hans"', app_html)
            self.assertIn('hreflang="ja"', app_html)
            self.assertIn('hreflang="ko"', app_html)
            for c in chips:
                p = base / "chips" / c["id"] / "index.html"
                self.assertTrue(p.is_file(), f"Missing chip SEO page ({lang}): {p}")
            for m in models:
                p = base / "models" / m["id"] / "index.html"
                self.assertTrue(p.is_file(), f"Missing model SEO page ({lang}): {p}")
            for slug, _a, _b, _lbl in build_pages.VS_PAIRS:
                p = base / "vs" / slug / "index.html"
                self.assertTrue(p.is_file(), f"Missing vs SEO page ({lang}): {p}")

        # Valid multilingual sitemap.xml with expected URL count & xhtml:link alternates
        tree = ET.parse(docs_dir / "sitemap.xml")
        urls = [u[0].text for u in tree.getroot().findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url")]
        expected_urls = len(build_pages.LOCALES) * (4 + len(chips) + len(models) + len(build_pages.VS_PAIRS)) + 2
        self.assertEqual(len(urls), expected_urls)
        self.assertEqual(len(urls), len(set(urls)), "Duplicate URLs in sitemap.xml")
        for u in urls:
            self.assertTrue(u.startswith("https://xchips.org/"), f"Unexpected sitemap URL: {u}")

    def test_growth_ledger_schema_and_state_machine(self):
        import argparse
        import contextlib
        import importlib.util
        import io
        import sqlite3
        from unittest import mock

        spec = importlib.util.spec_from_file_location("growth_ledger", ROOT / "growth" / "ledger.py")
        self.assertIsNotNone(spec)
        ledger = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ledger)

        # _is_social_or_noise rejects .example/.test reserved TLDs and social giants
        for bad_domain in (
            "",
            "foo.example",
            "sandbox.test",
            "sub.demo.test",
            "local.invalid",
            "dev.local",
            "app.localhost",
            "github.com",
            "gist.github.com",
            "x.com",
            "twitter.com",
            "reddit.com",
            "www.reddit.com",
            "sub.medium.com",
            "youtube.com",
            "linkedin.com",
            "xchips.org",
            "docs.mytool.io",
            "cdn.mytool.io",
        ):
            self.assertTrue(ledger._is_social_or_noise(bad_domain), f"Expected noise/social reject for {bad_domain!r}")

        for good_domain in ("openalternative.co", "llmstxt.directory", "saashub.com", "edgebench.io"):
            self.assertFalse(ledger._is_social_or_noise(good_domain), f"Unexpected reject for independent domain {good_domain!r}")

        def _capture(fn, **kwargs):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                fn(argparse.Namespace(**kwargs))
            return buf.getvalue()

        with tempfile.TemporaryDirectory() as td:
            db_path = pathlib.Path(td) / "xchips_growth_test.db"
            self.assertNotEqual(db_path.resolve(), ledger.DEFAULT_DB.resolve())

            # 1. init creates all 6 tables & 9 indexes
            init_out = json.loads(_capture(ledger.cmd_init, db=str(db_path)))
            self.assertEqual(init_out["table_count"], 6)
            self.assertEqual(
                set(init_out["tables"]),
                {
                    "ai_tool_sites",
                    "devto_outbound_links",
                    "referrer_targets",
                    "referrer_success",
                    "referrer_probes",
                    "xchips_site_knowledge",
                },
            )
            self.assertEqual(init_out["index_count"], 9)
            self.assertEqual(len(set(init_out["indexes"])), 9)

            # 2. seed-knowledge & seed-targets work cleanly and are idempotent
            know_out = json.loads(_capture(ledger.cmd_seed_knowledge, db=str(db_path)))
            self.assertGreaterEqual(know_out["upserted_knowledge_rows"], 15)
            targ_out = json.loads(_capture(ledger.cmd_seed_targets, db=str(db_path)))
            self.assertEqual(targ_out["inserted_targets"], len(ledger.CURATED_DAY0_TARGETS))
            self.assertEqual(targ_out["total_pending"], len(ledger.CURATED_DAY0_TARGETS))
            targ_out2 = json.loads(_capture(ledger.cmd_seed_targets, db=str(db_path)))
            self.assertEqual(targ_out2["inserted_targets"], 0)

            # 3. claim -> mark-probe and claim -> mark-success state transitions
            claim_out = json.loads(_capture(ledger.cmd_claim, db=str(db_path), worker="unit-tester", limit=2))
            self.assertEqual(len(claim_out["claimed"]), 2)
            t1, t2 = claim_out["claimed"][0], claim_out["claimed"][1]

            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            try:
                for tid in (t1["id"], t2["id"]):
                    row = conn.execute("SELECT status, claimed_by, attempts FROM referrer_targets WHERE id=?", (tid,)).fetchone()
                    self.assertEqual(row["status"], "sending")
                    self.assertEqual(row["claimed_by"], "unit-tester")
                    self.assertEqual(row["attempts"], 1)
            finally:
                conn.close()

            probe_out = json.loads(
                _capture(
                    ledger.cmd_mark_probe,
                    db=str(db_path),
                    target_id=t1["id"],
                    reason="Login + CAPTCHA gate",
                    mode="captcha",
                    target_status="skipped",
                    submit_links="https://example.org/submit",
                    has_form=True,
                    has_mailto=False,
                    notes="Handoff to human",
                )
            )
            self.assertEqual(probe_out["status"], "skipped")
            self.assertEqual(probe_out["mode"], "captcha")

            succ_out = json.loads(
                _capture(
                    ledger.cmd_mark_success,
                    db=str(db_path),
                    target_id=t2["id"],
                    worker="unit-tester",
                    entry_url="https://github.com/acme/awesome-edge-ai/pull/101",
                    method="github_pr",
                    listed_status="pending_review",
                    listed_url="",
                    evidence_path="",
                    notes="Submitted PR #101",
                )
            )
            self.assertEqual(succ_out["listed_status"], "pending_review")

            # Verify DB state after probe + success transitions, and add 3 more PR rows to test check-prs
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            try:
                r1 = conn.execute("SELECT status, last_error FROM referrer_targets WHERE id=?", (t1["id"],)).fetchone()
                self.assertEqual(r1["status"], "skipped")
                self.assertEqual(r1["last_error"], "Login + CAPTCHA gate")
                p1 = conn.execute("SELECT probe_mode, has_form, has_mailto FROM referrer_probes WHERE target_id=?", (t1["id"],)).fetchone()
                self.assertEqual(p1["probe_mode"], "captcha")
                self.assertEqual(p1["has_form"], 1)
                self.assertEqual(p1["has_mailto"], 0)

                r2 = conn.execute("SELECT status FROM referrer_targets WHERE id=?", (t2["id"],)).fetchone()
                self.assertEqual(r2["status"], "sent")
                s2 = conn.execute(
                    "SELECT submit_method, listed_status, submit_entry_url FROM referrer_success WHERE target_id=?",
                    (t2["id"],),
                ).fetchone()
                self.assertEqual(s2["submit_method"], "github_pr")
                self.assertEqual(s2["listed_status"], "pending_review")

                # Add closed-rejected PR, still-open PR, failing-API PR, and non-PR issue URL
                conn.executemany(
                    """INSERT INTO referrer_success
                       (target_domain, submit_entry_url, submit_method, listed_status, submitted_by)
                       VALUES (?, ?, 'github_pr', 'pending_review', 'unit-tester')""",
                    [
                        ("github.com", "https://github.com/acme/awesome-local-llms/pull/102"),
                        ("github.com", "https://github.com/acme/awesome-npu/pull/103"),
                        ("github.com", "https://github.com/acme/awesome-broken/pull/104"),
                        ("github.com", "https://github.com/acme/awesome-npu/issues/9"),
                    ],
                )
                conn.commit()
            finally:
                conn.close()

            # 4. check-prs transitions merged -> listed, closed/unmerged -> rejected, open -> pending_review, errors isolated
            def _fake_gh_get_pr(owner, repo, pr_num):
                if pr_num == "101":
                    return {
                        "state": "closed",
                        "merged_at": "2026-12-19T02:00:00Z",
                        "html_url": f"https://github.com/{owner}/{repo}/pull/101",
                    }
                if pr_num == "102":
                    return {
                        "state": "closed",
                        "merged_at": None,
                        "html_url": f"https://github.com/{owner}/{repo}/pull/102",
                    }
                if pr_num == "103":
                    return {
                        "state": "open",
                        "merged_at": None,
                        "html_url": f"https://github.com/{owner}/{repo}/pull/103",
                    }
                raise RuntimeError("HTTP 502 Bad Gateway")

            with mock.patch.object(ledger, "_gh_get_pr", side_effect=_fake_gh_get_pr):
                pr_out = json.loads(_capture(ledger.cmd_check_prs, db=str(db_path)))

            self.assertEqual(pr_out["checked"], 4)
            self.assertEqual(len(pr_out["merged_now"]), 1)
            self.assertEqual(len(pr_out["rejected_now"]), 1)
            self.assertEqual(len(pr_out["still_open"]), 1)
            self.assertEqual(len(pr_out["errors"]), 1)
            self.assertEqual(pr_out["merged_now"][0]["pr"], 101)
            self.assertEqual(pr_out["rejected_now"][0]["pr"], 102)
            self.assertEqual(pr_out["still_open"][0]["state"], "open")

            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            try:
                by_url = {
                    r["submit_entry_url"]: dict(r)
                    for r in conn.execute(
                        "SELECT submit_entry_url, listed_status, listed_url, listed_verified_at FROM referrer_success"
                    ).fetchall()
                }
                self.assertEqual(by_url["https://github.com/acme/awesome-edge-ai/pull/101"]["listed_status"], "listed")
                self.assertEqual(
                    by_url["https://github.com/acme/awesome-edge-ai/pull/101"]["listed_url"],
                    "https://github.com/acme/awesome-edge-ai/pull/101",
                )
                self.assertTrue(by_url["https://github.com/acme/awesome-edge-ai/pull/101"]["listed_verified_at"])
                self.assertEqual(by_url["https://github.com/acme/awesome-local-llms/pull/102"]["listed_status"], "rejected")
                self.assertTrue(by_url["https://github.com/acme/awesome-local-llms/pull/102"]["listed_verified_at"])
                self.assertEqual(by_url["https://github.com/acme/awesome-npu/pull/103"]["listed_status"], "pending_review")
                self.assertTrue(by_url["https://github.com/acme/awesome-npu/pull/103"]["listed_verified_at"])
                self.assertEqual(by_url["https://github.com/acme/awesome-broken/pull/104"]["listed_status"], "pending_review")
                self.assertIsNone(by_url["https://github.com/acme/awesome-npu/issues/9"]["listed_verified_at"])
            finally:
                conn.close()

            # 5. export-handoff prints clean Markdown checklist of probes & pending targets grouped by priority
            md = _capture(ledger.cmd_export_handoff, db=str(db_path))
            self.assertIn("# XChips Growth Handoff Checklist", md)
            self.assertIn("referrer_probes`: 1", md)
            self.assertIn("Login + CAPTCHA gate", md)
            self.assertIn(f"referrer_targets`: {len(ledger.CURATED_DAY0_TARGETS) - 2}", md)
            self.assertIn("### Priority 1", md)
            self.assertIn("### Priority 2", md)
            self.assertIn("### Priority 3", md)
            self.assertIn("- [ ] **", md)
            self.assertNotIn(f"id #{t1['id']})", md)
            self.assertNotIn(f"id #{t2['id']})", md)

    def test_pure_ar_only_excludes_speculative_and_mtp_runs(self):
        lb_all = arena.get_leaderboard(model_id="qwen35_2b", verified_only=True, pure_ar_only=False)
        lb_ar = arena.get_leaderboard(model_id="qwen35_2b", verified_only=True, pure_ar_only=True)
        by_all = {e["chip_id"]: e for e in lb_all["entries"]}
        by_ar = {e["chip_id"]: e for e in lb_ar["entries"]}
        self.assertAlmostEqual(by_all["apple_m6"]["decode_tps"], 85.59, places=2)
        self.assertAlmostEqual(by_ar["apple_m6"]["decode_tps"], 63.89, places=2)
        self.assertAlmostEqual(by_all["ax8860"]["decode_tps"], 128.5, places=2)
        self.assertAlmostEqual(by_ar["ax8860"]["decode_tps"], 76.2, places=2)
        self.assertAlmostEqual(by_ar["rk1828"]["decode_tps"], 109.53, places=2)

        lb35_all = arena.get_leaderboard(model_id="qwen35_35b_a3b", verified_only=True, pure_ar_only=False)
        lb35_ar = arena.get_leaderboard(model_id="qwen35_35b_a3b", verified_only=True, pure_ar_only=True)
        by35_all = {e["chip_id"]: e for e in lb35_all["entries"]}
        by35_ar = {e["chip_id"]: e for e in lb35_ar["entries"]}
        self.assertAlmostEqual(by35_all["jetson_agx_thor_t5000"]["decode_tps"], 81.7, places=2)
        self.assertAlmostEqual(by35_ar["jetson_agx_thor_t5000"]["decode_tps"], 53.1, places=2)
        self.assertAlmostEqual(by35_ar["ax8860"]["decode_tps"], 78.1, places=2)

    def test_analytics_and_star_cta_across_all_pages(self):
        import build_pages

        ga_id = build_pages.GA_MEASUREMENT_ID
        self.assertTrue(ga_id.startswith("G-"))
        gh_url = build_pages.GITHUB_URL

        web_html = (ROOT / "web" / "arena.html").read_text(encoding="utf-8")
        for needle in (
            ga_id,
            f"https://www.googletagmanager.com/gtag/js?id={ga_id}",
            'location.hostname',
            '127.0.0.1',
            gh_url,
            "Star on GitHub",
            "Submit Board",
            "在 GitHub 点星",
            "提交开发板",
            "GitHub でスター",
            "ボード投稿",
            "GitHub 스타",
            "보드 제출",
            'id="f-pure-ar"',
            'id="home-bento"',
        ):
            self.assertIn(needle, web_html, f"Missing {needle!r} in web/arena.html")

        docs_dir = ROOT / "docs"
        html_files = sorted(
            p for p in docs_dir.rglob("*.html")
            if not p.name.startswith("google")
        )
        self.assertGreaterEqual(len(html_files), 460)
        for p in html_files:
            txt = p.read_text(encoding="utf-8")
            self.assertIn(ga_id, txt, f"Missing GA4 ID {ga_id} in {p}")
            self.assertIn(gh_url, txt, f"Missing GitHub CTA URL in {p}")
            self.assertIn("btn-star", txt, f"Missing Star CTA button in {p}")
            rel = p.relative_to(docs_dir).as_posix()
            # Localized static pages (excluding JS-localized app entries zh/ja/ko index.html)
            if rel not in {"zh/index.html", "ja/index.html", "ko/index.html"}:
                if rel.startswith("zh/"):
                    self.assertIn("在 GitHub 点星", txt, f"Missing ZH Star CTA in {p}")
                    self.assertIn("提交开发板", txt, f"Missing ZH Submit CTA in {p}")
                elif rel.startswith("ja/"):
                    self.assertIn("GitHub でスター", txt, f"Missing JA Star CTA in {p}")
                    self.assertIn("ボード投稿", txt, f"Missing JA Submit CTA in {p}")
                elif rel.startswith("ko/"):
                    self.assertIn("GitHub 스타", txt, f"Missing KO Star CTA in {p}")
                    self.assertIn("보드 제출", txt, f"Missing KO Submit CTA in {p}")
                else:
                    self.assertIn("Star on GitHub", txt, f"Missing EN Star CTA in {p}")
                    self.assertIn("Submit Board", txt, f"Missing EN Submit CTA in {p}")


    def test_price_basis_and_dec2026_additions(self):
        chips, models, _ = arena.load_arena_db()
        valid_basis = {"soc_bare", "module_som", "devkit_sbc", "full_system", "undisclosed"}
        valid_status = {"official_verified", "channel_est", "vendor_bom_est", "unverified_removed", "undisclosed"}
        for c in chips:
            basis = c.get("price_basis")
            status = c.get("price_status")
            self.assertIn(basis, valid_basis, f"Invalid price_basis on {c['id']}: {basis}")
            self.assertIn(status, valid_status, f"Invalid price_status on {c['id']}: {status}")
            has_price = c.get("price_usd") is not None and float(c["price_usd"]) > 0
            if has_price:
                self.assertNotEqual(basis, "undisclosed", f"Priced chip {c['id']} cannot be undisclosed")
                self.assertTrue(str(c.get("price_source_url") or "").startswith("https://"), f"Priced chip {c['id']} missing https price_source_url")
                self.assertTrue(c.get("price_checked_at"), f"Priced chip {c['id']} missing price_checked_at")
            else:
                self.assertEqual(basis, "undisclosed", f"Unpriced chip {c['id']} must be undisclosed")
                self.assertIn(status, {"undisclosed", "unverified_removed"})
            if c.get("source") == "nda_vendor_briefing":
                self.assertFalse(has_price, f"NDA chip {c['id']} must not expose unverified public price_usd")

        chip_map = {c["id"]: c for c in chips}
        self.assertIn("minisforum_t5_max_388", chip_map)
        t5 = chip_map["minisforum_t5_max_388"]
        self.assertEqual(t5["price_basis"], "full_system")
        self.assertEqual(t5["mem_type"], "LPDDR5-6400")
        self.assertAlmostEqual(t5["mem_bw_peak_gbs"], 204.8, places=1)
        # Ensure _chip_brief surfaces price_basis & price_note
        brief = arena._chip_brief(t5)
        self.assertEqual(brief["price_basis"], "full_system")
        self.assertTrue(brief["price_note"])

        model_map = {m["id"]: m for m in models}
        for mid in ("qwen4_35b_a3b", "muse_glimmer_15_30b", "nemochonk_nano_95b_a7b"):
            self.assertIn(mid, model_map)
            r_t5 = sim.simulate_strategies(t5, model_map[mid])
            self.assertIn("strategies", r_t5)
        # Muse Glimmer 1.5 fits on 48GB T5 Max-388; NemoChonk Nano 95B OOMs on 48GB
        self.assertFalse(sim.simulate_strategies(t5, model_map["muse_glimmer_15_30b"])["oom"])
        self.assertTrue(sim.simulate_strategies(t5, model_map["nemochonk_nano_95b_a7b"])["oom"])
        # Qwen4-35B-A3B (~29.2GB w/ PLE+MTP) fits 48GB T5 Max-388, OOMs 16GB RK3588
        self.assertFalse(sim.simulate_strategies(t5, model_map["qwen4_35b_a3b"])["oom"])
        self.assertTrue(sim.simulate_strategies(chip_map["rk3588"], model_map["qwen4_35b_a3b"])["oom"])

    def test_hardware_tier_group_partition(self):
        all_lb = arena.get_leaderboard(model_id="qwen35_2b", category="overall")
        all_ids = {e["chip_id"] for e in all_lb["entries"]}
        edge = {e["chip_id"] for e in arena.get_leaderboard(model_id="qwen35_2b", category="edge_silicon")["entries"]}
        sbc = {e["chip_id"] for e in arena.get_leaderboard(model_id="qwen35_2b", category="sbc_devkit")["entries"]}
        minipc = {e["chip_id"] for e in arena.get_leaderboard(model_id="qwen35_2b", category="minipc_workstation")["entries"]}
        self.assertGreater(len(edge), 0)
        self.assertGreater(len(sbc), 0)
        self.assertGreater(len(minipc), 0)
        self.assertEqual(len(edge & sbc), 0)
        self.assertEqual(len(edge & minipc), 0)
        self.assertEqual(len(sbc & minipc), 0)
        self.assertEqual(edge | sbc | minipc, all_ids, "Tier groups must partition all 83 chips cleanly")
        self.assertIn("rk3588", edge)
        self.assertIn("jetson_orin_nano_super", sbc)
        self.assertIn("minisforum_t5_max_388", minipc)


if __name__ == "__main__":
    unittest.main()
