"""Keys set on the pages alone: the server's own secret, and Blattomat's key from the admin page."""

import stat

from assistant_kit import ask, one, scripted
from ui import sheet, user

from blattwerk import assistant_agent, db

OWN = "sk-ant-api03-" + "a" * 40 + "WXYZ"
HOUSE = "sk-ant-api03-" + "b" * 40 + "HAUS"
ROUTED = "sk-or-v1-" + "c" * 40 + "ROUT"


def admin_of():
    admin = user()
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1 WHERE id = ?", (admin.get("/api/me").json()["id"],))
    con.close()
    return admin


def payer(monkeypatch):
    """The keys that paid the runs from here on, in order."""
    paid = []
    model, _ = scripted(*[("answer", {"text": "Hallo.", "groups": []})] * 4)
    monkeypatch.setattr(assistant_agent, "model", lambda key, *more: paid.append(key) or model)
    return paid


def test_a_server_that_names_no_secret_makes_one_and_keeps_it(server, teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BLATTWERK_KEYS_SECRET", raising=False)
    kept = db.DATA_DIR / "keys.secret"
    assert not kept.exists()
    assert teacher.put("/api/assistant/key", json={"key": OWN}).status_code == 200
    # Only the server's user reads it, and it is no key of anyone.
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600
    made = kept.read_text()
    assert len(made) >= 32
    assert OWN not in made

    # The same secret opens the key again, on this request and on every later one.
    paid = payer(monkeypatch)
    sheet_ = sheet(teacher, [])
    status, events = ask(server, teacher, sheet_["id"], "Hallo", sheet_["version"])
    assert status == 200, events
    assert paid == [OWN]
    assert kept.read_text() == made
    assert [file.name for file in db.DATA_DIR.glob("keys.secret*")] == ["keys.secret"]
    # A secret the server names later wins: what was stored under the made one is as good as
    # none, for a run and on the page.
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    assert ask(server, teacher, sheet_["id"], "Hallo", sheet_["version"])[0] == 503
    assert teacher.get("/api/assistant/key").json()["own"] is False


def test_an_empty_secret_file_stores_no_key(teacher, monkeypatch):
    # Left by a crash, or put there by hand: its secret would be one that anyone can guess.
    monkeypatch.delenv("BLATTWERK_KEYS_SECRET", raising=False)
    (db.DATA_DIR / "keys.secret").write_text("")
    assert teacher.put("/api/assistant/key", json={"key": OWN}).status_code == 503
    con = db.open_db()
    assert con.execute("SELECT count(*) AS n FROM assistant_keys").fetchone()["n"] == 0
    con.close()


def test_blattomats_key_under_an_earlier_secret_counts_for_no_page(teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    admin = admin_of()
    assert admin.put("/api/admin/assistant/key", json={"key": HOUSE}).status_code == 200
    assert teacher.get("/api/assistant/key").json()["server"] is True
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-anderes-langes-geheimnis")
    assert teacher.get("/api/assistant/key").json()["server"] is False
    shown = admin.get("/api/admin/assistant/key").json()
    assert (shown["own"], shown["hint"]) == (False, "")


def test_an_admin_sets_blattomats_key_on_the_page(server, teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BLATTWERK_KEYS_SECRET", raising=False)
    admin = admin_of()
    path = "/api/admin/assistant/key"
    # Not for a teacher, and not for nobody.
    assert teacher.get(path).status_code == 404
    assert teacher.put(path, json={"key": HOUSE}).status_code == 404
    assert teacher.delete(path).status_code == 404
    assert admin.get(path).json() == {
        "own": False,
        "provider": "",
        "hint": "",
        "since": None,
        "server": False,
        "named": False,
    }
    made = sheet(teacher, [])
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 503

    put = admin.put(path, json={"key": HOUSE})
    assert put.status_code == 200
    assert put.json()["own"] is True
    assert put.json()["hint"] == "HAUS"
    assert put.json()["server"] is True
    assert HOUSE not in put.text
    con = db.open_db()
    assert HOUSE not in con.execute("SELECT secret FROM assistant_house_key").fetchone()["secret"]
    con.close()

    # A teacher without a key of her own runs on it, and it is not hers.
    paid = payer(monkeypatch)
    assert teacher.get("/api/assistant/key").json()["server"] is True
    assert teacher.get("/api/assistant/key").json()["own"] is False
    status, events = ask(server, teacher, made["id"], "Hallo", made["version"])
    assert status == 200, events
    assert one(events, "done")["state"] == "answered"
    assert teacher.get("/api/assistant/usage").json()["month"]["own_key"] == 0
    # Her own key goes before it, and the stored one before the one the server names.
    assert teacher.put("/api/assistant/key", json={"key": OWN}).status_code == 200
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200
    assert teacher.delete("/api/assistant/key").status_code == 200
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-server")
    assert admin.get(path).json()["named"] is True
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200
    # A key of OpenRouter replaces it, and says whose it is.
    assert admin.put(path, json={"key": ROUTED}).json()["provider"] == "openrouter"
    # Removed, the server's named key pays again.
    assert admin.delete(path).json()["own"] is False
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200
    assert paid == [HOUSE, OWN, HOUSE, "sk-ant-server"]
