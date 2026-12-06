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
        self.assertEqual(st["total_chips"], 55)
        self.assertEqual(st["total_models"], 9)
        self.assertEqual(st["total_cells"], 495)
        self.assertGreaterEqual(st["total_submissions"], 16)
        self.assertIsNotNone(ov["top_submission"])

    def test_leaderboard_and_categories(self):
        lb = arena.get_leaderboard(model_id="qwen25_15b", sort_by="arena_elo")
        self.assertEqual(lb["count"], 55)
        self.assertGreaterEqual(len(lb["pareto_chip_ids"]), 3)
        self.assertGreater(lb["entries"][0]["arena_elo"], lb["entries"][-1]["arena_elo"])

        budget = arena.get_leaderboard(model_id="qwen25_15b", category="ultra_budget")
        self.assertGreater(budget["count"], 0)
        for e in budget["entries"]:
            self.assertGreater(e["chip"]["price_usd"], 0)
            self.assertLessEqual(e["chip"]["price_usd"], 10.0)

    def test_cell_ladder(self):
        cell = arena.get_cell_detail("rk3562", "edge_v23_03b_dualffn")
        self.assertEqual(len(cell["ladder"]), 4)
        self.assertAlmostEqual(cell["ladder"][-1]["decode_tps"], 43.4, places=1)
        self.assertGreater(cell["ladder"][-1]["speedup_vs_base"], 7.0)

    def test_matrix_and_winrate(self):
        mat = arena.get_matrix()
        self.assertEqual(len(mat["rows"]), 55)
        self.assertEqual(len(mat["models"]), 9)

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


if __name__ == "__main__":
    unittest.main()
