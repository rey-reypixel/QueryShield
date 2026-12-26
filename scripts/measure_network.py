"""One persistent TLS 1.3 connection against a new connection per message.

Everything runs on this machine, so the network distance is emulated: a relay
delays each direction by half the round trip, and one round trip is slept for
the TCP handshake, which the relay cannot delay.
"""
import json
import queue
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vdp.edge import EdgeDevice, IngestionGateway  # noqa: E402
from vdp.transport import SecureClient, SecureServer  # noqa: E402


class Relay:
    def __init__(self, target, rtt):
        self.target, self.half = target, rtt / 2
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            try:
                a, _ = self.sock.accept()
            except OSError:
                return
            b = socket.create_connection(("127.0.0.1", self.target))
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=self._pump, args=(x, y), daemon=True).start()

    def _pump(self, x, y):
        """Delay every chunk by the same amount, as a real link does. Chunks in
        flight together stay together; sleeping per chunk would add their delays up."""
        q = queue.Queue()

        def deliver():
            try:
                while (item := q.get())[1]:
                    time.sleep(max(0, item[0] - time.perf_counter()))
                    y.sendall(item[1])
                y.shutdown(socket.SHUT_WR)
            except OSError:
                pass
        threading.Thread(target=deliver, daemon=True).start()
        try:
            while data := x.recv(65536):
                q.put((time.perf_counter() + self.half, data))
        except OSError:
            pass
        q.put((0, b""))


def measure(rtt_ms, n):
    dev, gate = EdgeDevice("river-1"), IngestionGateway()
    gate.register(dev)
    server = SecureServer(lambda m: {"ok": gate.accept(m)["seq"]})
    rtt, relay = rtt_ms / 1000, Relay(server.port, rtt_ms / 1000)

    def connect():
        time.sleep(rtt)
        return SecureClient(server, relay.port)

    msgs = [dev.capture("river", {"level": [0.5] * 3}, i) for i in range(2 * n)]
    t = time.perf_counter()
    c = connect()
    for m in msgs[:n]:
        c.send(m)
    one = time.perf_counter() - t
    c.close()
    t = time.perf_counter()
    for m in msgs[n:]:
        c = connect()
        c.send(m)
        c.close()
    many = time.perf_counter() - t
    server.close()
    relay.sock.close()
    return {"round_trip_ms": rtt_ms, "messages": n,
            "persistent_ms_per_message": round(1000 * one / n, 1),
            "reconnecting_ms_per_message": round(1000 * many / n, 1),
            "time_saved_pct": round(100 * (1 - one / many), 1)}


if __name__ == "__main__":
    with ThreadPoolExecutor(3) as pool:      # mostly sleeping, so they do not compete
        rows = list(pool.map(lambda r: measure(r, 40), (20, 50, 100)))
    (ROOT / "models" / "network_metrics.json").write_text(json.dumps(
        {"note": "emulated distance on one machine; baseline opens a new TLS 1.3 "
                 "connection per message, without session resumption", "results": rows}, indent=2) + "\n")
    for r in rows:
        print(r)
