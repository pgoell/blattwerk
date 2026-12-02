"""The keys that pay the chat assistant's runs.

The model's provider is paid with a key, of Anthropic or of OpenRouter. An account may bring its
own, or an admin sets one for it. An account without one runs on Blattomat's key: the one the
admin stored on the admin page, or else the server's ``ANTHROPIC_API_KEY`` or
``OPENROUTER_API_KEY``.

A stored key is encrypted and never shown again, only its last four characters. The secret that
encrypts is ``BLATTWERK_KEYS_SECRET`` where the server names one. Where it does not, the server
makes one on first use and keeps it in a file beside the database, so that a key can be set on
the pages alone. The file is not in the database: a copy of the database alone opens no key.

The rest of the app asks one thing: `key_for`.
"""

import base64
import contextlib
import hashlib
import os
import secrets
import sqlite3

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from blattwerk import db
from blattwerk.auth import Admin, Assisted
from blattwerk.db import Con, Id

router = APIRouter(prefix="/api")
NO_KEY = "Für den Assistenten fehlt ein Schlüssel. Trag deinen unter Konto ein."
NO_SECRET = "Schlüssel lassen sich auf diesem Server nicht speichern."
# The server's own keys, in the order they are tried where the admin stored none.
SERVER_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "openrouter": "OPENROUTER_API_KEY"}
# Stands for Blattomat where an account's id is asked. No account has this id.
HOUSE = 0


def table(user_id: int) -> str:
    """Where the key lies: an account's with the accounts', Blattomat's one in a table of its
    own, since it belongs to no account."""
    return "assistant_house_key" if user_id == HOUSE else "assistant_keys"


class NewKey(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A key says whose it is: Anthropic's begin with sk-ant-, OpenRouter's with sk-or-.
    key: str = Field(min_length=20, max_length=300, pattern=r"^sk-(ant|or)-[A-Za-z0-9_-]+$")


def provider_of(key: str) -> str:
    return "openrouter" if key.startswith("sk-or-") else "anthropic"


def secret() -> str:
    """The server's named secret, or the one it made itself and keeps beside the database."""
    named = os.environ.get("BLATTWERK_KEYS_SECRET", "").strip()
    if len(named) >= 16:
        return named
    path = db.DATA_DIR / "keys.secret"
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        # Written whole under another name and then given its name, so that no request ever
        # reads a file half made. Of two requests that both find none, one's link holds, and
        # both read that one.
        draft = db.DATA_DIR / f"keys.secret.{secrets.token_hex(8)}"
        handle = os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "w") as file:
            file.write(secrets.token_urlsafe(32))
        with contextlib.suppress(FileExistsError):
            os.link(draft, path)
        draft.unlink()
    made = path.read_text().strip()
    if len(made) < 16:
        # Not what this wrote. Better no stored key than one under a secret anyone can guess.
        raise HTTPException(503, NO_SECRET)
    return made


def vault() -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret().encode()).digest()))


def opened(con: sqlite3.Connection, user_id: int) -> tuple[str, str] | None:
    """The stored key of the account, or of Blattomat for `HOUSE`, and its provider."""
    row = con.execute(
        f"SELECT provider, secret FROM {table(user_id)} WHERE user_id = ?", (user_id,)
    ).fetchone()
    if row:
        # Stored under another secret: as good as none.
        with contextlib.suppress(InvalidToken):
            return vault().decrypt(row["secret"].encode()).decode(), row["provider"]
    return None


def key_for(con: sqlite3.Connection, user: sqlite3.Row) -> tuple[str, str, bool]:
    """The key that pays a run of the account, its provider, and whether it is the account's."""
    if own := opened(con, user["id"]):
        return *own, True
    if house := opened(con, HOUSE):
        return *house, False
    for provider, name in SERVER_KEYS.items():
        server = os.environ.get(name, "").strip()
        if server:
            return server, provider, False
    raise HTTPException(503, NO_KEY)


def key_view(con: sqlite3.Connection, user_id: int) -> dict:
    """What may be known of a stored key: whose it is, and its last four characters. A key that
    the server's secret no longer opens pays no run, so it is shown as none."""
    row = (
        opened(con, user_id)
        and con.execute(
            f"SELECT provider, hint, created FROM {table(user_id)} WHERE user_id = ?", (user_id,)
        ).fetchone()
    )
    named = any(os.environ.get(name, "").strip() for name in SERVER_KEYS.values())
    return {
        "own": bool(row),
        "provider": row["provider"] if row else "",
        "hint": row["hint"] if row else "",
        "since": row["created"] if row else None,
        # Without a key of its own the account runs on Blattomat's, where there is one.
        "server": bool(opened(con, HOUSE)) or named,
        # For the admin's page: the server names a key of its own, used where none is stored.
        "named": named,
    }


def set_key(con: sqlite3.Connection, user_id: int, key: str, by: int) -> dict:
    sealed = vault().encrypt(key.encode()).decode()
    con.execute(
        f"INSERT INTO {table(user_id)} (user_id, provider, secret, hint, set_by)"
        " VALUES (?, ?, ?, ?, ?) ON CONFLICT (user_id) DO UPDATE SET provider = excluded.provider,"
        " secret = excluded.secret, hint = excluded.hint, set_by = excluded.set_by,"
        " created = CURRENT_TIMESTAMP",
        (user_id, provider_of(key), sealed, key[-4:], by),
    )
    return key_view(con, user_id)


def drop_key(con: sqlite3.Connection, user_id: int) -> dict:
    con.execute(f"DELETE FROM {table(user_id)} WHERE user_id = ?", (user_id,))
    return key_view(con, user_id)


@router.get("/assistant/key")
def own_key(user: Assisted, con: Con) -> dict:
    return key_view(con, user["id"])


@router.put("/assistant/key")
def put_key(body: NewKey, user: Assisted, con: Con) -> dict:
    return set_key(con, user["id"], body.key, user["id"])


@router.delete("/assistant/key")
def delete_key(user: Assisted, con: Con) -> dict:
    return drop_key(con, user["id"])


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
    return drop_key(con, user_id)


@router.get("/admin/assistant/key")
def house_key(admin: Admin, con: Con) -> dict:
    return key_view(con, HOUSE)


@router.put("/admin/assistant/key")
def put_house_key(body: NewKey, admin: Admin, con: Con) -> dict:
    return set_key(con, HOUSE, body.key, admin["id"])


@router.delete("/admin/assistant/key")
def delete_house_key(admin: Admin, con: Con) -> dict:
    return drop_key(con, HOUSE)
