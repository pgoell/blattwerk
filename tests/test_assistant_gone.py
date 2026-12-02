"""A sheet deleted while the assistant has a copy of it takes the copy along."""

import asyncio
import json

import httpx
from assistant_kit import TEXT, added, ask, one, scripted, version_of
from pydantic_ai.messages import ModelResponse
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from ui import sheet, user

from blattwerk import assistant, assistant_agent, db


def left():
    con = db.open_db()
    try:
        return [
            con.execute(f"SELECT count(*) AS n FROM {table}").fetchone()["n"]
            for table in ("sheets", "chat_drafts", "chat_runs", "chat_threads")
        ]
    finally:
        con.close()


def test_a_sheet_deleted_under_a_waiting_proposal_leaves_no_copy(server, teacher, monkeypatch):
    model, _ = scripted(
        ("get_sheet", {}),
        lambda results: ("add_block", {**TEXT, "version": version_of(results)}),
        lambda results: (
            "answer",
            {"text": "Da.", "groups": [{"name": "Neu", "blocks": [added(results)]}]},
        ),
    )
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: model)
    made = sheet(teacher, [])
    _, events = ask(server, teacher, made["id"], "Schreib Hallo.", made["version"])
    assert one(events, "done")["state"] == "preview"
    assert left() == [2, 1, 1, 1]

    assert teacher.delete(f"/api/sheets/{made['id']}").status_code == 200
    assert left() == [0, 0, 0, 0]


def test_a_sheet_deleted_under_a_run_at_work_stops_the_run(server, teacher, monkeypatch):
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
            if events[-1] == {"type": "step", "id": "c1", "state": "done"}:
                assert teacher.delete(f"/api/sheets/{made['id']}").status_code == 200
    assert events[-1] == {"type": "done", "state": "stopped"}
    assert left() == [0, 0, 0, 0]
    assert assistant.LIVE == {}


def test_another_teachers_delete_touches_neither_the_proposal_nor_its_copy(
    server, teacher, monkeypatch
):
    model, _ = scripted(
        ("get_sheet", {}),
        lambda results: ("add_block", {**TEXT, "version": version_of(results)}),
        lambda results: (
            "answer",
            {"text": "Da.", "groups": [{"name": "Neu", "blocks": [added(results)]}]},
        ),
    )
    monkeypatch.setattr(assistant_agent, "model", lambda *paid: model)
    made = sheet(teacher, [])
    _, events = ask(server, teacher, made["id"], "Schreib Hallo.", made["version"])
    assert one(events, "done")["state"] == "preview"

    assert user().delete(f"/api/sheets/{made['id']}").status_code == 404
    assert left() == [2, 1, 1, 1]
    taken = teacher.post(f"/api/chat/runs/{events[0]['run']}/close", json={"taken": []})
    assert taken.status_code == 200
