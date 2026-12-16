import unittest
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import arena
import sim


class TestHardwareArena(unittest.TestCase):
    def test_overview_and_counts(self):
        ov = arena.get_overview()
        st = ov["stats"]
        self.assertEqual(st["total_chips"], 82)
        self.assertEqual(st["total_models"], 15)
        self.assertEqual(st["total_cells"], 1230)
        self.assertGreaterEqual(st["total_submissions"], 130)
        self.assertIsNotNone(ov["top_submission"])

    def test_leaderboard_and_categories(self):
        lb = arena.get_leaderboard(model_id="qwen25_15b", sort_by="arena_elo")
        self.assertEqual(lb["count"], 82)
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
        self.assertEqual(len(mat["rows"]), 82)
        self.assertEqual(len(mat["models"]), 15)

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
        self.assertGreaterEqual(len(with_usage), 78)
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
        self.assertAlmostEqual(cell["ladder"][-1]["decode_tps"], 100.55, places=1)
        self.assertEqual(cell["ladder"][-1]["verification_tier"], "lab_verified")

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

        # 100% of submissions have non-empty https:// code_url AND valid non-empty links[]
        for s in subs:
            code_url = str(s.get("code_url") or "")
            self.assertTrue(code_url.startswith("https://"), f"Submission {s['id']} missing https:// code_url: {code_url!r}")
            links = s.get("links")
            self.assertIsInstance(links, list, f"Submission {s['id']} missing links[]")
            self.assertGreaterEqual(len(links), 1, f"Submission {s['id']} has empty links[]")
            for lk in links:
                self.assertIn(lk.get("kind"), valid_kinds, f"Invalid kind in submission {s['id']}: {lk}")
                self.assertTrue(str(lk.get("label") or "").strip(), f"Empty label in submission {s['id']}: {lk}")
                self.assertTrue(str(lk.get("url") or "").startswith("https://"), f"Non-https URL in submission {s['id']}: {lk}")

        # 100% of models (15) carry Schema v2.0 metadata and valid links[]
        self.assertEqual(len(models), 15)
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
                self.assertTrue(str(lk.get("url") or "").startswith("https://"))

        # >= 80 chips have valid usage.links[] and usage.qwen35_npu_status
        v2_usage_chips = 0
        for c in chips:
            u = c.get("usage") or {}
            if not u:
                continue
            ulinks = u.get("links")
            q35 = u.get("qwen35_npu_status")
            if isinstance(ulinks, list) and len(ulinks) >= 1 and q35 in valid_q35:
                for lk in ulinks:
                    self.assertIn(lk.get("kind"), valid_kinds, f"Invalid kind in chip {c['id']}: {lk}")
                    self.assertTrue(str(lk.get("label") or "").strip())
                    self.assertTrue(str(lk.get("url") or "").startswith("https://"))
                v2_usage_chips += 1
        self.assertGreaterEqual(v2_usage_chips, 80, f"Expected >=80 chips with Schema v2.0 usage.links & qwen35_npu_status, got {v2_usage_chips}")

    def test_submit_benchmark_normalizes_multi_links(self):
        raw = [
            {"url": "https://modelscope.cn/models/Qwen/Qwen3-4B"},
            {"url": "https://huggingface.co/Qwen/Qwen3-4B", "label": "HF Weights"},
            {"url": "https://github.com/airockchip/rknn-llm"},
            {"url": "https://github.com/airockchip/rknn-llm", "label": "Duplicate"},
            {"url": "https://modelers.cn/models/Ascend/foo"},
            {"url": "https://gitee.com/openharmony-sig/device_soc_spreadtrum"},
            {"url": "javascript:alert(1)", "label": "Bad"},
            {"url": "ftp://example.com/file"},
            {"url": ""},
        ]
        norm = arena.normalize_links(raw, fallback_url="https://developer.d-robotics.cc/oe_llm_doc/guide/benchmark/s600/llm_benchmark", default_label="S600 Benchmark")
        urls = [x["url"] for x in norm]
        kinds = {x["url"]: x["kind"] for x in norm}
        self.assertEqual(len(urls), len(set(urls)), "Links must be deduplicated")
        self.assertEqual(len(norm), 6)
        self.assertEqual(kinds["https://modelscope.cn/models/Qwen/Qwen3-4B"], "modelscope")
        self.assertEqual(kinds["https://huggingface.co/Qwen/Qwen3-4B"], "huggingface")
        self.assertEqual(kinds["https://github.com/airockchip/rknn-llm"], "github")
        self.assertEqual(kinds["https://modelers.cn/models/Ascend/foo"], "modelers")
        self.assertEqual(kinds["https://gitee.com/openharmony-sig/device_soc_spreadtrum"], "gitee")
        self.assertEqual(kinds["https://developer.d-robotics.cc/oe_llm_doc/guide/benchmark/s600/llm_benchmark"], "benchmark")
        self.assertTrue(hasattr(arena, "submit_benchmark"))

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


if __name__ == "__main__":
    unittest.main()
