"""Sheets: a title and the sheet document, saved per user."""

import json
import sqlite3
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, model_validator

from blattwerk import pictures
from blattwerk.auth import Teacher
from blattwerk.billing import allow_new
from blattwerk.db import Con, Id, Whole
from blattwerk.schema import check, refuse_any_fault

router = APIRouter(prefix="/api")

Title = Annotated[str, Field(min_length=1, max_length=80)]


class Sheet(BaseModel):
    title: Title
    doc: dict


class Change(BaseModel):
    title: Title | None = None
    doc: dict | None = None
    # The version the document was based on. A rename brings neither.
    version: Whole | None = None

    @model_validator(mode="after")
    def doc_has_version(self) -> Change:
        if self.doc is not None and self.version is None:
            raise ValueError("a doc needs the version it was based on")
        return self


# Each answer names the user it was served for: `user_id` in a sheet, `X-User` beside a 404. A
# window may hold another account than the session's, after a login in another tab.
COLUMNS = "id, user_id, title, doc, version, updated"


def missing(user: sqlite3.Row) -> HTTPException:
    return HTTPException(404, headers={"X-User": str(user["id"])})


def public(row: sqlite3.Row | None, user: sqlite3.Row) -> dict:
    # Someone else's sheet is as missing as one that never was.
    if not row:
        raise missing(user)
    return {**row, "doc": json.loads(row["doc"])}


@router.get("/sheets")
def sheets(user: Teacher, con: Con) -> list[dict]:
    rows = con.execute(
        # The assistant's copy of a sheet is no sheet of the teacher's list.
        f"SELECT {COLUMNS} FROM sheets WHERE user_id = ?"
        " AND id NOT IN (SELECT sheet_id FROM chat_drafts) ORDER BY updated DESC, id DESC",
        (user["id"],),
    )
    return [public(row, user) for row in rows]


@router.post("/sheets")
def create(body: Sheet, user: Teacher, con: Con, strict: bool = False) -> dict:
    check(body.doc)
    if strict:
        refuse_any_fault(body.doc)
    allow_new(con, user)
    pictures.touch(user["id"], body.doc)
    return public(
        con.execute(
            f"INSERT INTO sheets (user_id, title, doc) VALUES (?, ?, ?) RETURNING {COLUMNS}",
            (user["id"], body.title, json.dumps(body.doc)),
        ).fetchone(),
        user,
    )


def find(con: sqlite3.Connection, sheet_id: int, user: sqlite3.Row) -> dict:
    return public(
        con.execute(
            f"SELECT {COLUMNS} FROM sheets WHERE id = ? AND user_id = ?", (sheet_id, user["id"])
        ).fetchone(),
        user,
    )


def touch_stored(con: sqlite3.Connection, sheet_id: int, user: sqlite3.Row) -> None:
    """A picture's 30 days count from the save or the delete that takes it off the sheet."""
    row = con.execute(
        "SELECT doc FROM sheets WHERE id = ? AND user_id = ?", (sheet_id, user["id"])
    ).fetchone()
    if row:
        pictures.touch(user["id"], json.loads(row["doc"]))


def keep_words(con: sqlite3.Connection, sheet_id: int, user: sqlite3.Row, doc: dict) -> None:
    """A window on a build from before the Lernwörter drops the list it does not know and sends
    a document without one. The stored list then stays. A build that knows them always names
    the list, empty for none, and an empty one is stored as no list."""
    if doc.get("words") == []:
        del doc["words"]
    elif "words" not in doc:
        row = con.execute(
            "SELECT doc FROM sheets WHERE id = ? AND user_id = ?", (sheet_id, user["id"])
        ).fetchone()
        words = row and json.loads(row["doc"]).get("words")
        if words:
            doc["words"] = words


@router.get("/sheets/{sheet_id}")
def sheet(sheet_id: Id, user: Teacher, con: Con) -> dict:
    return find(con, sheet_id, user)


@router.patch("/sheets/{sheet_id}")
def save(sheet_id: Id, body: Change, user: Teacher, con: Con, strict: bool = False) -> dict:
    # Only a new document moves the version on, so a rename from the list neither needs one
    # nor gets in the way of an open editor's next save.
    if body.doc is not None:
        check(body.doc)
        if strict:
            refuse_any_fault(body.doc)
        keep_words(con, sheet_id, user, body.doc)
    doc = body.doc and json.dumps(body.doc)
    if body.doc is not None:
        # Before the document is stored, so no sweep finds a picture it shows old.
        touch_stored(con, sheet_id, user)
        pictures.touch(user["id"], body.doc)
    row = con.execute(
        "UPDATE sheets SET title = coalesce(?1, title), doc = coalesce(?2, doc),"
        " version = version + (?2 IS NOT NULL), updated = CURRENT_TIMESTAMP"
        " WHERE id = ?3 AND user_id = ?4 AND (?2 IS NULL OR version = ?5)"
        f" RETURNING {COLUMNS}",
        (body.title, doc, sheet_id, user["id"], body.version),
    ).fetchone()
    if not row:
        # The sheet is there, so it was saved from somewhere else in the meantime.
        find(con, sheet_id, user)
        raise HTTPException(409)
    if body.doc is not None:
        pictures.sweep(con, user["id"])
    return public(row, user)


@router.post("/sheets/{sheet_id}/duplicate")
def duplicate(sheet_id: Id, user: Teacher, con: Con) -> dict:
    # Missing stays 404. The free count, where one is configured, only refuses a copy that would
    # be a new sheet.
    find(con, sheet_id, user)
    allow_new(con, user)
    # The copy's title stays within the 80 characters a save allows.
    return public(
        con.execute(
            "INSERT INTO sheets (user_id, title, doc)"
            " SELECT user_id, substr(title, 1, 72) || ' (Kopie)', doc FROM sheets"
            f" WHERE id = ? AND user_id = ? RETURNING {COLUMNS}",
            (sheet_id, user["id"]),
        ).fetchone(),
        user,
    )


# Called with a sheet's id just before its owner deletes it, by who has work under way on it.
LEAVING: list[Callable[[sqlite3.Connection, int], None]] = []


@router.delete("/sheets/{sheet_id}")
def delete(sheet_id: Id, user: Teacher, con: Con) -> dict:
    # Hers, or nothing below happens: who listens in LEAVING acts on the sheet's id alone.
    find(con, sheet_id, user)
    touch_stored(con, sheet_id, user)
    for told in LEAVING:
        told(con, sheet_id)
    cur = con.execute("DELETE FROM sheets WHERE id = ? AND user_id = ?", (sheet_id, user["id"]))
    if not cur.rowcount:
        raise missing(user)
    pictures.sweep(con, user["id"])
    return {}
