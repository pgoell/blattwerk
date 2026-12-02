"""What an account brings to a run of the chat assistant, and what its runs cost.

The model's provider is paid with a key, of Anthropic or of OpenRouter. Whose key that is
`assistant_keys` knows. An account without one of its own runs on Blattomat's, up to the admin's
budget a month. The admin sets the model, the effort and the thinking for everyone, and the
models an account may choose from.

The rest of the app asks two things here: `chosen` and `budget`.
"""

import json
import os
import sqlite3
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from blattwerk.assistant_keys import key_for, opened
from blattwerk.auth import Admin, Assisted
from blattwerk.db import Con

router = APIRouter(prefix="/api")
NO_CONSENT = (
    "Stimm erst zu, dass dein Blatt und deine Nachrichten an den Anbieter des Modells gehen."
)
# The models an admin can offer without typing a name. An admin may also name another: one of
# Anthropic as its id there, one of OpenRouter as "maker/model", its id there.
MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")


NAME = r"(claude-[a-z0-9.-]+|[a-z0-9-]+/[A-Za-z0-9._:-]+)"


ModelName = Annotated[str, Field(max_length=80, pattern=f"^{NAME}?$")]


Effort = Literal["", "low", "medium", "high", "xhigh", "max"]


Thinking = Literal["", "off", "minimal", "low", "medium", "high", "xhigh", "max"]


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


class Agreed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    on: bool


@router.get("/assistant/consent")
def consent(user: Assisted) -> dict:
    """Whether the account agreed that its sheet and its messages go to the model's provider."""
    return {"agreed": bool(user["assistant_agreed"])}


@router.post("/assistant/consent")
def put_consent(body: Agreed, user: Assisted, con: Con) -> dict:
    """The account agrees, or takes that back: no message goes to a provider without it."""
    con.execute(
        "UPDATE users SET assistant_agreed = CASE WHEN ? THEN CURRENT_TIMESTAMP END WHERE id = ?",
        (int(body.on), user["id"]),
    )
    return {"agreed": body.on}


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
        # A key stored under another secret is as good as none, here as on the account's page.
        hint = row["hint"] if opened(con, row["id"]) else None
        accounts.append(
            {
                "id": row["id"],
                "email": row["email"],
                "assistant": bool(row["assistant"]),
                "own": hint is not None,
                "hint": hint or "",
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
