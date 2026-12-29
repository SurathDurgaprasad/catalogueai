import socket

_REAL_CREATE = socket.create_connection
_REAL_CONNECT = socket.socket.connect

import pytest

from catalogueai.sample import generate_sample


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Tests must never make real network calls."""

    def guard(*args, **kwargs):
        raise RuntimeError("Network access attempted during tests")

    monkeypatch.setattr(socket, "create_connection", guard)
    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("USE_SERVER_KEY", raising=False)
    monkeypatch.delenv("CATALOGUEAI_PUBLIC_DEMO", raising=False)


@pytest.fixture
def loopback_only(no_network, monkeypatch):
    """Allow connections to a test server on 127.0.0.1 only; every other address stays blocked."""
    def create(addr, *a, **k):
        if addr[0] not in ("127.0.0.1", "localhost"):
            raise RuntimeError("Network access attempted during tests")
        return _REAL_CREATE(addr, *a, **k)

    def connect(self, addr):
        if isinstance(addr, tuple) and addr[0] not in ("127.0.0.1", "localhost"):
            raise RuntimeError("Network access attempted during tests")
        return _REAL_CONNECT(self, addr)

    monkeypatch.setattr(socket, "create_connection", create)
    monkeypatch.setattr(socket.socket, "connect", connect)


@pytest.fixture
def sample(tmp_path):
    """A clean sample sheet + photos folder."""
    xlsx, photos = generate_sample(tmp_path / "input")
    return xlsx, photos


@pytest.fixture
def products(sample):
    from catalogueai.loader import load_rows, to_products

    xlsx, _ = sample
    return to_products(load_rows(xlsx))
