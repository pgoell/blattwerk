"""The chat assistant's runs, with a model that is a script: the real tools, on a real port."""

import asyncio
import json
import re

import httpx
from assistant_kit import TEXT, added, ask, one, scripted, version_of
from pydantic_ai.messages import ModelResponse, ToolReturnPart
from pydantic_ai.models.function import DeltaThinkingPart, DeltaToolCall, FunctionModel
from ui import sheet, user

from blattwerk import assistant, assistant_agent, assistant_diff, db


def test_no_assistant_without_the_switch(server, monkeypatch):
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: scripted()[0])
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
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: model)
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
    assert set(tools) == {*assistant_agent.KEPT, "read_doc"}
    assert all(
        "sheet_id" not in t.parameters_json_schema.get("properties", {}) for t in tools.values()
    )
    # Nor the sheet's whole schema, which three of the MCP's tools carry: 690 000 characters,
    # read again at every call, were most of what a request cost (some 285 000 tokens).
    assert sum(len(json.dumps(t.parameters_json_schema)) for t in tools.values()) < 6_000
    # Each tool is said in three short sentences at most: what it does, when to use it, when not.
    for name, tool in tools.items():
        said = (tool.description or "").split("\n\n")[0]
        assert 2 <= len(re.findall(r"[.](?: |$)", said, re.M)) <= 3, (name, said)
        assert len(said) < 220, (name, said)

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
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: model)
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
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: scripted()[0])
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
    changed = assistant_diff.changes(base, draft)
    assert changed == {"b": "changed", "d": "added", "c": "removed", "sheet": "changed"}
    assert assistant_diff.changes(base, base) == {}
    moved = {"pages": [{"blocks": [block("a"), block("b")]}, {"blocks": [block("c")]}], "grid": 0}
    assert assistant_diff.changes(base, moved) == {"c": "changed", "sheet": "changed"}

    named = [
        assistant_agent.Group(name="Eins", blocks=["b", "a", "b"]),
        assistant_agent.Group(name="Zwei", blocks=["b", "d", "gibt-es-nicht"]),
        assistant_agent.Group(name="Leer", blocks=["a"]),
    ]
    assert assistant_diff.grouped(named, changed) == [
        {"name": "Eins", "blocks": ["b"]},
        {"name": "Zwei", "blocks": ["d"]},
        {"name": "Weitere Änderung", "blocks": ["c", "sheet"]},
    ]


def test_stopp_ends_a_run_at_work_and_frees_the_sheet(server, teacher, monkeypatch):
    async def stream(messages, info):
        if sum(isinstance(m, ModelResponse) for m in messages) == 0:
            yield {0: DeltaToolCall(name="get_sheet", json_args="{}", tool_call_id="c1")}
        else:
            await asyncio.sleep(60)
            yield {0: DeltaToolCall(name="get_sheet", json_args="{}", tool_call_id="c2")}

    monkeypatch.setattr(
        assistant_agent, "model", lambda *paid: FunctionModel(stream_function=stream)
    )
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
        assistant_agent,
        "model",
        lambda *paid: scripted(("answer", {"text": "Da.", "groups": []}))[0],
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

    monkeypatch.setattr(
        assistant_agent, "model", lambda *paid: FunctionModel(stream_function=stream)
    )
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
    assert read["window"] == assistant.window(read["model"]) == 1_000_000
    assert read["used"] > 0
    assert set(read["parts"]) == {"guide", "tools", "asks", "results", "answers"}
    # The guide and the tools are most of a first call.
    assert read["parts"]["guide"] + read["parts"]["tools"] > read["used"] * 0.8
    assert abs(sum(read["parts"].values()) - read["used"]) <= len(read["parts"])


def test_traces_go_out_only_where_a_collector_is_named_and_carry_no_content(monkeypatch):
    assistant_agent.traced.cache_clear()
    monkeypatch.delenv("BLATTWERK_OTLP_TRACES", raising=False)
    assert assistant_agent.traced() == []
    assistant_agent.traced.cache_clear()
    monkeypatch.setenv("BLATTWERK_OTLP_TRACES", "http://127.0.0.1:9/v1/traces")
    (made,) = assistant_agent.traced()
    assert made.settings.include_content is False
    assistant_agent.traced.cache_clear()


def test_the_window_is_the_models_own():
    assert assistant.window("claude-opus-5-5") == 1_000_000
    assert assistant.window("anthropic/claude-sonnet-5.5") == 1_000_000
    assert assistant.window("claude-haiku-4-5") == 200_000
    assert assistant.window("anthropic/claude-haiku-4.5") == 200_000
    # A model of another maker: nothing here knows its window, and the ring shows none.
    assert assistant.window("mistralai/mistral-large") == 0
