import ssl

import pytest

from vdp.transport import SecureClient, SecureServer


def test_one_tls13_connection_carries_many_messages():
    s = SecureServer(lambda m: {"echo": m["n"]})
    c = SecureClient(s)
    assert c.version == "TLSv1.3"
    assert [c.send({"n": i})["echo"] for i in range(20)] == list(range(20))
    assert s.connections == 1
    c.close()
    s.close()


def test_impostor_server_refused():
    real, fake = SecureServer(lambda m: m), SecureServer(lambda m: m)
    with pytest.raises(ssl.SSLCertVerificationError):
        SecureClient(real, port=fake.port)
    real.close()
    fake.close()
