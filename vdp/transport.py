"""Data transmission interface (119): messages over one persistent TLS 1.3 link."""
import datetime
import json
import socket
import ssl
import tempfile
import threading
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def _certificate(folder: Path):
    """A throwaway self-signed certificate, made fresh for each run."""
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5))
            .not_valid_after(now + datetime.timedelta(days=1))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), False)
            .sign(key, hashes.SHA256()))
    c, k = folder / "cert.pem", folder / "key.pem"
    c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    k.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                    serialization.PrivateFormat.PKCS8,
                                    serialization.NoEncryption()))
    return c, k


class SecureServer:
    """Answers each JSON line with handler(message). Localhost only."""

    def __init__(self, handler):
        self.handler = handler
        self._ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.client_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        with tempfile.TemporaryDirectory() as d:
            cert, key = _certificate(Path(d))
            self._ctx.load_cert_chain(cert, key)
            self.client_ctx.load_verify_locations(cert)
        for c in (self._ctx, self.client_ctx):
            c.minimum_version = ssl.TLSVersion.TLSv1_3
        self._sock = socket.create_server(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        self.connections = 0
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                raw, _ = self._sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(raw,), daemon=True).start()

    def _serve(self, raw):
        try:
            raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            with self._ctx.wrap_socket(raw, server_side=True) as s, s.makefile("rb") as f:
                self.connections += 1
                for line in f:
                    s.sendall(json.dumps(self.handler(json.loads(line))).encode() + b"\n")
        except (OSError, ValueError):
            pass                     # the peer went away or sent rubbish

    def close(self):
        self._sock.close()


class SecureClient:
    def __init__(self, server: SecureServer, port: int = None):
        raw = socket.create_connection(("127.0.0.1", port or server.port), timeout=10)
        raw.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self._s = server.client_ctx.wrap_socket(raw, server_hostname="localhost")
        self.version = self._s.version()
        self._f = self._s.makefile("rb")

    def send(self, msg: dict) -> dict:
        self._s.sendall(json.dumps(msg).encode() + b"\n")
        line = self._f.readline()
        if not line:
            raise ConnectionError("server closed the connection")
        return json.loads(line)

    def close(self):
        self._f.close()
        self._s.close()
