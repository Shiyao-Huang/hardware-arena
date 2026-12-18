#!/usr/bin/env python3
"""
XChips (xchips.org) — Zero-dependency HTTP server.
Serves the interactive Edge AI ChipSpeed & ChipScore Leaderboard, Blind Latency Test,
Pareto Scatter, 82x15 Heatmap, Pairwise Win-Rate Matrix, and Community Submission APIs.
"""

import argparse
import json
import math
import pathlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import arena
import sim

ROOT = pathlib.Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
DOCS_DIR = ROOT / "docs"

STATIC_MIME = {
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".txt": "text/plain; charset=utf-8",
    ".xml": "application/xml; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}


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
        self._send(code, "application/json; charset=utf-8", json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8"))

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def _parse_opt_float(self, qs, key):
        v = (qs.get(key) or [""])[0].strip()
        if not v:
            return None, None
        try:
            f = float(v)
        except ValueError:
            return None, f"Invalid numeric parameter {key}: {v!r}"
        if not math.isfinite(f):
            return None, f"Non-finite numeric parameter {key}: {v!r}"
        return f, None

    def _parse_int(self, qs, key, default: int, min_v: int = 1, max_v: int = 200):
        v = (qs.get(key) or [""])[0].strip()
        if not v:
            return default, None
        try:
            n = int(v)
        except ValueError:
            return None, f"Invalid integer parameter {key}: {v!r}"
        if n < min_v or n > max_v:
            return None, f"Parameter {key} must be between {min_v} and {max_v}"
        return n, None

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path in ("/", "/arena", "/index.html"):
            return self._send(200, "text/html; charset=utf-8", (WEB_DIR / "arena.html").read_bytes())

        if path == "/api/arena/overview":
            return self._send_json(200, arena.get_overview())

        if path == "/api/arena/leaderboard":
            max_price, err = self._parse_opt_float(qs, "max_price")
            if err:
                return self._send_json(400, {"error": err})
            max_tdp, err = self._parse_opt_float(qs, "max_tdp")
            if err:
                return self._send_json(400, {"error": err})

            res = arena.get_leaderboard(
                model_id=(qs.get("model_id") or ["qwen25_15b"])[0],
                category=(qs.get("category") or ["overall"])[0],
                vendor=(qs.get("vendor") or [""])[0],
                verified_only=(qs.get("verified_only") or ["0"])[0].lower() in ("1", "true", "yes"),
                supply_status=(qs.get("supply_status") or [""])[0],
                max_price=max_price,
                max_tdp=max_tdp,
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
            max_price, err = self._parse_opt_float(qs, "max_price")
            if err:
                return self._send_json(400, {"error": err})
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
            return self._send_json(400 if "error" in res else 200, res)

        if path == "/api/arena/winrate":
            limit, err = self._parse_int(qs, "limit", default=8, min_v=1, max_v=100)
            if err:
                return self._send_json(400, {"error": err})
            res = arena.get_winrate_matrix(
                model_id=(qs.get("model_id") or ["qwen25_15b"])[0],
                limit=limit,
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

        if path in ("/favicon.svg", "/og-card.png", "/robots.txt", "/sitemap.xml", "/llms.txt") or path.startswith(("/chips/", "/models/", "/vs/", "/data/")):
            rel = path.lstrip("/")
            cand = (DOCS_DIR / rel).resolve()
            docs_root = DOCS_DIR.resolve()
            if str(cand).startswith(str(docs_root) + "/") or cand == docs_root:
                if cand.is_dir():
                    cand = cand / "index.html"
                if cand.is_file():
                    ctype = STATIC_MIME.get(cand.suffix.lower(), "application/octet-stream")
                    return self._send(200, ctype, cand.read_bytes())

        return self._send_json(404, {"error": "not_found"})

    def do_POST(self):
        path = urlparse(self.path).path
        raw_clen = self.headers.get("Content-Length", "0")
        try:
            clen = int(raw_clen)
        except (TypeError, ValueError):
            return self._send_json(400, {"error": f"Invalid Content-Length: {raw_clen!r}"})
        if clen < 0 or clen > 1_048_576:
            return self._send_json(400, {"error": f"Content-Length out of range: {clen}"})
        raw = self.rfile.read(clen) if clen > 0 else b"{}"
        def _reject_nan_const(c):
            raise ValueError(f"Non-RFC-8259 JSON constant not allowed: {c}")

        try:
            payload = json.loads(raw.decode("utf-8"), parse_constant=_reject_nan_const)
        except Exception as e:
            return self._send_json(400, {"error": f"bad_json: {e}"})
        if not isinstance(payload, dict):
            return self._send_json(400, {"error": "JSON body must be an object"})

        if path == "/api/arena/submit":
            code, res = arena.submit_recipe(payload)
            return self._send_json(code, res)

        if path == "/api/arena/battle/vote":
            code, res = arena.vote_battle(
                match_id=str(payload.get("match_id", "")).strip(),
                winner=str(payload.get("winner", "")).strip(),
            )
            return self._send_json(code, res)

        if path in ("/favicon.svg", "/og-card.png", "/robots.txt", "/sitemap.xml", "/llms.txt") or path.startswith(("/chips/", "/models/", "/vs/", "/data/")):
            rel = path.lstrip("/")
            cand = (DOCS_DIR / rel).resolve()
            docs_root = DOCS_DIR.resolve()
            if str(cand).startswith(str(docs_root) + "/") or cand == docs_root:
                if cand.is_dir():
                    cand = cand / "index.html"
                if cand.is_file():
                    ctype = STATIC_MIME.get(cand.suffix.lower(), "application/octet-stream")
                    return self._send(200, ctype, cand.read_bytes())

        return self._send_json(404, {"error": "not_found"})


def main():
    p = argparse.ArgumentParser(description="XChips (xchips.org) — Edge AI Chip Speed & Score Benchmark")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=18765)
    args = p.parse_args()
    srv = ThreadingHTTPServer((args.host, args.port), ArenaHandler)
    print(f"XChips running at http://{args.host}:{args.port}/", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
