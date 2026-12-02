"""The chat assistant on the Konto page and on the admin page: the key, the model, the use."""

import pytest
from playwright.sync_api import expect
from test_admin import admin
from ui import sheet, user

from blattwerk import db

OWN = "sk-ant-api03-" + "a" * 40 + "WXYZ"
ROUTED = "sk-or-v1-" + "b" * 40 + "QRST"


def allow(client):
    con = db.open_db()
    con.execute(
        "UPDATE users SET assistant = 1, assistant_agreed = CURRENT_TIMESTAMP WHERE id = ?",
        (client.get("/api/me").json()["id"],),
    )
    con.close()
    return client


def ran(client, cost, own=0):
    """One finished run of the account: 1000 tokens read, 600 of them from the cache."""
    made = sheet(client, [])
    me = client.get("/api/me").json()["id"]
    con = db.open_db()
    thread = con.execute(
        "INSERT INTO chat_threads (user_id, sheet_id, title) VALUES (?, ?, 'Hallo')",
        (me, made["id"]),
    ).lastrowid
    con.execute(
        "INSERT INTO chat_runs (thread_id, user_id, sheet_id, state, ask, base, base_version,"
        " requests, input_tokens, cache_read_tokens, output_tokens, cost, own_key)"
        " VALUES (?, ?, ?, 'closed', 'Hallo', '{}', 1, 2, 1000, 600, 200, ?, ?)",
        (thread, me, made["id"], cost, own),
    )
    con.close()


@pytest.fixture
def opened(browser, server, monkeypatch):
    """Opens a path for the given client and gives its page."""
    monkeypatch.setenv("BLATTWERK_KEYS_SECRET", "ein-langes-geheimnis-fuer-den-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    contexts = []

    def start(client, path):
        context = browser.new_context(timezone_id="Europe/Berlin")
        contexts.append(context)
        context.add_cookies(
            [{"name": "session", "value": client.cookies["session"], "url": server}]
        )
        page = context.new_page()
        page.goto(f"{server}{path}")
        return page

    yield start
    for context in contexts:
        context.close()


def test_konto_has_no_assistant_card_without_the_switch(opened):
    page = opened(user(), "/konto")
    expect(page.get_by_text("Zugang für Claude")).to_be_visible()
    expect(page.get_by_text("Assistent", exact=True)).to_have_count(0)


def test_teacher_sets_and_removes_her_own_key(opened):
    teacher = allow(user())
    page = opened(teacher, "/konto")
    expect(page.get_by_text("Du nutzt den Schlüssel von Blattomat.")).to_be_visible()
    field = page.get_by_label("Eigenen Schlüssel eintragen")
    field.fill("mein-passwort")
    page.get_by_role("button", name="Schlüssel speichern").click()
    expect(page.get_by_text("Das ist kein Schlüssel von Anthropic oder OpenRouter")).to_be_visible()
    assert teacher.get("/api/assistant/key").json()["own"] is False

    field.fill(OWN)
    field.press("Enter")
    expect(page.get_by_text("Dein Schlüssel von Anthropic")).to_be_visible()
    expect(page.get_by_text("WXYZ")).to_be_visible()
    # The key itself is nowhere on the page, and the field is empty again.
    expect(page.get_by_label("Anderen Schlüssel eintragen")).to_have_value("")
    assert OWN not in page.content()

    page.get_by_role("button", name="Entfernen").click()
    expect(page.get_by_text("Du nutzt den Schlüssel von Blattomat.")).to_be_visible()
    assert teacher.get("/api/assistant/key").json()["own"] is False


def test_teacher_chooses_a_model_and_an_effort_from_the_admins_list(opened):
    boss, teacher = admin(), allow(user())
    listed = ["claude-sonnet-5-5", "claude-haiku-5-5", "google/gemini-3-pro"]
    assert boss.put("/api/admin/assistant/settings", json={"models": listed}).status_code == 200
    page = opened(teacher, "/konto")
    model = page.get_by_label("Modell", exact=True)
    # A key of Anthropic cannot pay a model of OpenRouter: it is not on the list.
    expect(model.get_by_role("option")).to_have_text(
        ["Vorgabe", "claude-sonnet-5-5", "claude-haiku-5-5"]
    )
    expect(page.get_by_text("Gerade antwortet claude-opus-5-5.")).to_be_visible()
    model.select_option("claude-haiku-5-5")
    expect(page.get_by_text("Gerade antwortet claude-haiku-5-5.")).to_be_visible()
    page.get_by_label("Aufwand").select_option("Hoch")
    expect(page.get_by_label("Aufwand")).to_have_value("high")
    mine = teacher.get("/api/assistant/settings").json()
    assert (mine["model"], mine["effort"]) == ("claude-haiku-5-5", "high")


def test_teacher_sees_what_she_used(opened):
    teacher = allow(user())
    ran(teacher, 0.25)
    ran(teacher, 1.0, own=1)
    page = opened(teacher, "/konto")
    stats = page.get_by_label("Verbrauch in diesem Monat")
    expect(stats).to_contain_text("1,25 $")
    expect(stats).to_contain_text("Anfragen2")
    expect(stats).to_contain_text("60 %")
    # No budget is set: the card says nothing of one.
    expect(page.get_by_text("Auf dem Schlüssel von Blattomat hast du")).to_have_count(0)
    con = db.open_db()
    con.execute("INSERT INTO assistant_settings (user_id, budget) VALUES (0, 2)")
    con.close()
    page.reload()
    # Only what Blattomat's key paid counts: the run on her own key does not.
    expect(page.get_by_text("hast du 0,25 $ von 2,00 $ verbraucht.")).to_be_visible()
    page.get_by_text("Die letzten 30 Tage").click()
    expect(page.get_by_role("row", name="Seit Beginn")).to_contain_text("1,25 $")


def test_admin_sets_the_defaults_and_the_list(opened):
    boss = admin()
    page = opened(boss, "/admin")
    page.get_by_label("Modell mit einem Schlüssel von Anthropic").fill("claude-sonnet-5-5")
    page.get_by_label("Aufwand").select_option("Mittel")
    page.get_by_label("Nachdenken").select_option("Aus")
    page.get_by_role("checkbox", name="claude-haiku-5-5").check()
    page.get_by_label("Guthaben je Konto und Monat, in US-Dollar").fill("2,50")
    more = page.get_by_label("Weitere Modelle, eins je Zeile")
    more.fill("gemini drei")
    page.get_by_role("button", name="Speichern", exact=True).click()
    expect(page.get_by_text("„gemini“ ist kein Name eines Modells.")).to_be_visible()
    more.fill("google/gemini-3-pro")
    page.get_by_role("button", name="Speichern", exact=True).click()
    expect(page.get_by_text("Gespeichert.")).to_be_visible()
    got = boss.get("/api/admin/assistant/settings").json()
    assert got["model"] == "claude-sonnet-5-5"
    assert got["budget"] == 2.5
    assert (got["effort"], got["thinking"]) == ("medium", "off")
    assert got["models"] == ["claude-haiku-5-5", "google/gemini-3-pro"]
    # A reload shows what was saved.
    page.reload()
    expect(page.get_by_role("checkbox", name="claude-haiku-5-5")).to_be_checked()
    expect(page.get_by_label("Weitere Modelle, eins je Zeile")).to_have_value("google/gemini-3-pro")


def test_admin_sees_everyones_use_and_sets_a_key_for_an_account(opened):
    boss = admin()
    teacher = allow(user("lehrerin@example.com"))
    ran(teacher, 0.5)
    ran(allow(boss), 2.0)
    page = opened(boss, "/admin")
    expect(page.get_by_label("Verbrauch aller Konten in diesem Monat")).to_contain_text("2,50 $")
    row = page.get_by_role("row", name="lehrerin@example.com")
    expect(row).to_contain_text("Schlüssel von Blattomat")
    expect(row).to_contain_text("0,50 $")

    page.get_by_role("button", name="Schlüssel setzen für lehrerin@example.com").click()
    field = page.get_by_label("Schlüssel für lehrerin@example.com", exact=True)
    expect(field).to_be_focused()
    field.fill(ROUTED)
    field.press("Enter")
    expect(row).to_contain_text("eigener Schlüssel, endet auf QRST")
    assert teacher.get("/api/assistant/key").json()["provider"] == "openrouter"

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Schlüssel entfernen für lehrerin@example.com").click()
    expect(row).to_contain_text("Schlüssel von Blattomat")
    assert teacher.get("/api/assistant/key").json()["own"] is False


def test_teacher_takes_her_consent_back_on_the_konto_page(opened):
    teacher = allow(user())
    page = opened(teacher, "/konto")
    page.get_by_role("button", name="Zustimmung zurückziehen").click()
    expect(page.get_by_text("Du hast noch nicht zugestimmt")).to_be_visible()
    assert teacher.get("/api/assistant/consent").json() == {"agreed": False}


def test_admin_sets_blattomats_key_on_the_page_with_no_word_to_the_server(opened, monkeypatch):
    # A server as it is deployed: it names neither a key nor a secret.
    boss = admin()
    teacher = allow(user())
    page = opened(boss, "/admin")
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    monkeypatch.delenv("BLATTWERK_KEYS_SECRET")
    page.reload()
    expect(page.get_by_text("Noch ist keiner gesetzt")).to_be_visible()
    assert teacher.get("/api/assistant/key").json()["server"] is False

    field = page.get_by_label("Schlüssel für Blattomat eintragen", exact=True)
    field.fill("kein Schlüssel")
    field.press("Enter")
    expect(page.get_by_text("Das ist kein Schlüssel von Anthropic oder OpenRouter")).to_be_visible()
    field.fill(OWN)
    field.press("Enter")
    # The row of the key, not the label of the model's field below, which has the same words.
    expect(page.locator("ul.rows").get_by_text("Schlüssel von Anthropic")).to_be_visible()
    expect(page.get_by_text("WXYZ")).to_be_visible()
    expect(page.get_by_label("Anderen Schlüssel für Blattomat eintragen")).to_have_value("")
    assert teacher.get("/api/assistant/key").json()["server"] is True

    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="Entfernen", exact=True).click()
    expect(page.get_by_text("Noch ist keiner gesetzt")).to_be_visible()
    assert teacher.get("/api/assistant/key").json()["server"] is False
