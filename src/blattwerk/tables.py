"""The database's tables: the script that creates them, and the columns a table gained later."""

import re

# A link with no user is an invite; a link with a user resets that user's password.
# An attempt is one login try, keyed by email or IP.
# AUTOINCREMENT, so a deleted row's id never goes to a later one: a folder is named after its
# account, and a browser may keep an upload under its address for good.
# plan, paid_until and renewal are the account's plan. A database from before them gains the
# columns in ensure_plan: CREATE TABLE IF NOT EXISTS does not add a column.
# toured says that the account has seen the editor's tour, on whatever device.
# assistant says that the account may use the chat assistant. An admin switches it, per account.
# assistant_agreed is when the account agreed that its sheet and its messages go to the model's
# provider, empty while it has not or has taken that back.
USERS = """(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    password TEXT NOT NULL,
    admin INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    plan TEXT NOT NULL DEFAULT 'free',
    paid_until TEXT,
    renewal TEXT NOT NULL DEFAULT 'none',
    toured INTEGER NOT NULL DEFAULT 0,
    assistant INTEGER NOT NULL DEFAULT 0,
    assistant_agreed TEXT
)"""
TEMPLATES = """(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    doc TEXT NOT NULL
)"""
SHEETS = """(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    doc TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
)"""
UPLOADS = """(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    type TEXT NOT NULL
)"""
COUNTED = {"users": USERS, "templates": TEMPLATES, "sheets": SHEETS, "uploads": UPLOADS}
SCHEMA = f"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users {USERS};
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS links (
    token TEXT PRIMARY KEY,
    user_id INTEGER REFERENCES users (id) ON DELETE CASCADE,
    admin INTEGER NOT NULL DEFAULT 0,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    hash TEXT NOT NULL,
    name TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_used TEXT
);
CREATE TABLE IF NOT EXISTS templates {TEMPLATES};
CREATE TABLE IF NOT EXISTS sheets {SHEETS};
CREATE TABLE IF NOT EXISTS uploads {UPLOADS};
-- A link to a frozen copy of one sheet. The token is the link. Deleting the sheet or the
-- account deletes the row, and the link dies with it.
CREATE TABLE IF NOT EXISTS shares (
    token TEXT PRIMARY KEY,
    sheet_id INTEGER NOT NULL UNIQUE REFERENCES sheets (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    doc TEXT NOT NULL,
    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS shares_user ON shares (user_id);
CREATE TABLE IF NOT EXISTS attempts (
    key TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- The folder of a deleted account that would not go. No REFERENCES: its user is gone.
CREATE TABLE IF NOT EXISTS leftovers (
    user_id INTEGER PRIMARY KEY,
    since TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    error TEXT NOT NULL
);
-- A program that registered itself (RFC 7591). Public: it has no secret.
CREATE TABLE IF NOT EXISTS oauth_clients (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    redirect_uris TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- An authorization code, by its hash. Deleted when it is used.
CREATE TABLE IF NOT EXISTS oauth_codes (
    hash TEXT PRIMARY KEY,
    client_id TEXT NOT NULL REFERENCES oauth_clients (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    redirect_uri TEXT NOT NULL,
    challenge TEXT NOT NULL,
    resource TEXT NOT NULL,
    expires TEXT NOT NULL
);
-- A connected program: one teacher's yes to one client, with its current tokens' hashes.
CREATE TABLE IF NOT EXISTS oauth_grants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    client_id TEXT NOT NULL REFERENCES oauth_clients (id) ON DELETE CASCADE,
    code TEXT NOT NULL,
    access_hash TEXT NOT NULL,
    access_expires TEXT NOT NULL,
    refresh_hash TEXT NOT NULL,
    refresh_expires TEXT NOT NULL,
    resource TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_used TEXT
);
-- A provider event, once. The same id again does not move the plan a second time.
CREATE TABLE IF NOT EXISTS billing_events (
    id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    paid_until TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- One school, the teachers who have a seat there, and the copies in its folder. A seat is one
-- school per teacher. The folder keeps the author's name after the account is gone.
CREATE TABLE IF NOT EXISTS schools (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS seats (
    user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    school_id INTEGER NOT NULL REFERENCES schools (id) ON DELETE CASCADE,
    admin INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS folder_sheets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    school_id INTEGER NOT NULL REFERENCES schools (id) ON DELETE CASCADE,
    author_id INTEGER REFERENCES users (id) ON DELETE SET NULL,
    author_name TEXT NOT NULL,
    title TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    doc TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS folder_files (
    entry_id INTEGER NOT NULL REFERENCES folder_sheets (id) ON DELETE CASCADE,
    upload_id INTEGER NOT NULL,
    type TEXT NOT NULL,
    PRIMARY KEY (entry_id, upload_id)
);
-- The chat assistant. A thread is one chat about one sheet: `history` is what the model has
-- seen so far, as pydantic-ai stores its messages. A run is one message of the teacher and the
-- answer to it. While it runs, the model writes to a copy of the sheet, a row of `sheets` that
-- `chat_drafts` marks: a marked row is in no list and counts for no plan. `token` is the hash of
-- the key the tools use for the run, and `base` the sheet as it was when the run began. `cost`
-- is the run's price in US dollars as far as it is known, and `own_key` says that the account's
-- own key paid it, not the server's.
CREATE TABLE IF NOT EXISTS chat_threads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    sheet_id INTEGER NOT NULL REFERENCES sheets (id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    history TEXT NOT NULL DEFAULT '[]',
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS chat_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id INTEGER NOT NULL REFERENCES chat_threads (id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    sheet_id INTEGER NOT NULL REFERENCES sheets (id) ON DELETE CASCADE,
    token TEXT NOT NULL DEFAULT '',
    state TEXT NOT NULL DEFAULT 'running',
    ask TEXT NOT NULL,
    answer TEXT NOT NULL DEFAULT '',
    steps TEXT NOT NULL DEFAULT '[]',
    groups TEXT NOT NULL DEFAULT '[]',
    base TEXT NOT NULL,
    base_version INTEGER NOT NULL,
    provider TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    effort TEXT NOT NULL DEFAULT '',
    requests INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cost REAL,
    own_key INTEGER NOT NULL DEFAULT 0,
    -- What the model had read at the run's last call: the tokens, and the characters of each part.
    context TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    started TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ended TEXT
);
-- An account's own key for a provider of models ("anthropic" or "openrouter"), encrypted with
-- the server's secret. `hint` is its last four characters, the only part ever shown again.
-- `assistant_house_key` is Blattomat's own key, set by an admin: one row, with user_id 0.
CREATE TABLE IF NOT EXISTS assistant_keys (
    user_id INTEGER PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'anthropic',
    secret TEXT NOT NULL,
    hint TEXT NOT NULL,
    set_by INTEGER,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS assistant_house_key (
    user_id INTEGER PRIMARY KEY CHECK (user_id = 0),
    provider TEXT NOT NULL DEFAULT 'anthropic',
    secret TEXT NOT NULL,
    hint TEXT NOT NULL,
    set_by INTEGER,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
-- What the admin set for everyone (the one row with user_id 0) and what an account chose for
-- itself. An empty model, effort or thinking means the default one step up: the admin's for an
-- account, the server's for the admin. `models` is the admin's list of what accounts may choose.
-- A model with a slash, such as "anthropic/claude-sonnet-4.5", is one of OpenRouter; `router_model`
-- is the admin's default for a run that an OpenRouter key pays.
CREATE TABLE IF NOT EXISTS assistant_settings (
    user_id INTEGER PRIMARY KEY,
    model TEXT NOT NULL DEFAULT '',
    router_model TEXT NOT NULL DEFAULT '',
    effort TEXT NOT NULL DEFAULT '',
    thinking TEXT NOT NULL DEFAULT '',
    models TEXT NOT NULL DEFAULT '[]',
    -- The admin's row only: what an account may spend a month on the server's key, in US dollars.
    -- 0 is no limit.
    budget REAL NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS chat_drafts (
    sheet_id INTEGER PRIMARY KEY REFERENCES sheets (id) ON DELETE CASCADE,
    run_id INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_threads_sheet ON chat_threads (sheet_id);
CREATE INDEX IF NOT EXISTS chat_runs_thread ON chat_runs (thread_id);
CREATE INDEX IF NOT EXISTS chat_runs_sheet ON chat_runs (sheet_id);
CREATE INDEX IF NOT EXISTS chat_drafts_run ON chat_drafts (run_id);
CREATE INDEX IF NOT EXISTS seats_school ON seats (school_id);
CREATE INDEX IF NOT EXISTS folder_sheets_school ON folder_sheets (school_id);
CREATE INDEX IF NOT EXISTS folder_files_upload ON folder_files (upload_id);
"""

# Every table the script creates. Read from the script, so a new table is made on the next open.
CREATED = tuple(re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA))


# Added to `users` for a database that already exists. The default fills the rows already there.
PLAN_COLUMNS = (
    ("plan", "TEXT NOT NULL DEFAULT 'free'"),
    ("paid_until", "TEXT"),
    ("renewal", "TEXT NOT NULL DEFAULT 'none'"),
    ("toured", "INTEGER NOT NULL DEFAULT 0"),
    ("assistant", "INTEGER NOT NULL DEFAULT 0"),
    ("assistant_agreed", "TEXT"),
)
