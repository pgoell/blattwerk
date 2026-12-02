"""What the tests of the chat assistant share: a model that is a script, and a message to it."""

import json

import httpx
from pydantic_ai.messages import ModelResponse, ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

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
