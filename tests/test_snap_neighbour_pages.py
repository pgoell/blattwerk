"""A block snaps to the edges of the blocks on the page before and after, where that page has the same format."""

import pytest
from ui import RECT, at, box, centre, doc, drag, pick, user

# On the first page, a block whose top a task on the second page should share.
ABOVE = box("a", "shape", RECT, x=60, y=100, w=40, h=20)
MOVED = box("b", "shape", RECT, x=60, y=160, w=40, h=30)


@pytest.mark.parametrize(("landscape", "snaps"), [(False, True), (True, False)])
def test_a_block_snaps_to_an_edge_on_the_page_before(editor, landscape, snaps):
    client = user()
    page = editor(ABOVE, pages=[{"blocks": [MOVED], "landscape": landscape}], client=client)
    pick(page, "b")
    scale = page.locator(".sheet.on").bounding_box()["width"] / (297 if landscape else 210)
    x, y = centre(at(page, "b"))
    # The top of b ends 3 px below the height of a's top: within the snap, which takes it where the format is the same.
    drag(page, (x, y), (x, y - 60 * scale + 3))
    top = doc(page, client)["pages"][1]["blocks"][0]["y"]
    assert (top == 100) is snaps
