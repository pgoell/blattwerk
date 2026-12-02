"""What an account brings to the chat assistant: its key, its model and effort, its budget, its use."""

from assistant_kit import ask, one, scripted
from ui import sheet, user

from blattwerk import assistant_account, assistant_agent, db

OWN = "sk-ant-api03-" + "a" * 40 + "WXYZ"


def test_an_account_brings_its_own_key(server, teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    # No secret on the server: no key is stored.
    monkeypatch.delenv("BLATTWERK_KEYS_SECRET", raising=False)
    assert teacher.put("/api/assistant/key", json={"key": OWN}).status_code == 503
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    assert teacher.get("/api/assistant/key").json() == {
        "own": False,
        "provider": "",
        "hint": "",
        "since": None,
        "server": False,
    }
    for bad in ("", "sk-ant-kurz", "geheim" * 10, OWN + " "):
        assert teacher.put("/api/assistant/key", json={"key": bad}).status_code == 422
    put = teacher.put("/api/assistant/key", json={"key": OWN})
    assert put.status_code == 200
    assert put.json()["own"] is True
    assert put.json()["hint"] == "WXYZ"
    # Only the last four characters ever come back, and the database holds no plain key.
    assert OWN not in put.text
    assert OWN not in teacher.get("/api/assistant/key").text
    con = db.open_db()
    assert OWN not in con.execute("SELECT secret FROM assistant_keys").fetchone()["secret"]
    con.close()

    # The run is paid with the account's key, and says so.
    paid = []
    model, _ = scripted(("answer", {"text": "Hallo.", "groups": []}))
    monkeypatch.setattr(assistant_agent, "model", lambda key, *more: paid.append(key) or model)
    made = sheet(teacher, [])
    status, events = ask(server, teacher, made["id"], "Hallo", made["version"])
    assert status == 200
    assert one(events, "done")["state"] == "answered"
    assert paid == [OWN]
    used = teacher.get("/api/assistant/usage").json()
    assert used["month"]["runs"] == 1
    assert used["month"]["own_key"] == 1
    assert used["month"]["requests"] == 1
    assert used["all"]["output_tokens"] > 0
    assert [day["runs"] for day in used["days"]] == [1]

    # Without it the account has no key at all, and the chat says so.
    assert teacher.delete("/api/assistant/key").json()["own"] is False
    status, _ = ask(server, teacher, made["id"], "Hallo", made["version"])
    assert status == 503
    # With the server's key the account runs on that one.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-server")
    assert teacher.get("/api/assistant/key").json()["server"] is True
    status, _ = ask(server, teacher, made["id"], "Hallo", made["version"])
    assert status == 200
    assert paid == [OWN, "sk-ant-server"]
    assert teacher.get("/api/assistant/usage").json()["all"]["own_key"] == 1


def test_a_key_stored_under_another_secret_is_as_good_as_none(teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    assert teacher.put("/api/assistant/key", json={"key": OWN}).status_code == 200
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-anderes-langes-geheimnis")
    made = sheet(teacher, [])
    body = {"text": "Hallo", "version": made["version"]}
    assert teacher.post(f"/api/sheets/{made['id']}/chat", json=body).status_code == 503


def test_an_admin_sets_keys_and_sees_everyones_use(server, teacher, monkeypatch):
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    admin = user()
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1 WHERE id = ?", (admin.get("/api/me").json()["id"],))
    con.close()
    me = teacher.get("/api/me").json()
    other = user()

    # The key and the numbers are not there for an account without the switch, nor is the
    # admin's view for a teacher.
    assert other.get("/api/assistant/key").status_code == 404
    assert other.get("/api/assistant/usage").status_code == 404
    assert teacher.get("/api/admin/assistant/usage").status_code == 404
    path = f"/api/admin/users/{me['id']}/assistant-key"
    assert teacher.put(path, json={"key": OWN}).status_code == 404
    assert admin.put("/api/admin/users/99/assistant-key", json={"key": OWN}).status_code == 404

    assert admin.put(path, json={"key": OWN}).json()["hint"] == "WXYZ"
    assert teacher.get("/api/assistant/key").json()["own"] is True

    model, _ = scripted(("answer", {"text": "Hallo.", "groups": []}))
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: model)
    made = sheet(teacher, [])
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200

    seen = admin.get("/api/admin/assistant/usage").json()
    assert seen["month"]["runs"] == 1
    (account,) = seen["accounts"]
    assert account["email"] == me["email"]
    assert account["own"] is True
    assert account["hint"] == "WXYZ"
    assert account["month"]["runs"] == 1
    assert OWN not in admin.get("/api/admin/assistant/usage").text

    assert admin.delete(path).json()["own"] is False
    assert teacher.get("/api/assistant/key").json()["own"] is False


def test_the_admin_sets_the_model_and_an_account_chooses_from_the_list(
    server, teacher, monkeypatch
):
    monkeypatch.setenv("BLATTWERK_ASSISTANT_MODEL", "claude-sonnet-5-5")
    admin = user()
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1 WHERE id = ?", (admin.get("/api/me").json()["id"],))
    con.close()
    path = "/api/admin/assistant/settings"
    assert teacher.get(path).status_code == 404
    assert teacher.put(path, json={}).status_code == 404

    # Nothing set: the server's model, and effort and thinking left to the model.
    assert admin.get(path).json() == {
        "model": "",
        "effort": "",
        "thinking": "",
        "models": [],
        "budget": 0.0,
        "router_model": "",
        "known": list(assistant_account.MODELS),
        "server": "claude-sonnet-5-5",
        "router_server": "",
    }
    now = {"provider": "anthropic", "model": "claude-sonnet-5-5", "effort": "", "thinking": ""}
    assert teacher.get("/api/assistant/settings").json() == {
        "model": "",
        "effort": "",
        "models": [],
        "now": now,
    }
    # No list yet, so an account has no model to choose.
    choice = {"model": "claude-haiku-5-5", "effort": "low"}
    assert teacher.put("/api/assistant/settings", json=choice).status_code == 422
    for bad in ({"effort": "riesig"}, {"model": "gpt-9"}, {"thinking": "viel"}, {"models": ["x"]}):
        assert admin.put(path, json=bad).status_code == 422

    body = {
        "model": "claude-opus-5-5",
        "effort": "medium",
        "thinking": "low",
        "models": ["claude-opus-5-5", "claude-haiku-5-5", "claude-haiku-5-5"],
    }
    assert admin.put(path, json=body).json()["models"] == ["claude-opus-5-5", "claude-haiku-5-5"]
    assert teacher.get("/api/assistant/settings").json()["now"] == {
        "provider": "anthropic",
        "model": "claude-opus-5-5",
        "effort": "medium",
        "thinking": "low",
    }
    assert teacher.put("/api/assistant/settings", json=choice).json()["now"] == {
        "provider": "anthropic",
        "model": "claude-haiku-5-5",
        "effort": "low",
        "thinking": "low",
    }

    # A run asks the chosen model, with the chosen effort, and keeps both.
    asked = []
    model, seen = scripted(("answer", {"text": "Hallo.", "groups": []}))
    monkeypatch.setattr(
        assistant_agent, "model", lambda key, provider, name: asked.append(name) or model
    )
    made = sheet(teacher, [])
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200
    assert asked == ["claude-haiku-5-5"]
    sent = seen[0][1].model_settings
    assert sent["anthropic_effort"] == "low"
    assert sent["anthropic_cache_tool_definitions"] == "1h"
    con = db.open_db()
    run = con.execute("SELECT model, effort FROM chat_runs").fetchone()
    con.close()
    assert dict(run) == {"model": "claude-haiku-5-5", "effort": "low"}

    # A model the admin takes off the list is no account's choice any more.
    assert admin.put(path, json={**body, "models": ["claude-opus-5-5"]}).status_code == 200
    assert teacher.get("/api/assistant/settings").json()["now"]["model"] == "claude-opus-5-5"


def test_settings_for_each_provider():
    def made(*what):
        return dict(assistant_agent.settings(*what))

    plain = made("anthropic", "", "")
    assert plain == {
        "anthropic_cache_tool_definitions": "1h",
        "anthropic_cache_instructions": "1h",
        "anthropic_cache": True,
    }
    hard = made("anthropic", "high", "low")
    assert hard["anthropic_effort"] == "high"
    assert hard["thinking"] == "low"
    assert hard["anthropic_thinking_display"] == "summarized"
    assert made("anthropic", "", "off")["thinking"] is False
    routed = made("openrouter", "", "")
    assert routed["openrouter_cache_tool_definitions"] == "1h"
    assert routed["openrouter_usage"] == {"include": True}
    assert "thinking" not in routed
    # OpenRouter has one dial: the effort is the thinking, unless thinking is named.
    assert made("openrouter", "high", "")["thinking"] == "high"
    assert made("openrouter", "high", "low")["thinking"] == "low"
    assert made("openrouter", "high", "off")["thinking"] is False


ROUTED = "sk-or-v1-" + "b" * 40 + "QRST"


def test_a_key_of_openrouter_runs_a_model_of_openrouter(server, teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BLATTWERK_ASSISTANT_OPENROUTER_MODEL", raising=False)
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    admin = user()
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1 WHERE id = ?", (admin.get("/api/me").json()["id"],))
    con.close()
    put = teacher.put("/api/assistant/key", json={"key": ROUTED}).json()
    assert put["provider"] == "openrouter"
    assert put["hint"] == "QRST"

    asked = []
    model, seen = scripted(("answer", {"text": "Hallo.", "groups": []}))
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: asked.append(paid) or model)
    made = sheet(teacher, [])
    # No model of OpenRouter is set anywhere: the chat says so, and asks nobody.
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 503
    assert asked == []

    listed = ["claude-haiku-5-5", "google/gemini-3-pro", "anthropic/claude-sonnet-4.5"]
    body = {
        "model": "claude-opus-5-5",
        "router_model": "anthropic/claude-sonnet-4.5",
        "models": listed,
    }
    assert admin.put("/api/admin/assistant/settings", json=body).status_code == 200
    mine = teacher.get("/api/assistant/settings").json()
    # Only what the account's key can pay is on its list.
    assert mine["models"] == ["google/gemini-3-pro", "anthropic/claude-sonnet-4.5"]
    assert mine["now"]["model"] == "anthropic/claude-sonnet-4.5"
    refused = teacher.put("/api/assistant/settings", json={"model": "claude-haiku-5-5"})
    assert refused.status_code == 422
    chose = teacher.put("/api/assistant/settings", json={"model": "google/gemini-3-pro"})
    assert chose.json()["now"]["model"] == "google/gemini-3-pro"

    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200
    assert asked == [(ROUTED, "openrouter", "google/gemini-3-pro")]
    assert seen[0][1].model_settings["openrouter_cache_instructions"] == "1h"
    con = db.open_db()
    run = con.execute("SELECT provider, model, own_key FROM chat_runs").fetchone()
    con.close()
    assert dict(run) == {"provider": "openrouter", "model": "google/gemini-3-pro", "own_key": 1}

    # Back on a key of Anthropic, the choice of an OpenRouter model no longer counts.
    assert teacher.put("/api/assistant/key", json={"key": OWN}).json()["provider"] == "anthropic"
    assert teacher.get("/api/assistant/settings").json()["now"]["model"] == "claude-opus-5-5"


def test_a_budget_ends_the_month_on_the_servers_key_but_not_on_ones_own(
    server, teacher, monkeypatch
):
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    admin = user()
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1 WHERE id = ?", (admin.get("/api/me").json()["id"],))
    con.close()
    monkeypatch.setattr(
        assistant_agent,
        "model",
        lambda *paid: scripted(("answer", {"text": "Hallo.", "groups": []}))[0],
    )
    made = sheet(teacher, [])
    assert admin.put("/api/admin/assistant/settings", json={"budget": 0.5}).json()["budget"] == 0.5
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200
    con = db.open_db()
    con.execute("UPDATE chat_runs SET cost = 0.5")
    con.close()
    assert teacher.get("/api/assistant/usage").json()["budget"] == {"limit": 0.5, "spent": 0.5}
    status, _ = ask(server, teacher, made["id"], "Noch einmal", made["version"])
    assert status == 429
    # Her own key is hers to pay: the budget does not count there.
    teacher.put("/api/assistant/key", json={"key": OWN})
    assert ask(server, teacher, made["id"], "Noch einmal", made["version"])[0] == 200
    con = db.open_db()
    con.execute("UPDATE chat_runs SET cost = 9 WHERE own_key")
    con.close()
    assert teacher.get("/api/assistant/usage").json()["budget"]["spent"] == 0.5
