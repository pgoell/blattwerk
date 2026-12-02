"""What a run of the chat assistant changed: the model's copy of a sheet against the sheet.

`changes` names each block that differs, and `grouped` mends the groups the model named, so
that every change is in exactly one group the teacher can say yes or no to.
"""

from blattwerk.assistant_agent import Group


def blocks(doc: dict) -> dict[str, dict]:
    return {block["id"]: block for page in doc.get("pages", []) for block in page.get("blocks", [])}


def page_of(doc: dict) -> dict[str, int]:
    return {
        block["id"]: number
        for number, page in enumerate(doc.get("pages", []))
        for block in page.get("blocks", [])
    }


def changes(base: dict, draft: dict) -> dict[str, str]:
    """Each block that differs between the two documents: "added", "changed" or "removed".

    A block that only moved to another page is "changed". What is not a block (the words, the
    number of pages, the grid) is one more entry under the name "sheet".
    """
    before, after = blocks(base), blocks(draft)
    pages_before, pages_after = page_of(base), page_of(draft)
    found = {}
    for key, block in after.items():
        if key not in before:
            found[key] = "added"
        elif block != before[key] or pages_before[key] != pages_after[key]:
            found[key] = "changed"
    for key in before:
        if key not in after:
            found[key] = "removed"

    def rest(doc: dict) -> dict:
        pages = [{k: v for k, v in page.items() if k != "blocks"} for page in doc.get("pages", [])]
        return {**{k: v for k, v in doc.items() if k != "pages"}, "pages": pages}

    if rest(base) != rest(draft):
        found["sheet"] = "changed"
    return found


def grouped(named: list[Group], changed: dict[str, str]) -> list[dict]:
    """The model's groups, mended: each changed block in exactly one, and no other block in any.

    A change the model named in no group gets a group of its own, so nothing reaches the sheet
    that the teacher was not asked about.
    """
    seen: set[str] = set()
    groups = []
    for group in named:
        ids = [key for key in dict.fromkeys(group.blocks) if key in changed and key not in seen]
        seen.update(ids)
        if ids:
            groups.append({"name": group.name.strip()[:60] or "Änderung", "blocks": ids})
    left = [key for key in changed if key not in seen]
    if left:
        groups.append({"name": "Weitere Änderung", "blocks": left})
    return groups
