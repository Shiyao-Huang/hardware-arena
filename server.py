#!/usr/bin/env python3
"""
Hardware Arena — Zero-dependency HTTP server.
Serves the interactive LMArena-style Edge AI Hardware Leaderboard, Blind Battle,
Pareto Scatter, 82x15 Heatmap, Pairwise Win-Rate Matrix, and Community Submission APIs.
"""

import argparse
import json
import pathlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import arena
import sim

ROOT = pathlib.Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"


class ArenaHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, ctype: str, body: bytes):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, code: int, obj):
        self._send(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/arena", "/index.html"):
            return self._send(200, "text/html; charset=utf-8", (WEB_DIR / "arena.html").read_bytes())

        if path == "/api/arena/overview":
            return self._send_json(200, arena.get_overview())

        if path == "/api/arena/leaderboard":
            def _opt_float(key):
                v = (qs.get(key) or [""])[0].strip()
                if not v:
                    return None
                try:
                    return float(v)
                except ValueError:
                    return None

            res = arena.get_leaderboard(
                model_id=(qs.get("model_id") or ["qwen25_15b"])[0],
                category=(qs.get("category") or ["overall"])[0],
                vendor=(qs.get("vendor") or [""])[0],
                verified_only=(qs.get("verified_only") or ["0"])[0].lower() in ("1", "true", "yes"),
                supply_status=(qs.get("supply_status") or [""])[0],
                max_price=_opt_float("max_price"),
                max_tdp=_opt_float("max_tdp"),
                query=(qs.get("q") or [""])[0],
                sort_by=(qs.get("sort") or ["arena_elo"])[0],
            )
            return self._send_json(200, res)

        if path == "/api/arena/cell":
            chip_id = (qs.get("chip_id") or [""])[0]
            model_id = (qs.get("model_id") or [""])[0]
            res = arena.get_cell_detail(chip_id, model_id)
            return self._send_json(404 if "error" in res else 200, res)

        if path == "/api/arena/matrix":
            max_price_s = (qs.get("max_price") or [""])[0].strip()
            max_price = float(max_price_s) if max_price_s else None
            vendor = (qs.get("vendor") or [""])[0]
            verified_only = (qs.get("verified_only") or ["0"])[0].lower() in ("1", "true", "yes")
            return self._send_json(200, arena.get_matrix(max_price=max_price, vendor=vendor, verified_only=verified_only))

        if path == "/api/arena/compare":
            raw_ids = (qs.get("chips") or [""])[0]
            chip_ids = [x.strip() for x in raw_ids.split(",") if x.strip()]
            return self._send_json(200, arena.get_compare(chip_ids))

        if path == "/api/arena/battle/match":
            res = arena.create_battle_match(
                model_id=(qs.get("model_id") or ["qwen25_15b"])[0],
                category=(qs.get("category") or ["overall"])[0],
                chip_a_id=(qs.get("chip_a") or [""])[0],
                chip_b_id=(qs.get("chip_b") or [""])[0],
            )
            return self._send_json(200, res)

        if path == "/api/arena/winrate":
            res = arena.get_winrate_matrix(
                model_id=(qs.get("model_id") or ["qwen25_15b"])[0],
                limit=int((qs.get("limit") or ["8"])[0]),
            )
            return self._send_json(200, res)

        if path == "/api/calibrate":
            chips = sim.load_json(sim.DB_DIR / "chips.json")["chips"]
            models = sim.load_json(sim.DB_DIR / "models.json")["models"]
            anchors = sim.load_json(sim.DB_DIR / "calibration.json")["anchors"]
            cmap = {c["id"]: c for c in chips}
            mmap = {m["id"]: m for m in models}
            rows, errs = [], []
            for a in anchors:
                res = sim.simulate_strategies(cmap[a["chip_id"]], mmap[a["model_id"]])
                st = {s["key"]: s for s in res["strategies"]}[a["strategy"]]
                err = (st["tps_expected"] - a["measured_tps"]) / a["measured_tps"] * 100.0
                errs.append(abs(err))
                rows.append({
                    "name": a["name"],
                    "measured_tps": a["measured_tps"],
                    "sim_tps": st["tps_expected"],
                    "err_pct": round(err, 1),
                })
            return self._send_json(200, {"rows": rows, "mape_pct": round(sum(errs) / max(len(errs), 1), 2)})

        return self._send_json(404, {"error": "not_found"})

    def do_POST(self):
        path = urlparse(self.path).path
        clen = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(clen) if clen > 0 else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
        except Exception as e:
            return self._send_json(400, {"error": f"bad_json: {e}"})

        if path == "/api/arena/submit":
            code, res = arena.submit_recipe(payload)
            return self._send_json(code, res)

        if path == "/api/arena/battle/vote":
            code, res = arena.vote_battle(
                match_id=str(payload.get("match_id", "")).strip(),
                winner=str(payload.get("winner", "")).strip(),
            )
            return self._send_json(code, res)

        return self._send_json(404, {"error": "not_found"})


def main():
    p = argparse.ArgumentParser(description="Hardware Arena — Edge AI Silicon Leaderboard & Blind Battle")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=18765)
    args = p.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), ArenaHandler)
    print(f"Hardware Arena running at http://{args.host}:{args.port}/", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
