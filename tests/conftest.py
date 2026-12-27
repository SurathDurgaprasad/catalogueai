import socket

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
