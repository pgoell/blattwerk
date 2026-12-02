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
import base64
import dataclasses
import functools
import hashlib
import json
import os
import secrets
import sqlite3
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Annotated, Any, Literal, cast

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from pydantic import BaseModel, ConfigDict, Field
from pydantic_ai import Agent, CancellationToken, RunContext
from pydantic_ai.capabilities.instrumentation import Instrumentation
from pydantic_ai.exceptions import AgentRunError, RunCancelled
from pydantic_ai.mcp import MCPToolset
from pydantic_ai.messages import (
    FunctionToolCallEvent,
    FunctionToolResultEvent,
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelResponse,
    PartDeltaEvent,
    PartStartEvent,
    TextPart,
    ThinkingPart,
    ThinkingPartDelta,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel, AnthropicModelSettings
from pydantic_ai.models.instrumented import InstrumentationSettings
from pydantic_ai.models.openrouter import OpenRouterModel, OpenRouterModelSettings
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import FunctionToolset, WrapperToolset
from pydantic_ai.toolsets.abstract import ToolsetTool
from pydantic_ai.usage import UsageLimits
from starlette.concurrency import run_in_threadpool

from blattwerk import db, remote, sheets
from blattwerk.auth import Admin, Assisted, digest
from blattwerk.db import Con, Id, Whole

router = APIRouter(prefix="/api")
MISSING = "Der Assistent ist nicht eingerichtet."
NO_KEY = "Für den Assistenten fehlt ein Schlüssel. Trag deinen unter Konto ein."
NO_SECRET = "Schlüssel lassen sich auf diesem Server nicht speichern."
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
CAP = 4_000
# How much a model reads at most in one call, in tokens: what the admin's ring is full at.
WINDOW = 200_000
# The runs at work in this process, each with the handle that stops it.
LIVE: dict[int, CancellationToken] = {}

# The tools of frontend/mcp that work on one sheet. The others (a list of all sheets, a new
# sheet, a copy, a new title) are not the assistant's: it works on the open sheet alone.
KEPT = (
    "get_sheet",
    "replace_doc",
    "add_block",
    "update_block",
    "move_block",
    "delete_block",
    "add_page",
    "set_page",
    "set_words",
    "render_preview",
    "upload_picture",
    "send_feedback",
)

# The same words for every teacher, every sheet and every chat: the model's provider keeps
# what does not change, and a kept part costs a tenth. So no name, date or sheet goes in here.
PREAMBLE = """\
You are the assistant inside Blattomat's editor. A teacher has one worksheet open and writes \
to you in German. Answer in German, briefly and plainly, with "du".

You work on that one sheet. Every tool already knows it, so no tool takes a sheet_id. Read it \
with get_sheet before you change it. Your changes go to a copy that the teacher sees as a \
preview and accepts or rejects, so make exactly what was asked and nothing else.

A question about Blattomat (how to print, where a setting is) needs no tool on the sheet: \
answer it from the pages you can read with read_doc, and name the button as the teacher sees it.

When you are done, give your answer with `text` (one or two sentences on what you did, or the \
answer to the question) and `groups`. A group is a set of changed blocks that belong together \
and that the teacher will accept or reject as one, such as a maths block and the \
Selbstkontrolle that shows its results. Give each group a short German name, such as \
"Minus statt Plus", and the ids of its blocks. Every block you added, changed or deleted is in \
exactly one group. With no change to the sheet, `groups` is empty.

What follows is the guide to the sheet and its tools.

"""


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


class Group(BaseModel):
    name: str = Field(description="a short German name for the change, two to four words")
    blocks: list[str] = Field(description="the ids of the changed blocks that belong together")


class Answer(BaseModel):
    text: str = Field(description="what you did or the answer to the question, in German")
    groups: list[Group] = Field(default_factory=list)


class NewKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A key says whose it is: Anthropic's begin with sk-ant-, OpenRouter's with sk-or-.
    key: str = Field(min_length=20, max_length=300, pattern=r"^sk-(ant|or)-[A-Za-z0-9_-]+$")


def provider_of(key: str) -> str:
    return "openrouter" if key.startswith("sk-or-") else "anthropic"


def vault() -> Fernet:
    """What encrypts the accounts' keys. Without the secret none is stored, and none is read."""
    secret = os.environ.get("BLATTWERK_KEYS_SECRET", "").strip()
    if len(secret) < 16:
        raise HTTPException(503, NO_SECRET)
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def key_for(con: sqlite3.Connection, user: sqlite3.Row) -> tuple[str, str, bool]:
    """The key that pays a run of the account, its provider, and whether it is the account's."""
    row = con.execute(
        "SELECT provider, secret FROM assistant_keys WHERE user_id = ?", (user["id"],)
    ).fetchone()
    if row:
        try:
            return vault().decrypt(row["secret"].encode()).decode(), row["provider"], True
        except InvalidToken:
            # Stored under another secret: as good as none.
            pass
    for provider, name in SERVER_KEYS.items():
        server = os.environ.get(name, "").strip()
        if server:
            return server, provider, False
    raise HTTPException(503, NO_KEY)


# The models an admin can offer without typing a name. An admin may also name another: one of
# Anthropic as its id there, one of OpenRouter as "maker/model", its id there.
MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")
NAME = r"(claude-[a-z0-9.-]+|[a-z0-9-]+/[A-Za-z0-9._:-]+)"
ModelName = Annotated[str, Field(max_length=80, pattern=f"^{NAME}?$")]
Effort = Literal["", "low", "medium", "high", "xhigh", "max"]
Thinking = Literal["", "off", "minimal", "low", "medium", "high", "xhigh", "max"]
# The server's own keys, in the order they are tried for an account without one.
SERVER_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openrouter": "OPENROUTER_API_KEY"}


def fits(model: str, provider: str) -> bool:
    """A name with a slash is OpenRouter's, one without is Anthropic's."""
    return bool(model) and ("/" in model) == (provider == "openrouter")


class Choice(BaseModel):
    """What an account chose for itself. Empty is the admin's default."""

    model_config = ConfigDict(extra="forbid")
    model: ModelName = ""
    effort: Effort = ""


class Defaults(BaseModel):
    """What the admin set for everyone. Empty is the server's default."""

    model_config = ConfigDict(extra="forbid")
    model: Annotated[str, Field(max_length=80, pattern=r"^(claude-[a-z0-9.-]+)?$")] = ""
    # The default for a run that a key of OpenRouter pays.
    router_model: Annotated[
        str, Field(max_length=80, pattern=r"^([a-z0-9-]+/[A-Za-z0-9._:-]+)?$")
    ] = ""
    effort: Effort = ""
    thinking: Thinking = ""
    # The models an account may choose from. Empty: accounts get the default and no choice.
    models: list[Annotated[str, Field(max_length=80, pattern=f"^{NAME}$")]] = Field(
        default_factory=list, max_length=20
    )
    # What an account may spend a month on the server's key, in US dollars. 0 is no limit.
    budget: float = Field(default=0, ge=0, le=100_000)


def server_model(provider: str = "anthropic") -> str:
    if provider == "openrouter":
        return os.environ.get("BLATTWERK_ASSISTANT_OPENROUTER_MODEL", "").strip()
    return os.environ.get("BLATTWERK_ASSISTANT_MODEL", "").strip() or MODELS[0]


def stored(con: sqlite3.Connection, user_id: int) -> dict:
    row = con.execute(
        "SELECT model, router_model, effort, thinking, models, budget FROM assistant_settings"
        " WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    if not row:
        return {
            "model": "",
            "router_model": "",
            "effort": "",
            "thinking": "",
            "models": [],
            "budget": 0.0,
        }
    return {**row, "models": json.loads(row["models"])}


def budget(con: sqlite3.Connection, user_id: int) -> dict:
    """What the account may spend this month on the server's key, and what it has spent there.
    A run on the account's own key is the account's to pay, and counts for nothing here."""
    spent = con.execute(
        f"SELECT coalesce(sum(cost), 0) AS spent FROM chat_runs WHERE user_id = ? AND NOT own_key"
        f" AND {MONTH}",
        (user_id,),
    ).fetchone()["spent"]
    return {"limit": stored(con, 0)["budget"], "spent": spent}


def chosen(con: sqlite3.Connection, user_id: int, provider: str) -> dict:
    """The model, effort and thinking a run of the account uses with a key of the provider.

    An account's model counts only while the admin's list still offers it, and only with a
    key of its provider. `model` is empty where OpenRouter has no model set.
    """
    admin, own = stored(con, 0), stored(con, user_id)
    model = own["model"] if own["model"] in admin["models"] else ""
    default = admin["router_model"] if provider == "openrouter" else admin["model"]
    return {
        "provider": provider,
        "model": (model if fits(model, provider) else "") or default or server_model(provider),
        "effort": own["effort"] or admin["effort"],
        "thinking": admin["thinking"],
    }


def settings(provider: str, effort: str, thinking: str) -> ModelSettings:
    """Where the provider may keep the unchanging start of a request, and how hard the model
    thinks. The tools and the instructions are the same for everyone, so they are kept an hour;
    the chat so far is kept for the minutes between two calls of one run. No effort and no
    thinking named leaves both to the model. OpenRouter knows one dial, not two: there the
    effort is the thinking, unless thinking is named."""
    level: Any = False if thinking == "off" else thinking
    if provider == "openrouter":
        routed = OpenRouterModelSettings(
            openrouter_cache_tool_definitions="1h",
            openrouter_cache_instructions="1h",
            openrouter_cache_messages=True,
            openrouter_usage={"include": True},
        )
        if thinking or effort:
            routed["thinking"] = level if thinking else cast(Any, effort)
        return routed
    made = AnthropicModelSettings(
        anthropic_cache_tool_definitions="1h",
        anthropic_cache_instructions="1h",
        anthropic_cache=True,
    )
    if effort:
        made["anthropic_effort"] = cast(Any, effort)
    if thinking:
        made["thinking"] = level
        if thinking != "off":
            made["anthropic_thinking_display"] = "summarized"
    return made


def model(key: str, provider: str, name: str) -> Model:
    """The model a run asks, paid with the key. A test puts its own here."""
    if provider == "openrouter":
        return OpenRouterModel(
            name, provider=OpenRouterProvider(api_key=key, app_title="Blattomat")
        )
    return AnthropicModel(name, provider=AnthropicProvider(api_key=key))


def docs() -> Path:
    if "BLATTWERK_DOCS" in os.environ:
        return Path(os.environ["BLATTWERK_DOCS"])
    return remote.ROOT / "docs" / "okf"


def instructions() -> str:
    text = (docs() / "index.md").read_text(encoding="utf-8")
    # Without the YAML frontmatter, the block between the first two `---` lines.
    body = text.split("---", 2)[2] if text.startswith("---") else text
    return PREAMBLE + body.strip() + "\n"


def read_doc(path: str) -> str:
    """Read one page of the guide, such as `blocks/uhr.md` or `teacher-does.md`.

    Args:
        path: the page as the guide links to it, relative to the guide's folder.
    """
    root = docs().resolve()
    file = (root / path.removeprefix("blattomat://okf/")).resolve()
    if file.suffix != ".md" or not file.is_file() or not file.is_relative_to(root):
        return f"No page {path}. The index names every page."
    return file.read_text(encoding="utf-8")


class OneSheet(WrapperToolset[None]):
    """The MCP tools that work on a sheet, with the sheet fixed: the model names none."""

    def __init__(self, wrapped: MCPToolset[None], sheet_id: int) -> None:
        super().__init__(wrapped)
        self.sheet_id = sheet_id

    async def get_tools(self, ctx: RunContext[None]) -> dict[str, ToolsetTool[None]]:
        found = await super().get_tools(ctx)
        kept = {}
        for name in KEPT:
            if name not in found:
                continue
            tool = found[name]
            schema = dict(tool.tool_def.parameters_json_schema)
            schema["properties"] = {
                key: value
                for key, value in schema.get("properties", {}).items()
                if key != "sheet_id"
            }
            schema["required"] = [key for key in schema.get("required", []) if key != "sheet_id"]
            kept[name] = dataclasses.replace(
                tool, tool_def=dataclasses.replace(tool.tool_def, parameters_json_schema=schema)
            )
        return kept

    async def call_tool(
        self, name: str, tool_args: dict[str, Any], ctx: RunContext[None], tool: ToolsetTool[None]
    ) -> Any:
        return await super().call_tool(name, {**tool_args, "sheet_id": self.sheet_id}, ctx, tool)


@functools.cache
def traced() -> list[Instrumentation]:
    """Traces of each run, its calls of the model and its tools, sent to the collector that
    ``BLATTWERK_OTLP_TRACES`` names (such as http://tempo:4318/v1/traces). Without it, none.

    A trace carries names, times, token counts and the cache's hit rate, and nothing of what a
    teacher wrote or of her sheet."""
    endpoint = os.environ.get("BLATTWERK_OTLP_TRACES", "").strip()
    if not endpoint:
        return []
    provider = TracerProvider(resource=Resource.create({"service.name": "blattomat-assistant"}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint)))
    quiet = InstrumentationSettings(
        tracer_provider=provider, include_content=False, include_binary_content=False
    )
    return [Instrumentation(settings=quiet)]


class Sized(WrapperToolset[None]):
    """Notes how long the tools' definitions are, for the admin's ring."""

    size = 0

    async def get_tools(self, ctx: RunContext[None]) -> dict[str, ToolsetTool[None]]:
        found = await super().get_tools(ctx)
        self.size = sum(
            len(tool.tool_def.name)
            + len(tool.tool_def.description or "")
            + len(json.dumps(tool.tool_def.parameters_json_schema))
            for tool in found.values()
        )
        return found


def agent(
    key: str, use: dict, port: int, api: str, token: str, draft_id: int
) -> tuple[Agent[None, Answer], Sized]:
    tools = MCPToolset[None](
        f"http://127.0.0.1:{port}/mcp",
        headers={"authorization": f"Bearer {token}", "x-blattomat-api": api},
    )
    guide = FunctionToolset[None]([read_doc])
    sized = Sized(OneSheet(tools, draft_id))
    made = Agent(
        model(key, use["provider"], use["model"]),
        output_type=Answer,
        instructions=instructions(),
        toolsets=[sized, guide],
        model_settings=settings(use["provider"], use["effort"], use["thinking"]),
        capabilities=traced(),
    )
    return made, sized


def weigh(messages: list[ModelMessage], tools: int) -> dict:
    """What the model had read at its last call: the tokens its provider counted, and how many
    characters each part of it has. The parts share the tokens out, roughly."""
    parts = {"guide": len(instructions()), "tools": tools, "asks": 0, "results": 0, "answers": 0}
    used = 0
    for message in messages:
        if isinstance(message, ModelResponse):
            used = message.usage.input_tokens or used
        for part in message.parts:
            if isinstance(part, UserPromptPart):
                parts["asks"] += len(str(part.content))
            elif isinstance(part, ToolReturnPart):
                parts["results"] += len(part.model_response_str())
            elif isinstance(part, TextPart | ThinkingPart):
                parts["answers"] += len(part.content or "")
            elif isinstance(part, ToolCallPart):
                parts["answers"] += len(part.args_as_json_str())
    return {"used": used, "parts": parts}


def blocks(doc: dict) -> dict[str, dict]:
    return {block["id"]: block for page in doc.get("pages", []) for block in page.get("blocks", [])}


def page_of(doc: dict) -> dict[str, int]:
    return {
        block["id"]: number
        for number, page in enumerate(doc.get("pages", []))
        for block in page.get("blocks", [])
    }


def changes(base: dict, draft: dict) -> dict[str, str]:
    """Each block that differs between the two documents: "added", "changed" or "removed".

    A block that only moved to another page is "changed". What is not a block (the words, the
    number of pages, the grid) is one more entry under the name "sheet".
    """
    before, after = blocks(base), blocks(draft)
    pages_before, pages_after = page_of(base), page_of(draft)
    found = {}
    for key, block in after.items():
        if key not in before:
            found[key] = "added"
        elif block != before[key] or pages_before[key] != pages_after[key]:
            found[key] = "changed"
    for key in before:
        if key not in after:
            found[key] = "removed"

    def rest(doc: dict) -> dict:
        pages = [{k: v for k, v in page.items() if k != "blocks"} for page in doc.get("pages", [])]
        return {**{k: v for k, v in doc.items() if k != "pages"}, "pages": pages}

    if rest(base) != rest(draft):
        found["sheet"] = "changed"
    return found


def grouped(named: list[Group], changed: dict[str, str]) -> list[dict]:
    """The model's groups, mended: each changed block in exactly one, and no other block in any.

    A change the model named in no group gets a group of its own, so nothing reaches the sheet
    that the teacher was not asked about.
    """
    seen: set[str] = set()
    groups = []
    for group in named:
        ids = [key for key in dict.fromkeys(group.blocks) if key in changed and key not in seen]
        seen.update(ids)
        if ids:
            groups.append({"name": group.name.strip()[:60] or "Änderung", "blocks": ids})
    left = [key for key in changed if key not in seen]
    if left:
        groups.append({"name": "Weitere Änderung", "blocks": left})
    return groups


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
        halt = LIVE[run_id] = CancellationToken()
        asked, sized = agent(key, use, port, api, token, draft_id)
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
        "window": WINDOW,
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


def key_view(con: sqlite3.Connection, user_id: int) -> dict:
    """What an account may know of its key: whose it is, and its last four characters."""
    row = con.execute(
        "SELECT provider, hint, created FROM assistant_keys WHERE user_id = ?", (user_id,)
    ).fetchone()
    return {
        "own": bool(row),
        "provider": row["provider"] if row else "",
        "hint": row["hint"] if row else "",
        "since": row["created"] if row else None,
        # Without a key of its own the account runs on the server's, where there is one.
        "server": any(os.environ.get(name, "").strip() for name in SERVER_KEYS.values()),
    }


def set_key(con: sqlite3.Connection, user_id: int, key: str, by: int) -> dict:
    secret = vault().encrypt(key.encode()).decode()
    con.execute(
        "INSERT INTO assistant_keys (user_id, provider, secret, hint, set_by)"
        " VALUES (?, ?, ?, ?, ?) ON CONFLICT (user_id) DO UPDATE SET provider = excluded.provider,"
        " secret = excluded.secret, hint = excluded.hint, set_by = excluded.set_by,"
        " created = CURRENT_TIMESTAMP",
        (user_id, provider_of(key), secret, key[-4:], by),
    )
    return key_view(con, user_id)


@router.get("/assistant/key")
def own_key(user: Assisted, con: Con) -> dict:
    return key_view(con, user["id"])


@router.put("/assistant/key")
def put_key(body: NewKey, user: Assisted, con: Con) -> dict:
    return set_key(con, user["id"], body.key, user["id"])


@router.delete("/assistant/key")
def delete_key(user: Assisted, con: Con) -> dict:
    con.execute("DELETE FROM assistant_keys WHERE user_id = ?", (user["id"],))
    return key_view(con, user["id"])


def known(con: sqlite3.Connection, user_id: int) -> None:
    if not con.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone():
        raise HTTPException(404)


@router.put("/admin/users/{user_id}/assistant-key")
def admin_put_key(user_id: Id, body: NewKey, admin: Admin, con: Con) -> dict:
    known(con, user_id)
    return set_key(con, user_id, body.key, admin["id"])


@router.delete("/admin/users/{user_id}/assistant-key")
def admin_delete_key(user_id: Id, admin: Admin, con: Con) -> dict:
    known(con, user_id)
    con.execute("DELETE FROM assistant_keys WHERE user_id = ?", (user_id,))
    return key_view(con, user_id)


# What a sum of runs says. `cost` is in US dollars and counts only the runs whose price is
# known: `unpriced` is how many are not in it.
SUMS = (
    "count(*) AS runs, coalesce(sum(requests), 0) AS requests,"
    " coalesce(sum(input_tokens), 0) AS input_tokens,"
    " coalesce(sum(cache_read_tokens), 0) AS cache_read_tokens,"
    " coalesce(sum(cache_write_tokens), 0) AS cache_write_tokens,"
    " coalesce(sum(output_tokens), 0) AS output_tokens,"
    " coalesce(sum(cost), 0) AS cost, coalesce(sum(cost IS NULL AND requests > 0), 0) AS unpriced,"
    " coalesce(sum(own_key), 0) AS own_key"
)
MONTH = "started >= datetime('now', 'start of month')"


def usage_of(con: sqlite3.Connection, user_id: int) -> dict:
    """An account's use of the assistant: this month, all time, and each of the last 30 days."""
    one = "user_id = ?"
    days = con.execute(
        f"SELECT date(started) AS day, {SUMS} FROM chat_runs WHERE {one}"
        " AND started >= datetime('now', '-30 days') GROUP BY day ORDER BY day DESC",
        (user_id,),
    ).fetchall()
    return {
        "budget": budget(con, user_id),
        "month": dict(
            con.execute(
                f"SELECT {SUMS} FROM chat_runs WHERE {one} AND {MONTH}", (user_id,)
            ).fetchone()
        ),
        "all": dict(
            con.execute(f"SELECT {SUMS} FROM chat_runs WHERE {one}", (user_id,)).fetchone()
        ),
        "days": [dict(day) for day in days],
    }


@router.get("/assistant/usage")
def usage(user: Assisted, con: Con) -> dict:
    return usage_of(con, user["id"])


@router.get("/admin/assistant/usage")
def admin_usage(admin: Admin, con: Con) -> dict:
    """Everyone's use: the sums, and one row an account that has the switch, a key or a run."""
    rows = con.execute(
        "SELECT users.id, users.email, users.assistant,"
        " (SELECT hint FROM assistant_keys WHERE user_id = users.id) AS hint FROM users"
        " WHERE users.assistant OR users.id IN (SELECT user_id FROM assistant_keys)"
        " OR users.id IN (SELECT user_id FROM chat_runs) ORDER BY users.id"
    ).fetchall()
    accounts = []
    for row in rows:
        own = usage_of(con, row["id"])
        accounts.append(
            {
                "id": row["id"],
                "email": row["email"],
                "assistant": bool(row["assistant"]),
                "own": row["hint"] is not None,
                "hint": row["hint"] or "",
                "month": own["month"],
                "all": own["all"],
            }
        )
    return {
        "month": dict(con.execute(f"SELECT {SUMS} FROM chat_runs WHERE {MONTH}").fetchone()),
        "all": dict(con.execute(f"SELECT {SUMS} FROM chat_runs").fetchone()),
        "accounts": accounts,
    }


def keep(con: sqlite3.Connection, user_id: int, **columns: str | float) -> None:
    names = ", ".join(columns)
    marks = ", ".join("?" for _ in columns)
    sets = ", ".join(f"{name} = excluded.{name}" for name in columns)
    con.execute(
        f"INSERT INTO assistant_settings (user_id, {names}) VALUES (?, {marks})"
        f" ON CONFLICT (user_id) DO UPDATE SET {sets}",
        (user_id, *columns.values()),
    )


def choice_view(con: sqlite3.Connection, user: sqlite3.Row) -> dict:
    """An account's choice, what it may choose from, and what a run of it uses now."""
    own = stored(con, user["id"])
    try:
        provider = key_for(con, user)[1]
    except HTTPException:
        provider = "anthropic"
    return {
        "model": own["model"],
        "effort": own["effort"],
        # Only the models that the account's key can pay.
        "models": [name for name in stored(con, 0)["models"] if fits(name, provider)],
        "now": chosen(con, user["id"], provider),
    }


@router.get("/assistant/settings")
def own_settings(user: Assisted, con: Con) -> dict:
    return choice_view(con, user)


@router.put("/assistant/settings")
def put_settings(body: Choice, user: Assisted, con: Con) -> dict:
    if body.model and body.model not in choice_view(con, user)["models"]:
        raise HTTPException(422, "Dieses Modell steht nicht zur Wahl.")
    keep(con, user["id"], model=body.model, effort=body.effort)
    return choice_view(con, user)


def defaults_view(con: sqlite3.Connection) -> dict:
    return {
        **stored(con, 0),
        "known": list(MODELS),
        "server": server_model(),
        "router_server": server_model("openrouter"),
    }


@router.get("/admin/assistant/settings")
def admin_settings(admin: Admin, con: Con) -> dict:
    return defaults_view(con)


@router.put("/admin/assistant/settings")
def admin_put_settings(body: Defaults, admin: Admin, con: Con) -> dict:
    keep(
        con,
        0,
        model=body.model,
        router_model=body.router_model,
        effort=body.effort,
        thinking=body.thinking,
        models=json.dumps(list(dict.fromkeys(body.models))),
        budget=body.budget,
    )
    return defaults_view(con)
