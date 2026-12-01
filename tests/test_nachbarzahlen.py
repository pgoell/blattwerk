"""The Nachbarzahlen block (#1079): its tables, the panel's settings, the answer key and the print.

The numbers are read from the drawing, never pinned: the generator may change.
"""

import pytest
from playwright.sync_api import expect
from test_feed_print import printed, sheet_id
from test_gaps import panel, step
from test_suchsel_print import key_print
from test_words import undo
from ui import at, box, doc, pick, user

from blattwerk import variants

NZ = {"count": 8, "columns": 2, "max": 1000, "kind": "one", "given": "middle", "seed": 7}


def nz(props=None, **more):
    return box("n", "nachbarzahlen", {**NZ, **(props or {})}, w=180, h=44, **more)


def props_of(stored):
    [block] = [b for b in stored["pages"][0]["blocks"] if b["type"] == "nachbarzahlen"]
    return block["props"]


def field(page, label):
    return page.locator(".panel").get_by_label(label, exact=True)


def rows(locator):
    """Each row's three cells as the drawing shows them: the number, or None for an empty cell."""
    return locator.locator("g.row").evaluate_all(
        """rows => rows.map((r) => [...r.children].filter((g) => g.querySelector('rect.cell'))
            .slice(-3).map((g) => { const t = g.querySelector('text'); return t ? Number(t.textContent) : null; }))"""
    )


def test_a_row_shows_its_number_and_the_key_writes_both_neighbours(editor, browser, server):
    page = editor(nz())
    drawing = at(page, "n").locator(".nachbarzahlen")
    expect(drawing.locator("g.table")).to_have_count(2)
    expect(drawing.locator("g.head text.head")).to_have_text(
        ["Vorgänger", "Zahl", "Nachfolger"] * 2
    )
    shown = rows(drawing)
    assert len(shown) == 8
    assert all(lo is None and n is not None and hi is None for lo, n, hi in shown)
    paper = key_print(browser, server, sheet_id(page))
    solved = rows(paper.locator(".nachbarzahlen"))
    assert [n for _, n, _ in solved] == [n for _, n, _ in shown]
    assert all(lo == n - 1 and hi == n + 1 for lo, n, hi in solved)
    expect(paper.locator(".nachbarzahlen text.answer")).to_have_count(16)
    paper.context.close()


def test_the_print_draws_the_same_rows_as_the_screen(editor, browser, server):
    page = editor(nz({"kind": "ten", "given": "mixed"}))
    on_screen = rows(at(page, "n").locator(".nachbarzahlen"))
    paper = printed(browser, server, sheet_id(page))
    assert rows(paper.locator(".nachbarzahlen")) == on_screen
    paper.context.close()


@pytest.mark.parametrize(
    ("key", "after", "act"),
    [
        ("kind", "ten", lambda p: field(p, "Nachbarn").select_option(label="Nachbarzehner")),
        ("given", "side", lambda p: field(p, "Gegeben").select_option(label="Ein Nachbar")),
        ("max", 100, lambda p: field(p, "Zahlenraum").select_option("100")),
        ("count", 9, lambda p: panel(p, "Eine Aufgabe mehr").click()),
        ("columns", 3, lambda p: panel(p, "Mehr Tabellen nebeneinander").click()),
        ("edge", True, lambda p: panel(p, "Übergänge").click()),
    ],
    ids=["nachbarn", "gegeben", "zahlenraum", "aufgaben", "tabellen", "uebergaenge"],
)
def test_each_setting_is_stored_in_one_undo_step(editor, key, after, act):
    client = user()
    page = editor(nz(), client=client)
    pick(page, "n")
    step(page, lambda: act(page))
    assert props_of(doc(page, client))[key] == after
    step(page, lambda: undo(page))
    assert props_of(doc(page, client)).get(key) == NZ.get(key)


def test_nachbarhunderter_leave_for_nachbarzehner_bis_100_and_full_tens_state_their_rule(editor):
    client = user()
    page = editor(nz({"kind": "hundred"}), client=client)
    pick(page, "n")
    expect(at(page, "n").locator("g.head text.head").first).to_have_text("Nachbarhunderter")
    step(page, lambda: field(page, "Zahlenraum").select_option("100"))
    assert props_of(doc(page, client))["kind"] == "ten"
    expect(field(page, "Nachbarn").locator('option[value="hundred"][disabled]')).to_have_count(1)
    step(page, lambda: panel(page, "Volle Zehner und Hunderter").click())
    expect(page.locator(".panel p.hint")).to_contain_text("330 und 350")
    assert props_of(doc(page, client))["whole"] is True


def test_a_neighbour_given_leaves_the_number_to_write(editor):
    page = editor(nz({"given": "side"}))
    shown = rows(at(page, "n").locator(".nachbarzahlen"))
    assert all(n is None and (lo is None) != (hi is None) for lo, n, hi in shown)


def test_mixed_names_each_row_s_neighbours(editor):
    page = editor(nz({"kind": "mixed", "count": 12}))
    names = at(page, "n").locator("text.kind").all_text_contents()
    assert len(names) == 12
    assert set(names) <= {"Einer", "Zehner", "Hunderter"}


def test_varianten_b_draw_other_rows():
    doc_ = {"pages": [{"blocks": [{"id": "n", "type": "nachbarzahlen", "props": NZ}]}]}
    seeds = {NZ["seed"]}
    for letter in "BCD":
        got = variants.vary(doc_, letter)[0]["pages"][0]["blocks"][0]["props"]
        assert got == {**NZ, "seed": got["seed"]}
        seeds.add(got["seed"])
    assert len(seeds) == 4
