"""The chat assistant's routes, with a model that is a script: the real tools, on a real port."""

import asyncio
import json

import httpx
import pytest
from pydantic_ai.messages import ModelResponse, ToolReturnPart
from pydantic_ai.models.function import DeltaThinkingPart, DeltaToolCall, FunctionModel
from ui import sheet, user

from blattwerk import assistant, db

TEXT = {"type": "text", "page": 1, "x": 20, "y": 40, "props": {"text": "Hallo"}}


def scripted(*turns):
    """A model that makes one call a turn. A turn is a tool's name and its arguments, or a
    function of the tool results so far that gives the two. The last turn is the answer."""
    seen = []

    async def stream(messages, info):
        seen.append((messages, info))
        results = [
            part
            for message in messages
            for part in message.parts
            if isinstance(part, ToolReturnPart)
        ]
        turn = turns[sum(isinstance(m, ModelResponse) for m in messages)]
        name, args = turn(results) if callable(turn) else turn
        if name == "answer":
            name = info.output_tools[0].name
        yield {
            0: DeltaToolCall(name=name, json_args=json.dumps(args), tool_call_id=f"c{len(seen)}")
        }

    return FunctionModel(stream_function=stream), seen


def version_of(results):
    return json.loads(results[0].model_response_str())["version"]


def added(results):
    """The id the tool gave the block that the turn before added."""
    return json.loads(results[-1].model_response_str())["block"]["id"]


@pytest.fixture
def teacher():
    client = user()
    con = db.open_db()
    con.execute(
        "UPDATE users SET assistant = 1 WHERE id = ?", (client.get("/api/me").json()["id"],)
    )
    con.close()
    return client


def ask(server, client, sheet_id, text, version, thread=None):
    """One message to the assistant on the real port. Gives the status and the events."""
    body = {"text": text, "version": version, **({"thread_id": thread} if thread else {})}
    cookie = {"cookie": f"session={client.cookies['session']}"}
    with httpx.stream(
        "POST", f"{server}/api/sheets/{sheet_id}/chat", json=body, headers=cookie, timeout=60
    ) as answer:
        lines = [line[6:] for line in answer.iter_lines() if line.startswith("data: ")]
        return answer.status_code, [json.loads(line) for line in lines]


def one(events, kind):
    (found,) = [event for event in events if event["type"] == kind]
    return found


def test_no_assistant_without_the_switch(server, monkeypatch):
    monkeypatch.setattr(assistant, "model", lambda *paid: scripted()[0])
    client = user()
    made = sheet(client, [])
    status, _ = ask(server, client, made["id"], "Hallo", made["version"])
    assert status == 404
    assert client.get(f"/api/sheets/{made['id']}/chats").status_code == 404


def test_no_assistant_without_a_key(server, teacher, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    made = sheet(teacher, [])
    status, _ = ask(server, teacher, made["id"], "Hallo", made["version"])
    assert status == 503


def test_an_edit_is_a_preview_and_the_sheet_stays(server, teacher, monkeypatch):
    model, seen = scripted(
        ("get_sheet", {}),
        lambda results: ("add_block", {**TEXT, "version": version_of(results)}),
        lambda results: (
            "answer",
            {
                "text": "Ein Text ist dazugekommen.",
                "groups": [{"name": "Neuer Text", "blocks": [added(results)]}],
            },
        ),
    )
    monkeypatch.setattr(assistant, "model", lambda *paid: model)
    made = sheet(teacher, [])

    status, events = ask(server, teacher, made["id"], "Schreib Hallo aufs Blatt.", made["version"])
    assert status == 200, events
    assert events[0]["type"] == "run"
    assert one(events, "done")["state"] == "preview"
    assert [e["tool"] for e in events if e["type"] == "step" and e["state"] == "start"] == [
        "get_sheet",
        "add_block",
    ]
    assert one(events, "answer")["text"] == "Ein Text ist dazugekommen."
    shown = one(events, "preview")
    (block,) = shown["doc"]["pages"][0]["blocks"]
    assert block["props"]["text"] == "Hallo"
    assert shown["changes"] == {block["id"]: "added"}
    assert shown["groups"] == [{"name": "Neuer Text", "blocks": [block["id"]]}]
    assert shown["version"] == made["version"]

    # The model saw no sheet_id in any tool, and only the tools that work on one sheet.
    tools = {tool.name: tool for tool in seen[0][1].function_tools}
    assert set(tools) == {*assistant.KEPT, "read_doc"}
    assert all(
        "sheet_id" not in t.parameters_json_schema.get("properties", {}) for t in tools.values()
    )

    # The sheet is as it was, and the copy is in no list.
    stored = teacher.get(f"/api/sheets/{made['id']}").json()
    assert stored["version"] == made["version"]
    assert stored["doc"]["pages"][0]["blocks"] == []
    assert [s["id"] for s in teacher.get("/api/sheets").json()] == [made["id"]]

    # A reload finds the preview again, and a second message waits for the yes or no.
    chats = teacher.get(f"/api/sheets/{made['id']}/chats").json()
    assert chats["preview"]["run"] == shown["run"]
    assert chats["preview"]["changes"] == shown["changes"]
    assert [t["title"] for t in chats["threads"]] == ["Schreib Hallo aufs Blatt."]
    assert ask(server, teacher, made["id"], "Noch etwas", made["version"])[0] == 409

    closed = teacher.post(f"/api/chat/runs/{shown['run']}/close", json={"taken": [block["id"]]})
    assert closed.json() == {"id": shown["run"], "state": "accepted", "taken": [block["id"]]}
    assert (
        teacher.post(f"/api/chat/runs/{shown['run']}/close", json={"taken": []}).status_code == 409
    )
    con = db.open_db()
    assert con.execute("SELECT count(*) FROM sheets").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM chat_drafts").fetchone()[0] == 0
    con.close()
    (run,) = teacher.get(f"/api/chats/{chats['threads'][0]['id']}").json()["runs"]
    assert run["state"] == "accepted"
    assert [step["tool"] for step in run["steps"]] == ["get_sheet", "add_block"]


def test_a_question_changes_nothing_and_keeps_no_copy(server, teacher, monkeypatch):
    model, seen = scripted(
        ("read_doc", {"path": "teacher-does.md"}),
        ("answer", {"text": "Klick auf den Pfeil neben Herunterladen.", "groups": []}),
        ("answer", {"text": "Gern.", "groups": []}),
    )
    monkeypatch.setattr(assistant, "model", lambda *paid: model)
    made = sheet(teacher, [])
    status, events = ask(
        server, teacher, made["id"], "Wie drucke ich die Lösungen?", made["version"]
    )
    assert status == 200
    assert one(events, "done")["state"] == "answered"
    assert not [e for e in events if e["type"] == "preview"]
    assert teacher.get(f"/api/sheets/{made['id']}/chats").json()["preview"] is None
    con = db.open_db()
    assert con.execute("SELECT count(*) FROM sheets").fetchone()[0] == 1
    con.close()
    # The page of the guide came back to the model.
    (page,) = [p for m in seen[1][0] for p in m.parts if isinstance(p, ToolReturnPart)]
    assert "Herunterladen" in page.model_response_str()

    # The next message of the same chat brings what was said before.
    thread = one(events, "run")["thread"]
    status, events = ask(server, teacher, made["id"], "Danke", made["version"], thread)
    assert status == 200
    assert one(events, "run")["thread"] == thread
    said = [p.content for m in seen[-1][0] for p in m.parts if p.part_kind == "user-prompt"]
    assert said == ["Wie drucke ich die Lösungen?", "Danke"]
    assert len(teacher.get(f"/api/chats/{thread}").json()["runs"]) == 2


def test_an_unsaved_sheet_is_refused(server, teacher, monkeypatch):
    monkeypatch.setattr(assistant, "model", lambda *paid: scripted()[0])
    made = sheet(teacher, [])
    status, _ = ask(server, teacher, made["id"], "Hallo", made["version"] + 1)
    assert status == 409


def test_the_runs_key_opens_only_its_copy(server, teacher, monkeypatch):
    """What a tool could reach with the key, were the model to steer it elsewhere."""
    made = sheet(teacher, [])
    other = sheet(teacher, [])
    con = db.open_db()
    run = con.execute(
        "INSERT INTO chat_threads (user_id, sheet_id, title) VALUES (?, ?, 'x') RETURNING id",
        (made["user_id"], made["id"]),
    ).fetchone()["id"]
    run = con.execute(
        "INSERT INTO chat_runs (thread_id, user_id, sheet_id, ask, base, base_version, token)"
        " VALUES (?, ?, ?, 'x', '{}', 1, ?) RETURNING id",
        (run, made["user_id"], made["id"], assistant.digest("ba_1_geheim")),
    ).fetchone()["id"]
    assert run == 1
    con.execute("INSERT INTO chat_drafts (sheet_id, run_id) VALUES (?, ?)", (other["id"], run))
    key = {"authorization": "Bearer ba_1_geheim"}
    get = lambda path: httpx.get(f"{server}/api{path}", headers=key).status_code  # noqa: E731
    assert get(f"/sheets/{other['id']}") == 200
    assert get(f"/sheets/{made['id']}") == 403
    assert get("/sheets") == 403
    assert get("/me") == 401
    assert httpx.delete(f"{server}/api/sheets/{other['id']}", headers=key).status_code == 403
    assert httpx.post(f"{server}/mcp", headers=key).status_code == 401
    # Once the run is over, the key is good for nothing.
    con.execute("UPDATE chat_runs SET state = 'preview'")
    con.close()
    assert get(f"/sheets/{other['id']}") == 401


def test_changes_and_groups():
    block = lambda name, text="a": {"id": name, "type": "text", "props": {"text": text}}  # noqa: E731
    base = {"pages": [{"blocks": [block("a"), block("b"), block("c")]}], "grid": 0}
    draft = {
        "pages": [{"blocks": [block("a"), block("b", "neu")]}, {"blocks": [block("d")]}],
        "grid": 0,
    }
    changed = assistant.changes(base, draft)
    assert changed == {"b": "changed", "d": "added", "c": "removed", "sheet": "changed"}
    assert assistant.changes(base, base) == {}
    moved = {"pages": [{"blocks": [block("a"), block("b")]}, {"blocks": [block("c")]}], "grid": 0}
    assert assistant.changes(base, moved) == {"c": "changed", "sheet": "changed"}

    named = [
        assistant.Group(name="Eins", blocks=["b", "a", "b"]),
        assistant.Group(name="Zwei", blocks=["b", "d", "gibt-es-nicht"]),
        assistant.Group(name="Leer", blocks=["a"]),
    ]
    assert assistant.grouped(named, changed) == [
        {"name": "Eins", "blocks": ["b"]},
        {"name": "Zwei", "blocks": ["d"]},
        {"name": "Weitere Änderung", "blocks": ["c", "sheet"]},
    ]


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
    monkeypatch.setattr(assistant, "model", lambda key, *more: paid.append(key) or model)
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
    monkeypatch.setattr(assistant, "model", lambda *paid: model)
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
        "known": list(assistant.MODELS),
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
    monkeypatch.setattr(assistant, "model", lambda key, provider, name: asked.append(name) or model)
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
        return dict(assistant.settings(*what))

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
    monkeypatch.setattr(assistant, "model", lambda *paid: asked.append(paid) or model)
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
        assistant, "model", lambda *paid: scripted(("answer", {"text": "Hallo.", "groups": []}))[0]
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


def test_stopp_ends_a_run_at_work_and_frees_the_sheet(server, teacher, monkeypatch):
    async def stream(messages, info):
        if sum(isinstance(m, ModelResponse) for m in messages) == 0:
            yield {0: DeltaToolCall(name="get_sheet", json_args="{}", tool_call_id="c1")}
        else:
            await asyncio.sleep(60)
            yield {0: DeltaToolCall(name="get_sheet", json_args="{}", tool_call_id="c2")}

    monkeypatch.setattr(assistant, "model", lambda *paid: FunctionModel(stream_function=stream))
    made = sheet(teacher, [])
    cookie = {"cookie": f"session={teacher.cookies['session']}"}
    body = {"text": "Mach etwas Langes.", "version": made["version"]}
    events = []
    with httpx.stream(
        "POST", f"{server}/api/sheets/{made['id']}/chat", json=body, headers=cookie, timeout=30
    ) as answer:
        for line in answer.iter_lines():
            if not line.startswith("data: "):
                continue
            events.append(json.loads(line[6:]))
            # The first tool is done and the model is asked again: now she presses Stopp.
            if events[-1] == {"type": "step", "id": "c1", "state": "done"}:
                run = events[0]["run"]
                assert teacher.post(f"/api/chat/runs/{run}/stop").status_code == 200
    assert events[-1] == {"type": "done", "state": "stopped"}
    con = db.open_db()
    assert con.execute("SELECT state FROM chat_runs").fetchone()["state"] == "stopped"
    assert con.execute("SELECT count(*) AS n FROM chat_drafts").fetchone()["n"] == 0
    con.close()
    assert assistant.LIVE == {}
    monkeypatch.setattr(
        assistant, "model", lambda *paid: scripted(("answer", {"text": "Da.", "groups": []}))[0]
    )
    assert ask(server, teacher, made["id"], "Hallo", made["version"])[0] == 200


def test_what_the_model_thought_is_a_step_and_an_admin_reads_the_meter(
    server, teacher, monkeypatch
):
    async def stream(messages, info):
        yield {0: DeltaThinkingPart(content="Sie will ")}
        yield {0: DeltaThinkingPart(content="nur einen Gruß.")}
        args = json.dumps({"text": "Hallo.", "groups": []})
        yield {1: DeltaToolCall(name=info.output_tools[0].name, json_args=args, tool_call_id="c1")}

    monkeypatch.setattr(assistant, "model", lambda *paid: FunctionModel(stream_function=stream))
    made = sheet(teacher, [])
    status, events = ask(server, teacher, made["id"], "Hallo", made["version"])
    assert status == 200
    thought = [e for e in events if e["type"] == "think"]
    assert "".join(e["text"] for e in thought) == "Sie will nur einen Gruß."
    assert len({e["id"] for e in thought}) == 1
    thread = one(events, "run")["thread"]
    (run,) = teacher.get(f"/api/chats/{thread}").json()["runs"]
    assert run["steps"] == [{"id": thought[0]["id"], "think": "Sie will nur einen Gruß."}]

    # The meter is an admin's: a teacher gets none, an admin one of her own chats only.
    assert teacher.get(f"/api/chats/{thread}/meter").status_code == 404
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1")
    con.close()
    read = teacher.get(f"/api/chats/{thread}/meter").json()
    assert read["runs"] == 1
    assert read["window"] == assistant.WINDOW
    assert read["used"] > 0
    assert set(read["parts"]) == {"guide", "tools", "asks", "results", "answers"}
    # The guide and the tools are most of a first call.
    assert read["parts"]["guide"] + read["parts"]["tools"] > read["used"] * 0.8
    assert abs(sum(read["parts"].values()) - read["used"]) <= len(read["parts"])


def test_traces_go_out_only_where_a_collector_is_named_and_carry_no_content(monkeypatch):
    assistant.traced.cache_clear()
    monkeypatch.delenv("BLATTWERK_OTLP_TRACES", raising=False)
    assert assistant.traced() == []
    assistant.traced.cache_clear()
    monkeypatch.setenv("BLATTWERK_OTLP_TRACES", "http://127.0.0.1:9/v1/traces")
    (made,) = assistant.traced()
    assert made.settings.include_content is False
    assistant.traced.cache_clear()
