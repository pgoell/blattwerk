"""The assistant's drawer in the editor: a message, the proposal on the sheet, her yes and no."""

import asyncio
import json

import pytest
from assistant_kit import scripted
from playwright.sync_api import expect
from pydantic_ai.models.function import DeltaToolCall, FunctionModel
from ui import TEXT, at, box, user

from blattwerk import assistant_account, assistant_agent, db

NEW = {"type": "text", "page": 1, "x": 20, "y": 150, "props": {"text": "Neu"}}


def version(results):
    return json.loads(results[-1].model_response_str())["version"]


def edit():
    """A run that changes block a, adds a block and removes block c, in two groups."""
    return scripted(
        ("get_sheet", {}),
        lambda r: (
            "update_block",
            {"block_id": "a", "version": version(r), "props": {"text": "Minus"}},
        ),
        lambda r: ("add_block", {**NEW, "version": version(r)}),
        lambda r: ("delete_block", {"block_id": "c", "version": version(r)}),
        lambda r: (
            "answer",
            {
                "text": "Aus Hallo ist Minus geworden.",
                "groups": [
                    {
                        "name": "Minus statt Hallo",
                        "blocks": ["a", json.loads(r[-2].model_response_str())["block"]["id"]],
                    },
                    {"name": "Weg damit", "blocks": ["c"]},
                ],
            },
        ),
    )[0]


@pytest.fixture
def chat(editor, monkeypatch):
    """The editor of a teacher with the assistant, its drawer open, on a sheet of three texts."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def start(model, agreed=True, **more):
        monkeypatch.setattr(assistant_agent, "model", lambda *paid: model)
        teacher = user()
        con = db.open_db()
        con.execute(
            "UPDATE users SET assistant = 1, assistant_agreed = ? WHERE id = ?",
            ("2026-12-02 10:00:00" if agreed else None, teacher.get("/api/me").json()["id"]),
        )
        con.close()
        page = editor(
            box("a", "text", TEXT),
            box("b", "text", {**TEXT, "text": "Bleibt"}, z=2),
            box("c", "text", {**TEXT, "text": "Geht"}, z=3),
            client=teacher,
            **more,
        )
        page.get_by_role("button", name="Assistent", exact=True).click()
        return page, teacher

    return start


def stored(teacher):
    (listed,) = teacher.get("/api/sheets").json()
    doc = teacher.get(f"/api/sheets/{listed['id']}").json()["doc"]
    return {b["id"]: b["props"].get("text") for b in doc["pages"][0]["blocks"]}


def ask(page, text, ends=True):
    """Sends `text` and, with `ends`, waits for the run to end: Stopp stands in the form from the key press to
    the stream's last event. A run starts a Node child for the tools, which takes seconds on a busy machine."""
    field = page.get_by_label("Nachricht an den Assistenten")
    field.fill(text)
    field.press("Enter")
    if ends:
        expect(page.get_by_role("button", name="Stopp")).to_have_count(0, timeout=60_000)


def test_no_button_without_the_switch(editor):
    page = editor(box("a", "text", TEXT))
    expect(page.get_by_role("button", name="Assistent", exact=True)).to_have_count(0)


def test_a_proposal_lies_over_the_sheet_and_all_of_it_is_taken_as_one_step(chat):
    page, teacher = chat(edit())
    ask(page, "Mach Minus daraus.")
    expect(page.get_by_text("Aus Hallo ist Minus geworden.")).to_be_visible()
    card = page.get_by_role("region", name="Vorschlag")
    expect(card).to_contain_text("Vorschlag: 3 Änderungen")
    # The sheet shows the proposal: the changed text, the new block, and the one to go still there.
    expect(at(page, "a")).to_have_text("Minus")
    expect(page.locator(".block[data-id]")).to_have_count(4)
    expect(page.locator(".prop.changed")).to_have_count(1)
    expect(page.locator(".prop.added")).to_have_count(1)
    expect(page.locator(".prop.removed")).to_have_count(1)
    # Nothing of it is saved, and the sheet takes no press.
    assert stored(teacher) == {"a": "Hallo", "b": "Bleibt", "c": "Geht"}
    expect(page.get_by_role("button", name="Rückgängig")).to_be_disabled()

    card.get_by_role("button", name="Alle übernehmen").click()
    expect(card).to_have_count(0)
    expect(page.locator(".prop")).to_have_count(0)
    expect(at(page, "a")).to_have_text("Minus")
    expect(at(page, "c")).to_have_count(0)
    expect(page.get_by_text("Gespeichert", exact=True)).to_be_visible()
    assert stored(teacher) == {"a": "Minus", "b": "Bleibt", stored(teacher).popitem()[0]: "Neu"}
    # One undo takes all of it back.
    page.get_by_role("button", name="Rückgängig").click()
    expect(at(page, "a")).to_have_text("Hallo")
    expect(at(page, "c")).to_have_text("Geht")
    expect(page.locator(".block[data-id]")).to_have_count(3)


def test_yes_and_no_per_group_and_per_block(chat):
    page, teacher = chat(edit())
    ask(page, "Mach Minus daraus.")
    card = page.get_by_role("region", name="Vorschlag")
    # No to the group that removes c, on the sheet itself: its mark goes pale and c stays.
    page.locator('.prop[data-mark="c"]').get_by_role("button", name="Verwerfen: Text").click()
    expect(card).to_contain_text("2 offen")
    expect(card.locator(".said.no")).to_have_text("verworfen")
    # The first group opened: yes to the changed text, no to the new block.
    card.get_by_role("button", name="Minus statt Hallo: Blöcke zeigen").click()
    rows = card.locator(".one")
    expect(rows).to_have_count(2)
    rows.nth(0).get_by_role("button", name="Übernehmen: Text").click()
    expect(page.locator('.prop[data-mark="a"]')).to_have_class("prop changed yes")
    rows.nth(1).get_by_role("button", name="Verwerfen: Text").click()
    # With the last one decided the proposal ends.
    expect(card).to_have_count(0)
    expect(
        page.get_by_text("Übernommen. Rückgängig in der Leiste nimmt es zurück.")
    ).to_be_visible()
    expect(page.locator(".block[data-id]")).to_have_count(3)
    expect(page.get_by_text("Gespeichert", exact=True)).to_be_visible()
    assert stored(teacher) == {"a": "Minus", "b": "Bleibt", "c": "Geht"}


def test_all_refused_leaves_the_sheet_and_a_reload_finds_an_open_proposal(chat):
    page, teacher = chat(edit())
    ask(page, "Mach Minus daraus.")
    card = page.get_by_role("region", name="Vorschlag")
    expect(card).to_be_visible()
    # She leaves and comes back: the proposal lies over the sheet again, with its chat.
    page.reload()
    expect(card).to_be_visible()
    expect(page.get_by_text("Mach Minus daraus.")).to_be_visible()
    expect(page.locator(".prop")).to_have_count(3)
    card.get_by_role("button", name="Alle verwerfen").click()
    expect(page.get_by_text("Verworfen. Das Blatt ist wie zuvor.")).to_be_visible()
    expect(at(page, "a")).to_have_text("Hallo")
    assert stored(teacher) == {"a": "Hallo", "b": "Bleibt", "c": "Geht"}
    page.reload()
    expect(page.locator('main.editor[data-ready="1"]')).to_be_visible()
    expect(card).to_have_count(0)


def test_a_question_is_answered_with_its_steps_folded(chat):
    model = scripted(
        ("read_doc", {"path": "teacher-does.md"}),
        ("answer", {"text": "Mit dem Pfeil neben Herunterladen.", "groups": []}),
    )[0]
    page, _ = chat(model)
    ask(page, "Wie drucke ich die Lösungen?")
    expect(page.get_by_text("Mit dem Pfeil neben Herunterladen.")).to_be_visible()
    steps = page.locator(".steps")
    expect(steps.locator("summary")).to_contain_text("1 Schritt")
    expect(steps.get_by_text("Anleitung gelesen")).to_be_hidden()
    steps.locator("summary").click()
    expect(steps.get_by_text("Anleitung gelesen")).to_be_visible()
    expect(page.get_by_role("region", name="Vorschlag")).to_have_count(0)
    # The sheet is hers again.
    at(page, "a").click()
    expect(at(page, "a")).to_have_class("block sel")


def test_commands_and_earlier_chats(chat):
    model = scripted(*[("answer", {"text": "Gern.", "groups": []})] * 1)[0]
    page, _ = chat(model)
    field = page.get_by_label("Nachricht an den Assistenten")
    field.fill("/")
    expect(page.get_by_role("listbox", name="Befehle").get_by_role("option")).to_have_count(6)
    field.fill("/hi")
    field.press("Enter")
    expect(page.get_by_text("/neu: Neuen Chat beginnen")).to_be_visible()
    ask(page, "Sag Hallo.")
    expect(page.get_by_text("Gern.")).to_be_visible()
    ask(page, "/neu")
    expect(page.get_by_text("Gern.")).to_have_count(0)
    page.get_by_role("button", name="Frühere Chats").click()
    page.get_by_role("button", name="Sag Hallo.").first.click()
    expect(page.get_by_text("Gern.")).to_be_visible()
    ask(page, "/leeren")
    expect(page.get_by_text("Gern.")).to_have_count(0)
    page.get_by_role("button", name="Frühere Chats").click()
    expect(page.get_by_text("Noch keiner.")).to_be_visible()


def test_the_sheet_rests_while_a_proposal_is_open(chat):
    page, teacher = chat(edit())
    ask(page, "Mach Minus daraus.")
    expect(page.get_by_role("region", name="Vorschlag")).to_be_visible()
    # A press on a block picks nothing, and no key changes the sheet.
    at(page, "b").click(force=True)
    expect(page.locator(".block.sel")).to_have_count(0)
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    expect(page.locator(".block[data-id]")).to_have_count(4)
    expect(page.get_by_label("Nachricht an den Assistenten")).to_be_disabled()
    assert stored(teacher) == {"a": "Hallo", "b": "Bleibt", "c": "Geht"}


def test_stopp_ends_a_run_and_the_sheet_is_hers_again(chat):
    async def stream(messages, info):
        await asyncio.sleep(60)
        yield {0: DeltaToolCall(name="get_sheet", json_args="{}", tool_call_id="c1")}

    page, _ = chat(FunctionModel(stream_function=stream))
    ask(page, "Mach etwas Langes.", ends=False)
    expect(page.locator(".steps [role=status]")).to_be_visible()
    page.get_by_role("button", name="Stopp").click()
    expect(page.get_by_text("Gestoppt. Das Blatt ist wie zuvor.")).to_be_visible()
    expect(page.get_by_role("button", name="Senden")).to_be_visible()
    at(page, "a").click()
    expect(at(page, "a")).to_have_class("block sel")


def test_a_refusal_is_said_in_the_chat(chat, monkeypatch):
    page, _ = chat(scripted()[0])
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    ask(page, "Hallo")
    expect(page.get_by_role("alert").filter(has_text=assistant_account.NO_KEY)).to_be_visible()
    expect(page.get_by_role("button", name="Senden")).to_be_visible()


def test_an_admin_sees_cost_and_context_and_a_teacher_does_not(chat):
    answer = scripted(*[("answer", {"text": "Gern.", "groups": []})] * 2)[0]
    page, _ = chat(answer)
    ask(page, "Hallo")
    expect(page.get_by_text("Gern.")).to_be_visible()
    expect(page.locator(".gauge")).to_have_count(0)
    con = db.open_db()
    con.execute("UPDATE users SET admin = 1")
    con.execute("UPDATE chat_runs SET cost = 0.0123")
    con.close()
    page.reload()
    page.get_by_role("button", name="Assistent", exact=True).click()
    page.get_by_role("button", name="Frühere Chats").click()
    page.get_by_role("button", name="Hallo").first.click()
    gauge = page.locator(".gauge")
    expect(gauge).to_contain_text("0,01 $")
    gauge.click()
    box = page.get_by_role("region", name="Kosten und Kontext")
    expect(box).to_contain_text("in 1 Anfrage dieses Chats")
    expect(box.get_by_role("listitem")).to_have_count(5)
    expect(box).to_contain_text("Anleitung")


def test_no_message_goes_before_she_agrees_and_she_can_take_it_back(chat):
    model = scripted(("answer", {"text": "Gern.", "groups": []}))[0]
    page, teacher = chat(model, agreed=False)
    field = page.get_by_label("Nachricht an den Assistenten")
    expect(field).to_be_disabled()
    # The server holds the same line: a message sent past the drawer is refused.
    (listed,) = teacher.get("/api/sheets").json()
    body = {"text": "Hallo", "version": listed["version"]}
    assert teacher.post(f"/api/sheets/{listed['id']}/chat", json=body).status_code == 403
    expect(page.get_by_role("link", name="Datenschutz, Abschnitt 10")).to_have_attribute(
        "href", "/datenschutz#assistent"
    )
    page.get_by_role("button", name="Einverstanden").click()
    expect(field).to_be_enabled()
    ask(page, "Hallo")
    expect(page.get_by_text("Gern.")).to_be_visible()
    assert teacher.get("/api/assistant/consent").json() == {"agreed": True}
    assert teacher.post("/api/assistant/consent", json={"on": False}).json() == {"agreed": False}
    assert teacher.post(f"/api/sheets/{listed['id']}/chat", json=body).status_code == 403
