"""The assistant's pages about the app: they name only what the app shows."""

import re
from pathlib import Path

import pytest

from blattwerk import assistant_agent

ROOT = Path(__file__).resolve().parent.parent
PAGES = sorted(assistant_agent.HELP.glob("*.md"))
FRONTEND = "".join(
    p.read_text() for p in sorted((ROOT / "frontend/src").rglob("*")) if p.suffix in (".ts", ".tsx")
)


def test_there_are_pages_and_the_model_is_told_of_each():
    assert [p.name for p in PAGES] == ["assistant.md", "editor.md"]
    for page in PAGES:
        assert f"`app/{page.name}`" in assistant_agent.PREAMBLE


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_a_page_quotes_only_words_the_app_has(page):
    quoted = re.findall(r'"([^"]+)"', page.read_text())
    assert quoted
    missing = [words for words in quoted if words not in FRONTEND]
    assert missing == [], f"{page.name}: the app does not say {missing}"


def test_every_command_of_the_field_is_on_the_assistants_page():
    source = (ROOT / "frontend/src/pages/editor/useAssistant.tsx").read_text()
    commands = re.findall(r'\["(/\w+)", "', source)
    assert len(commands) == 6
    page = (assistant_agent.HELP / "assistant.md").read_text()
    assert re.findall(r"^- `(/\w+)`", page, re.M) == commands


def test_the_model_reads_a_page_about_the_app_and_nothing_beside_the_pages():
    assert assistant_agent.read_doc("app/editor.md").startswith("# The editor")
    assert assistant_agent.read_doc("teacher-does.md").startswith("---")
    for path in ("app/../assistant.py", "app/nothing.md", "../../pyproject.toml", "app/"):
        assert assistant_agent.read_doc(path).startswith("No page")


def test_every_tool_of_the_assistant_has_a_name_a_teacher_reads():
    """The drawer shows a step under a German name from `TOOLS` in chat.ts. A tool without one
    would show its raw name."""
    named = (Path(__file__).parent.parent / "frontend/src/chat.ts").read_text()
    for tool in (*assistant_agent.KEPT, "read_doc"):
        assert f"\n  {tool}: " in named, tool
