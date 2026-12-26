"""Start the demo:            python run.py
Check every scene instead:  python run.py --check
"""
import argparse
import json
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from vdp.enclave import Enclave
from vdp.scenes import DEMO, SCENES, load_tiles, metrics
from vdp.system import System

WEB = Path(__file__).resolve().parent / "web"
TYPES = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}
LOCK = threading.Lock()


def play(enclave, tiles, name):
    """Run one scene on a fresh system and return everything that happened."""
    system = System(enclave)
    try:
        return list(SCENES[name][2](system, tiles)), system
    finally:
        system.close()


def check(enclave, tiles) -> int:
    def of(ev, t):
        return [e for e in ev if e["t"] == t]
    results = []

    def expect(scene, what, ok):
        results.append(ok)
        print(f"  {'PASS' if ok else 'FAIL'}  {scene:16s} {what}")

    ev, _ = play(enclave, tiles, "flood")
    acts = [e["action"] for e in of(ev, "action")]
    expect("Real flood", f"actions fired once each, in order: {', '.join(acts)}",
           acts == ["release_funds", "send_alert", "open_spillway"])
    ev, _ = play(enclave, tiles, "tampered")
    bad = [e for e in of(ev, "reading") if not e["ok"]]
    expect("Faked reading", f"rejected: {bad[0]['reason'] if bad else 'NOT REJECTED'}",
           len(bad) == 1 and not of(ev, "action"))
    ev, _ = play(enclave, tiles, "broken")
    top, alone = (max(e[k] for e in of(ev, "score")) for k in ("score", "sensor_only"))
    expect("Broken sensor", f"highest score {top}, against {alone} from the sensor alone",
           top < 70 < alone and not of(ev, "action"))
    ev, _ = play(enclave, tiles, "node")
    blocks = of(ev, "block")
    expect("Dishonest node", f"{len(blocks)} true scores recorded despite the liar",
           bool(blocks) and all(list(b["votes"].values()).count("agree") == 3 for b in blocks))
    ev, system = play(enclave, tiles, "rules")
    refused = of(ev, "refused")
    expect("Lone rule change", f"refused: {refused[0]['reason'] if refused else 'NOT REFUSED'}",
           len(refused) == 1 and system.contract.rules["fund_release"] == 75.0)
    ev, _ = play(enclave, tiles, "history")
    h = of(ev, "history")[0]
    expect("Edited history", f"detected at block {h['detected_at']}, {h['clean_copies']} clean copies agree",
           h["detected_at"] == h["height"] and h["clean_copies"] == 3)
    print(f"{sum(results)} of {len(results)} scenes passed")
    return 0 if all(results) else 1


def handler(enclave, tiles):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: bytes, kind: str, code=200):
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/api/scenes":
                data = {"scenes": [{"id": k, "title": v[0], "claims": v[1]} for k, v in SCENES.items()],
                        "metrics": metrics()}
                return self._send(json.dumps(data).encode(), "application/json")
            if path.startswith("/api/run/") and path[9:] in SCENES:
                with LOCK:
                    events, _ = play(enclave, tiles, path[9:])
                return self._send(json.dumps(events).encode(), "application/json")
            name = "index.html" if path == "/" else path[1:]
            if name in {p.name for p in WEB.iterdir()}:
                return self._send((WEB / name).read_bytes(), TYPES.get(Path(name).suffix, "text/plain"))
            self._send(b"not found", "text/plain", 404)

        def log_message(self, *_):
            pass
    return Handler


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--check", action="store_true", help="run every scene and report pass or fail")
    a.add_argument("--port", type=int, default=8100)
    a.add_argument("--no-browser", action="store_true")
    args = a.parse_args()
    if not (DEMO / "tiles.npz").exists():
        print("Fetching the demo's satellite images (one time only)...")
        from scripts.make_demo_tiles import main as fetch
        fetch()
    enclave, tiles = Enclave(), load_tiles()
    if args.check:
        sys.exit(check(enclave, tiles))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(enclave, tiles))
    url = f"http://localhost:{args.port}"
    print(f"Demo running at {url}  (Ctrl+C to stop)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
