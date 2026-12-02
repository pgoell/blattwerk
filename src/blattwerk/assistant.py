"""The chat assistant: a teacher writes what she wants, and a model changes a copy of her sheet.

One message is one run. The model works with the tools of the MCP server (frontend/mcp), which
the Node child of `remote` runs, on a copy of the sheet. The answer names what changed, in
groups, and the editor shows the copy as a preview. The sheet itself changes only when the
teacher says yes there: the editor then saves it, as it saves any change.

The model's provider is paid with a key, of Anthropic or of OpenRouter. An account may bring
its own (or an admin sets one for it): it is stored encrypted with ``BLATTWERK_KEYS_SECRET`` and
never shown again. An account without one runs on the server's ``ANTHROPIC_API_KEY`` or
``OPENROUTER_API_KEY``, if there is one. With none, the chat answers 503 and sends nothing.
"""

import asyncio
import json
import secrets
import sqlite3
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import CancellationToken
from pydantic_ai.exceptions import AgentRunError, RunCancelled
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelMessagesTypeAdapter,
    PartDeltaEvent,
    PartStartEvent,
    ThinkingPart,
    ThinkingPartDelta,
)
from pydantic_ai.usage import UsageLimits
from starlette.concurrency import run_in_threadpool

from blattwerk import assistant_agent, db, remote, sheets
from blattwerk.assistant_account import NO_CONSENT, SUMS, budget, chosen
from blattwerk.assistant_agent import CAP, weigh
from blattwerk.assistant_diff import changes, grouped
from blattwerk.assistant_keys import key_for
from blattwerk.auth import Admin, Assisted, digest
from blattwerk.db import Con, Id, Whole

router = APIRouter(prefix="/api")
MISSING = "Der Assistent ist nicht eingerichtet."


NO_MODEL = "Für OpenRouter ist kein Modell eingestellt."


BUSY = "Der Assistent arbeitet schon an diesem Blatt."


STALE = "Das Blatt ist noch nicht gespeichert."


DOWN = "Der Assistent hat nicht geantwortet."


LONG = "Das hat zu lange gedauert. Versuch es mit einer kleineren Bitte."


OVER = (
    "Dein Guthaben beim Assistenten ist für diesen Monat aufgebraucht."
    " Mit einem eigenen Schlüssel unter Konto geht es weiter."
)


# One run: at most this many calls of the model, and this many seconds.
CALLS = 15


SECONDS = 90


# The models of Anthropic that read at most 200 000 tokens in one call. Every other Claude from
# 4.6 on reads a million.
SMALL = ("claude-haiku-4", "claude-sonnet-4-5", "claude-opus-4-5", "claude-opus-4-1", "claude-3")


def window(model: str) -> int:
    """How many tokens the model reads at most in one call: what the admin's ring is full at.
    0 for a model that is not a Claude, whose window nothing here knows."""
    name = model.removeprefix("anthropic/").replace(".", "-")
    if not name.startswith("claude-"):
        return 0
    return 200_000 if name.startswith(SMALL) else 1_000_000


# The runs at work in this process, each with the handle that stops it.
LIVE: dict[int, CancellationToken] = {}


class Ask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=CAP)
    # The version of the sheet the editor shows. The run begins from the stored sheet, so the
    # two must be the same: the editor saves first.
    version: Whole
    thread_id: Whole | None = None


class Close(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The ids of the blocks whose change the teacher took. None taken is a no to all.
    taken: list[Annotated[str, Field(max_length=200)]] = Field(max_length=2000)


def event(kind: str, **fields: Any) -> str:
    return f"data: {json.dumps({'type': kind, **fields}, ensure_ascii=False)}\n\n"


def drop_draft(con: sqlite3.Connection, run_id: int) -> None:
    con.execute(
        "DELETE FROM sheets WHERE id IN (SELECT sheet_id FROM chat_drafts WHERE run_id = ?)",
        (run_id,),
    )


def end(con: sqlite3.Connection, run_id: int, state: str, **columns: Any) -> None:
    names = "".join(f", {name} = ?" for name in columns)
    con.execute(
        f"UPDATE chat_runs SET state = ?, ended = CURRENT_TIMESTAMP{names} WHERE id = ?",
        (state, *columns.values(), run_id),
    )
    if state != "preview":
        drop_draft(con, run_id)


def sweep(con: sqlite3.Connection, user_id: int) -> None:
    """A run that a restart cut is over, and so is its copy."""
    con.execute(
        "UPDATE chat_runs SET state = 'failed', ended = CURRENT_TIMESTAMP, error = 'cut'"
        " WHERE user_id = ? AND state = 'running'"
        f" AND started <= datetime('now', '-{SECONDS * 4} seconds')",
        (user_id,),
    )
    con.execute(
        "DELETE FROM sheets WHERE user_id = ? AND id IN (SELECT sheet_id FROM chat_drafts"
        " WHERE run_id NOT IN (SELECT id FROM chat_runs WHERE state IN ('running', 'preview')))",
        (user_id,),
    )


def view(run: sqlite3.Row) -> dict:
    return {
        "id": run["id"],
        "state": run["state"],
        "ask": run["ask"],
        "answer": run["answer"],
        "steps": json.loads(run["steps"]),
        "groups": json.loads(run["groups"]),
        "started": run["started"],
    }


def preview(con: sqlite3.Connection, run: sqlite3.Row) -> dict:
    """What the editor needs to show a run that waits for the teacher's yes or no."""
    draft = con.execute(
        "SELECT doc FROM sheets WHERE id IN (SELECT sheet_id FROM chat_drafts WHERE run_id = ?)",
        (run["id"],),
    ).fetchone()
    doc = json.loads(draft["doc"]) if draft else json.loads(run["base"])
    return {
        "run": run["id"],
        "version": run["base_version"],
        "doc": doc,
        "changes": changes(json.loads(run["base"]), doc),
        "groups": json.loads(run["groups"]),
    }


async def work(
    request: Request, run_id: int, token: str, key: str, use: dict, ask: str
) -> AsyncIterator[str]:
    """One run, as the events the editor reads. Its own connection: the request's is closed."""
    con = db.open_db()
    steps: list[dict] = []
    state, error = "failed", ""
    # Before the first event: Stopp may come as soon as the editor knows the run.
    halt = LIVE[run_id] = CancellationToken()
    try:
        run = con.execute("SELECT * FROM chat_runs WHERE id = ?", (run_id,)).fetchone()
        thread = con.execute(
            "SELECT * FROM chat_threads WHERE id = ?", (run["thread_id"],)
        ).fetchone()
        draft_id = con.execute(
            "SELECT sheet_id FROM chat_drafts WHERE run_id = ?", (run_id,)
        ).fetchone()["sheet_id"]
        yield event("run", run=run_id, thread=thread["id"])
        port = await run_in_threadpool(remote.ensure)
        api = f"http://127.0.0.1:{request.scope['server'][1]}"
        history = ModelMessagesTypeAdapter.validate_json(thread["history"])
        asked, sized = assistant_agent.agent(key, use, port, api, token, draft_id)
        async with asked.run_stream_events(
            ask,
            message_history=history,
            usage_limits=UsageLimits(request_limit=CALLS),
            cancellation_token=halt,
            timeout=SECONDS,
        ) as events:
            async for item in events:
                # What the model thought, as its provider sums it up: one step, grown as it comes.
                thought = ""
                if isinstance(item, PartStartEvent) and isinstance(item.part, ThinkingPart):
                    steps.append({"id": f"t{len(steps)}", "think": ""})
                    thought = item.part.content
                elif isinstance(item, PartDeltaEvent) and isinstance(item.delta, ThinkingPartDelta):
                    thought = item.delta.content_delta or ""
                if thought and steps and "think" in steps[-1]:
                    steps[-1]["think"] = (steps[-1]["think"] + thought)[:CAP]
                    yield event("think", id=steps[-1]["id"], text=thought)
                if isinstance(item, FunctionToolCallEvent):
                    steps.append({"id": item.part.tool_call_id, "tool": item.part.tool_name})
                    yield event("step", **steps[-1], state="start")
                elif isinstance(item, FunctionToolResultEvent):
                    failed = getattr(item.part, "outcome", "success") != "success"
                    for step in steps:
                        if step["id"] == item.part.tool_call_id:
                            step["failed"] = failed
                    yield event(
                        "step", id=item.part.tool_call_id, state="failed" if failed else "done"
                    )
            result = events.result
            assert result is not None
            usage = result.usage
            base = json.loads(run["base"])
            draft = json.loads(
                con.execute("SELECT doc FROM sheets WHERE id = ?", (draft_id,)).fetchone()["doc"]
            )
            changed = changes(base, draft)
            groups = grouped(result.output.groups, changed)
            con.execute(
                "UPDATE chat_threads SET history = ?, updated = CURRENT_TIMESTAMP WHERE id = ?",
                (ModelMessagesTypeAdapter.dump_json(result.all_messages()).decode(), thread["id"]),
            )
            state = "preview" if changed else "answered"
            end(
                con,
                run_id,
                state,
                answer=result.output.text,
                steps=json.dumps(steps),
                groups=json.dumps(groups, ensure_ascii=False),
                requests=usage.requests,
                input_tokens=usage.input_tokens,
                cache_read_tokens=usage.cache_read_tokens,
                cache_write_tokens=usage.cache_write_tokens,
                output_tokens=usage.output_tokens,
                cost=None if usage.cost is None else float(usage.cost),
                context=json.dumps(weigh(result.all_messages(), sized.size)),
            )
            yield event("answer", text=result.output.text)
            if changed:
                run = con.execute("SELECT * FROM chat_runs WHERE id = ?", (run_id,)).fetchone()
                yield event("preview", **preview(con, run))
    except asyncio.CancelledError, GeneratorExit:
        # The teacher closed the page: what was prepared goes.
        state = "stopped"
        raise
    except RunCancelled:
        # The teacher pressed Stopp.
        state = "stopped"
    except TimeoutError:
        error = LONG
        yield event("error", message=LONG)
    except (AgentRunError, HTTPException, OSError) as problem:
        error = type(problem).__name__
        yield event("error", message=DOWN)
    finally:
        LIVE.pop(run_id, None)
        if state in ("failed", "stopped"):
            end(con, run_id, state, error=error, steps=json.dumps(steps))
        con.close()
    yield event("done", state=state)


@router.post("/sheets/{sheet_id}/chat")
def chat(sheet_id: Id, body: Ask, request: Request, user: Assisted, con: Con) -> StreamingResponse:
    if not user["assistant_agreed"]:
        raise HTTPException(403, NO_CONSENT)
    key, provider, own = key_for(con, user)
    left = budget(con, user["id"])
    if not own and 0 < left["limit"] <= left["spent"]:
        raise HTTPException(429, OVER)
    use = chosen(con, user["id"], provider)
    if not use["model"]:
        raise HTTPException(503, NO_MODEL)
    sheet = sheets.find(con, sheet_id, user)
    if con.execute("SELECT 1 FROM chat_drafts WHERE sheet_id = ?", (sheet_id,)).fetchone():
        raise HTTPException(404)
    if sheet["version"] != body.version:
        raise HTTPException(409, STALE)
    sweep(con, user["id"])
    token = ""
    con.execute("BEGIN IMMEDIATE")
    try:
        # One run a sheet: a second message waits for the first one's yes or no.
        if con.execute(
            "SELECT 1 FROM chat_runs WHERE sheet_id = ? AND state IN ('running', 'preview')",
            (sheet_id,),
        ).fetchone():
            raise HTTPException(409, BUSY)
        if body.thread_id is None:
            thread_id = con.execute(
                "INSERT INTO chat_threads (user_id, sheet_id, title) VALUES (?, ?, ?) RETURNING id",
                (user["id"], sheet_id, " ".join(body.text.split())[:60]),
            ).fetchone()["id"]
        else:
            thread = con.execute(
                "SELECT id FROM chat_threads WHERE id = ? AND user_id = ? AND sheet_id = ?",
                (body.thread_id, user["id"], sheet_id),
            ).fetchone()
            if not thread:
                raise HTTPException(404)
            thread_id = thread["id"]
        doc = json.dumps(sheet["doc"])
        run_id = con.execute(
            "INSERT INTO chat_runs"
            " (thread_id, user_id, sheet_id, ask, base, base_version, own_key, provider, model,"
            " effort) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING id",
            (
                thread_id,
                user["id"],
                sheet_id,
                body.text,
                doc,
                sheet["version"],
                int(own),
                provider,
                use["model"],
                use["effort"],
            ),
        ).fetchone()["id"]
        draft_id = con.execute(
            "INSERT INTO sheets (user_id, title, doc) VALUES (?, ?, ?) RETURNING id",
            (user["id"], sheet["title"], doc),
        ).fetchone()["id"]
        con.execute("INSERT INTO chat_drafts (sheet_id, run_id) VALUES (?, ?)", (draft_id, run_id))
        token = f"ba_{run_id}_{secrets.token_urlsafe(32)}"
        con.execute("UPDATE chat_runs SET token = ? WHERE id = ?", (digest(token), run_id))
        con.execute("COMMIT")
    except BaseException:
        con.execute("ROLLBACK")
        raise
    return StreamingResponse(
        work(request, run_id, token, key, use, body.text),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


def own_run(con: sqlite3.Connection, run_id: int, user: sqlite3.Row) -> sqlite3.Row:
    run = con.execute(
        "SELECT * FROM chat_runs WHERE id = ? AND user_id = ?", (run_id, user["id"])
    ).fetchone()
    if not run:
        raise HTTPException(404)
    return run


@router.post("/chat/runs/{run_id}/close")
def close(run_id: Id, body: Close, user: Assisted, con: Con) -> dict:
    """The teacher's yes or no to a preview. The editor has merged what she took, and saves it
    as it saves any change: this only ends the run and removes the copy."""
    run = own_run(con, run_id, user)
    if run["state"] != "preview":
        raise HTTPException(409)
    known = {key for group in json.loads(run["groups"]) for key in group["blocks"]}
    taken = [key for key in body.taken if key in known]
    state: Literal["accepted", "discarded"] = "accepted" if taken else "discarded"
    end(con, run_id, state)
    return {"id": run_id, "state": state, "taken": taken}


def leave(con: sqlite3.Connection, sheet_id: int) -> None:
    """The sheet is about to be deleted: a run at work on it stops, as with Stopp, and the copies
    its runs made go here. The runs and threads go with the sheet, and no row would lead to a
    copy after that. An account that goes takes its copies along as it does its other sheets."""
    for run in con.execute("SELECT id FROM chat_runs WHERE sheet_id = ?", (sheet_id,)).fetchall():
        if live := LIVE.get(run["id"]):
            live.cancel()
        drop_draft(con, run["id"])


sheets.LEAVING.append(leave)


@router.post("/chat/runs/{run_id}/stop")
def stop(run_id: Id, user: Assisted, con: Con) -> dict:
    """Stopp: the run ends where it is, and the sheet is free for the next message. A run at
    work in this process stops itself and says so in its own stream; one whose page and process
    are gone is ended here."""
    run = own_run(con, run_id, user)
    live = LIVE.get(run_id)
    if live:
        live.cancel()
    elif run["state"] == "running":
        end(con, run_id, "stopped")
    return {"id": run_id}


@router.get("/chats/{thread_id}/meter")
def meter(thread_id: Id, admin: Admin, con: Con) -> dict:
    """For an admin's own chat: what it cost so far, and what the model had read at its last
    call, as tokens of each part. The parts are the provider's count shared out by length."""
    own_thread(con, thread_id, admin)
    sums = con.execute(f"SELECT {SUMS} FROM chat_runs WHERE thread_id = ?", (thread_id,)).fetchone()
    last = con.execute(
        "SELECT context, model FROM chat_runs WHERE thread_id = ? AND context != ''"
        " ORDER BY id DESC LIMIT 1",
        (thread_id,),
    ).fetchone()
    read = json.loads(last["context"]) if last else {}
    used: int = read.get("used", 0)
    parts: dict[str, int] = read.get("parts", {})
    whole = sum(parts.values()) or 1
    return {
        **sums,
        "model": last["model"] if last else "",
        "window": window(last["model"]) if last else 0,
        "used": used,
        "parts": {name: round(used * size / whole) for name, size in parts.items()},
    }


@router.get("/sheets/{sheet_id}/chats")
def chats(sheet_id: Id, user: Assisted, con: Con) -> dict:
    """The chats about a sheet, newest first, and the run that waits for a yes or no."""
    sheets.find(con, sheet_id, user)
    threads = con.execute(
        "SELECT chat_threads.id, chat_threads.title, chat_threads.updated,"
        " (SELECT count(*) FROM chat_runs WHERE thread_id = chat_threads.id) AS runs"
        " FROM chat_threads WHERE user_id = ? AND sheet_id = ? ORDER BY updated DESC, id DESC",
        (user["id"], sheet_id),
    ).fetchall()
    waiting = con.execute(
        "SELECT * FROM chat_runs WHERE sheet_id = ? AND user_id = ? AND state = 'preview'",
        (sheet_id, user["id"]),
    ).fetchone()
    return {
        "threads": [dict(thread) for thread in threads],
        "preview": {**preview(con, waiting), "thread": waiting["thread_id"]} if waiting else None,
    }


def own_thread(con: sqlite3.Connection, thread_id: int, user: sqlite3.Row) -> sqlite3.Row:
    thread = con.execute(
        "SELECT * FROM chat_threads WHERE id = ? AND user_id = ?", (thread_id, user["id"])
    ).fetchone()
    if not thread:
        raise HTTPException(404)
    return thread


@router.get("/chats/{thread_id}")
def thread_runs(thread_id: Id, user: Assisted, con: Con) -> dict:
    thread = own_thread(con, thread_id, user)
    runs = con.execute("SELECT * FROM chat_runs WHERE thread_id = ? ORDER BY id", (thread_id,))
    return {
        "id": thread["id"],
        "sheet_id": thread["sheet_id"],
        "title": thread["title"],
        "runs": [view(run) for run in runs],
    }


@router.delete("/chats/{thread_id}")
def delete_thread(thread_id: Id, user: Assisted, con: Con) -> dict:
    own_thread(con, thread_id, user)
    for run in con.execute("SELECT id FROM chat_runs WHERE thread_id = ?", (thread_id,)).fetchall():
        drop_draft(con, run["id"])
    con.execute("DELETE FROM chat_threads WHERE id = ?", (thread_id,))
    return {}
