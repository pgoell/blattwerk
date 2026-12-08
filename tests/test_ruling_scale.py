"""A Lineatur's text can be made larger or smaller: its lines grow and shrink with the letters."""

from playwright.sync_api import expect
from ui import at, box, pick, saved, user

BIGGER = "Schrift und Zeilen größer"
SMALLER = "Schrift und Zeilen kleiner"


def lined(kind="l2", rows=2, **props):
    row = {"l1": 20, "l2": 16, "l3": 11.5, "l4": 10, "lines": 8}[kind]
    return box(
        "l", "ruling", {"kind": kind, "color": "#222222", "text": "Mama", **props}, h=rows * row
    )


def font_px(page):
    return page.evaluate(
        "() => parseFloat(getComputedStyle(document.querySelector('.block[data-id=\"l\"] .written')).fontSize)"
    )


def test_bigger_grows_the_letters_and_the_rows_together(editor):
    """Each press is a tenth more: the rows keep their number, each row and the letters a tenth larger."""
    client = user()
    page = editor(lined(), client=client)
    pick(page, "l")
    before = font_px(page)
    page.get_by_label(BIGGER).click()
    page.get_by_label(BIGGER).click()
    expect(page.get_by_text("Größe 120 %")).to_be_visible()
    stored = saved(page, client)[0]
    assert stored["props"]["scale"] == 1.2
    assert abs(stored["h"] - 2 * 16 * 1.2) < 0.01, stored["h"]
    assert abs(font_px(page) / before - 1.2) < 0.01


def test_smaller_shrinks_them_and_back_to_100_leaves_no_scale(editor):
    """Smaller goes the other way; at 100 % the block stores no scale and has its kind's own rows."""
    client = user()
    page = editor(lined(scale=1.1, rows=2) | {"h": 2 * 16 * 1.1}, client=client)
    pick(page, "l")
    expect(page.get_by_text("Größe 110 %")).to_be_visible()
    page.get_by_label(SMALLER).click()
    expect(page.get_by_text("Größe 100 %")).to_be_visible()
    stored = saved(page, client)[0]
    assert "scale" not in stored["props"], stored["props"]
    assert abs(stored["h"] - 32) < 0.01, stored["h"]


def test_the_ends_of_the_range_turn_their_button_off(editor):
    page = editor(lined(scale=2) | {"h": 2 * 16 * 2})
    pick(page, "l")
    expect(page.get_by_label(BIGGER)).to_be_disabled()
    expect(page.get_by_label(SMALLER)).to_be_enabled()


def test_one_undo_takes_the_size_and_the_height_back(editor):
    page = editor(lined())
    pick(page, "l")
    page.get_by_label(BIGGER).click()
    expect(page.get_by_text("Größe 110 %")).to_be_visible()
    page.keyboard.press("Control+z")
    expect(page.get_by_text("Größe 100 %")).to_be_visible()
    expect(page.get_by_text("2 Zeilen")).to_be_visible()


def test_near_the_foot_it_keeps_the_rows_that_still_fit(editor):
    """A Lineatur that would pass the page's foot keeps fewer rows instead."""
    client = user()
    # Four rows of 16 mm end at 272 mm; at 150 % each row is 24 mm and the foot (282 mm) leaves room for three.
    page = editor(lined(rows=4) | {"y": 208}, client=client)
    pick(page, "l")
    for _ in range(5):
        page.get_by_label(BIGGER).click()
    expect(page.get_by_text("Größe 150 %")).to_be_visible()
    stored = saved(page, client)[0]
    assert abs(stored["h"] - 3 * 24) < 0.01, stored["h"]


def test_a_karo_has_no_size(editor):
    page = editor(box("l", "ruling", {"kind": "k5", "color": "#222222"}, h=15))
    pick(page, "l")
    expect(page.get_by_label("Art der Lineatur")).to_be_visible()
    expect(page.get_by_label(BIGGER)).to_have_count(0)
    expect(at(page, "l")).to_be_visible()
