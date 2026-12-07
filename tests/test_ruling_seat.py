"""Issue #1247: the text of a Lineatur stands on its writing line, in every font and kind."""

import pytest
from ui import box, sheet, user

from blattwerk import pdf

FONTS = ["andika", "nord", "sued", "grund", "urff", "va", "sas", "la"]
# Each lined kind: a row's height and its writing line, in mm from the row's top.
KINDS = {"l1": (20, 12.5), "l2": (16, 10), "l3": (11.5, 7.5), "l4": (10, 10), "lines": (8, 8)}
# The baseline of each line of each block's text in mm below the block's top: a box with no
# height, set before a line's first letter, stands on that line's baseline.
BASELINES = """() => {
    const out = {};
    for (const block of document.querySelectorAll(".block")) {
        const written = block.querySelector("p.written");
        const text = written.firstChild;
        const per_mm = block.getBoundingClientRect().height / parseFloat(block.dataset.mm);
        out[block.dataset.block] = [0, text.data.indexOf("\\n") + 1].map((index) => {
            const range = document.createRange();
            range.setStart(written.firstChild, index);
            range.collapse(true);
            const strut = document.createElement("span");
            strut.style.cssText = "display:inline-block;width:1px;height:0";
            range.insertNode(strut);
            const y = strut.getBoundingClientRect().top - block.getBoundingClientRect().top;
            strut.remove();
            written.normalize();
            return y / per_mm;
        });
    }
    return out;
}"""


@pytest.mark.parametrize("scale", [1, 0.6, 1.7])
@pytest.mark.parametrize("kind", KINDS)
def test_a_lineaturs_text_stands_on_its_writing_line(browser, server, kind, scale):
    """Every font's baseline lies on the writing line of the first row and of the second.

    The browser seats a line of text by whole pixels of the font's ascent and descent, so a
    place worked out from the font's numbers alone lay up to 0.46 mm above the line. A Lineatur
    drawn larger or smaller has its rows and its writing line at the same scale.
    """
    row, line = (scale * n for n in KINDS[kind])
    blocks = [
        box(
            font,
            "ruling",
            {"kind": kind, "color": "#222222", "font": font, "text": "nxn\nnxn"}
            | ({"scale": scale} if scale != 1 else {}),
            z=n,
            x=10,
            y=10 + n * 3 * row,
            w=90,
            h=2 * row,
        )
        for n, font in enumerate(FONTS)
    ]
    mine = sheet(user(), blocks)["id"]
    context = browser.new_context(extra_http_headers={"X-Render-Token": pdf.new_token(mine)})
    paper = context.new_page()
    paper.goto(f"{server}/druck/{mine}")
    paper.wait_for_selector("body.ready", state="attached")
    paper.evaluate(
        "(mm) => document.querySelectorAll('.block').forEach((b) => (b.dataset.mm = mm))", 2 * row
    )
    found = paper.evaluate(BASELINES)
    context.close()
    assert sorted(found) == sorted(FONTS)
    # A hundredth of a millimetre: a place is kept in 64ths of a pixel.
    off = {
        font: [round(y - (line + n * row), 3) for n, y in enumerate(ys)]
        for font, ys in found.items()
    }
    assert all(abs(by) <= 0.01 for ys in off.values() for by in ys), off
