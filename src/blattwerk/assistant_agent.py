"""The model behind the chat assistant: what it is told, the tools it has, and how it is asked.

`agent` gives the agent of one run, on one copy of a sheet. The tools are those of the MCP
server (frontend/mcp) that work on a sheet, reached through the Node child of `remote`, with
the sheet fixed, and `read_doc` for the guide. `weigh` says what the model had read.
"""

import dataclasses
import functools
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from pydantic import BaseModel, Field
from pydantic_ai import Agent, RunContext
from pydantic_ai.capabilities.instrumentation import Instrumentation
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ThinkingPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model
from pydantic_ai.models.instrumented import InstrumentationSettings
from pydantic_ai.settings import ModelSettings
from pydantic_ai.toolsets import FunctionToolset, WrapperToolset
from pydantic_ai.toolsets.abstract import ToolsetTool

from blattwerk import remote

# The providers' own packages, the MCP client and the trace exporter take seconds to import, and
# every start of the app and of a test worker would pay them. Each is imported where a run needs it.
if TYPE_CHECKING:
    from pydantic_ai.mcp import MCPToolset

# What a group's name and a step's thought are cut to.
CAP = 4_000
# The tools of frontend/mcp that work on one sheet. The others (a list of all sheets, a new
# sheet, a copy, a new title) are not the assistant's: it works on the open sheet alone.
# Each said in three sentences at most: what it does, when to use it, when not.
KEPT = {
    "get_sheet": "Read the sheet with its doc and version. Use it before your first change."
    " Not again after a write, whose answer gives the new version.",
    "replace_doc": "Write the sheet's whole doc. Use it to start from a recipe or to rebuild"
    " most of the sheet. Not for a change to a few blocks.",
    "add_block": "Add one block to a page. Use it for each new block."
    " Not to change a block that exists.",
    "update_block": "Change props of one block. Use it for text, numbers and settings."
    " Not for place or size, and not on a locked block.",
    "move_block": "Move or resize one block. Use it for layout and to fix a warning."
    " Not on a locked block.",
    "delete_block": "Remove one block. Use it when the teacher wants it gone."
    " Not on a locked block.",
    "add_page": "Add an empty page. Use it when the blocks no longer fit."
    " Not while a page has room.",
    "set_page": "Set a page's orientation and guide lines, or the sheet's grid."
    " Use it when the teacher asks for one of these. Not to place blocks.",
    "set_words": "Set the sheet's word list. Use it for the words of linked rulings."
    " Not for text inside a block.",
    "render_preview": "See one page as a PNG. Use it once before you say you are done."
    " Not after every single change.",
    "upload_picture": "Store an SVG or image for an image block. Use it before add_block"
    " with type image. Not for shapes that a block type already draws.",
    "send_feedback": "Report a fault of Blattomat itself to its makers, in German."
    " Use it when valid input is refused or drawn wrong."
    " Not for your own mistakes, and never with text or names from the sheet.",
}


# The same words for every teacher, every sheet and every chat: the model's provider keeps
# what does not change, and a kept part costs a tenth. So no name, date or sheet goes in here.
PREAMBLE = """\
You are the assistant inside Blattomat's editor. A teacher has one worksheet open and writes \
to you in German. Answer in German, briefly and plainly, with "du".

You work on that one sheet. Every tool already knows it, so no tool takes a sheet_id. Read it \
with get_sheet before you change it. The tools do not spell out a block's props: before you \
write a block type for the first time in a chat, read its page, such as `blocks/uhr.md`. \
Your changes go to a copy that the teacher sees as a \
preview and accepts or rejects, so make exactly what was asked and nothing else.

A question about Blattomat (how to print, where a setting is) needs no tool on the sheet: \
answer it from the pages you can read with read_doc, and name the button as the teacher sees it. \
Two pages are about the app itself: `app/editor.md` (the bar, the panels, the keys) and \
`app/assistant.md` (how this chat and its proposals work, and what you cannot do).

When you are done, give your answer with `text` (one or two sentences on what you did, or the \
answer to the question) and `groups`. A group is a set of changed blocks that belong together \
and that the teacher will accept or reject as one, such as a maths block and the \
Selbstkontrolle that shows its results. Give each group a short German name, such as \
"Minus statt Plus", and the ids of its blocks. Every block you added, changed or deleted is in \
exactly one group. With no change to the sheet, `groups` is empty.

What follows is the guide to the sheet and its tools.

"""


class Group(BaseModel):
    name: str = Field(description="a short German name for the change, two to four words")
    blocks: list[str] = Field(description="the ids of the changed blocks that belong together")


class Answer(BaseModel):
    text: str = Field(description="what you did or the answer to the question, in German")
    groups: list[Group] = Field(default_factory=list)


def settings(provider: str, effort: str, thinking: str) -> ModelSettings:
    """Where the provider may keep the unchanging start of a request, and how hard the model
    thinks. The tools and the instructions are the same for everyone, so they are kept an hour;
    the chat so far is kept for the minutes between two calls of one run. No effort and no
    thinking named leaves both to the model. OpenRouter knows one dial, not two: there the
    effort is the thinking, unless thinking is named."""
    level: Any = False if thinking == "off" else thinking
    if provider == "openrouter":
        from pydantic_ai.models.openrouter import OpenRouterModelSettings

        routed = OpenRouterModelSettings(
            openrouter_cache_tool_definitions="1h",
            openrouter_cache_instructions="1h",
            openrouter_cache_messages=True,
            openrouter_usage={"include": True},
        )
        if thinking or effort:
            routed["thinking"] = level if thinking else cast(Any, effort)
        return routed
    from pydantic_ai.models.anthropic import AnthropicModelSettings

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
        from pydantic_ai.models.openrouter import OpenRouterModel
        from pydantic_ai.providers.openrouter import OpenRouterProvider

        return OpenRouterModel(
            name, provider=OpenRouterProvider(api_key=key, app_title="Blattomat")
        )
    from pydantic_ai.models.anthropic import AnthropicModel
    from pydantic_ai.providers.anthropic import AnthropicProvider

    return AnthropicModel(name, provider=AnthropicProvider(api_key=key))


# The pages about the app itself, which only the assistant in the editor reads.
HELP = Path(__file__).parent / "help"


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
    """Read one page of the guide. Use it before you write a block type, and for questions
    about the app. Not for a page you have read in this chat.

    Args:
        path: the page as the guide links to it, such as `blocks/uhr.md` or `app/editor.md`.
    """
    path = path.removeprefix("blattomat://okf/")
    # The pages about the app are the server's own; all others are the guide's.
    root = (HELP if path.startswith("app/") else docs()).resolve()
    file = (root / path.removeprefix("app/")).resolve()
    if file.suffix != ".md" or not file.is_file() or not file.is_relative_to(root):
        return f"No page {path}. The index names every page."
    return file.read_text(encoding="utf-8")


# What the model is told of a block's props and of a whole doc, in place of their schema.
LOOSE = {
    "props": "the block's settings, as its page lists them: read `blocks/<type>.md` with"
    " read_doc before you write a type for the first time. Partial is fine.",
    "doc": "the whole sheet, in the shape get_sheet gives. Read `page-model.md` and the page"
    " of each block type you write with read_doc first.",
}


def slim(schema: dict[str, Any]) -> dict[str, Any]:
    """A tool's schema as the model gets it: without `sheet_id`, and without the sheet's own
    schema. Three tools carry that whole schema, some 230 000 characters each, and every call
    of the model would read it again. The guide's pages say the same, one block type a page,
    and the model reads only those it needs; the tool itself still refuses what does not fit."""
    properties = {
        key: {"type": "object", "description": LOOSE[key]} if key in LOOSE else value
        for key, value in schema.get("properties", {}).items()
        if key != "sheet_id"
    }
    required = [key for key in schema.get("required", []) if key != "sheet_id"]
    rest = {key: value for key, value in schema.items() if key not in ("definitions", "$defs")}
    return {**rest, "properties": properties, "required": required}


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
            told = dataclasses.replace(
                tool.tool_def,
                description=KEPT[name],
                parameters_json_schema=slim(tool.tool_def.parameters_json_schema),
            )
            kept[name] = dataclasses.replace(tool, tool_def=told)
        return kept

    async def call_tool(
        self, name: str, tool_args: dict[str, Any], ctx: RunContext[None], tool: ToolsetTool[None]
    ) -> Any:
        return await super().call_tool(name, {**tool_args, "sheet_id": self.sheet_id}, ctx, tool)


@functools.cache
def traced() -> list[Instrumentation]:
    """Traces of each run, its calls of the model and its tools, sent to the collector that
    ``BLATTWERK_OTLP_TRACES`` names (on the VPS http://alloy:4318/v1/traces). Without it, none.

    A trace carries names, times, token counts and the cache's hit rate, and nothing of what a
    teacher wrote or of her sheet."""
    endpoint = os.environ.get("BLATTWERK_OTLP_TRACES", "").strip()
    if not endpoint:
        return []
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
        OTLPSpanExporter,
    )
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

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
    from pydantic_ai.mcp import MCPToolset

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
