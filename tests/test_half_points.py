"""Half points (#1167): a score box takes 2,5 or 2.5, shows it with a comma on the sheet and in the
PDF, and the sheet's total adds it."""

from playwright.sync_api import expect
from test_one_point import printed, words
from test_score_many import PANEL_SCORE, maxes
from ui import box, pick, user


def test_a_half_point_typed_with_a_comma_or_a_dot_is_kept_shown_and_printed(editor, server):
    client = user()
    page = editor(
        box("t", "points", {"max": 20, "total": True}),
        box("a", "points", {"max": 10}, y=60, z=2),
        box("b", "points", {"max": 10}, y=90, z=3),
        client=client,
    )
    pick(page, "a")
    field = page.locator(PANEL_SCORE)
    field.fill("2,5")
    field.press("Enter")
    expect(words(page, "a")).to_have_text("/ 2,5 Punkte")
    pick(page, "b")
    field.fill("4.5")
    field.press("Enter")
    expect(words(page, "b")).to_have_text("/ 4,5 Punkte")
    expect(field).to_have_value("4,5")
    expect(words(page, "t")).to_have_text("/ 7 Punkte")
    assert maxes(page, client) == {"t": 7, "a": 2.5, "b": 4.5}
    text = printed(page, client, server)
    assert "/ 2,5 Punkte" in text and "/ 4,5 Punkte" in text


def test_a_score_of_nought_or_three_places_leaves_the_old_one(editor):
    client = user()
    page = editor(box("a", "points", {"max": 10}), client=client)
    pick(page, "a")
    field = page.locator(PANEL_SCORE)
    for typed in ("0", "1,255"):
        field.fill(typed)
        field.press("Enter")
        expect(field).to_have_value("10")
    assert maxes(page, client) == {"a": 10}


def test_minus_takes_a_point_off_a_half_point_box_and_stops_above_nought(editor):
    client = user()
    page = editor(box("a", "points", {"max": 1.5}), client=client)
    pick(page, "a")
    page.get_by_label("Ein Punkt weniger", exact=True).click()
    expect(words(page, "a")).to_have_text("/ 0,5 Punkte")
    page.get_by_label("Ein Punkt weniger", exact=True).click()
    expect(words(page, "a")).to_have_text("/ 0,5 Punkte")
    assert maxes(page, client) == {"a": 0.5}
