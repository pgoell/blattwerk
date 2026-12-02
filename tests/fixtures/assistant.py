"""A teacher who may use the chat assistant, on a server that has a key for it."""

import pytest
from ui import user

from blattwerk import db


@pytest.fixture
def teacher(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    client = user()
    con = db.open_db()
    con.execute(
        "UPDATE users SET assistant = 1, assistant_agreed = CURRENT_TIMESTAMP WHERE id = ?",
        (client.get("/api/me").json()["id"],),
    )
    con.close()
    return client
