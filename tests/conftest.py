import os

import pytest
from fixtures.app import cheap as cheap
from fixtures.app import data_dir as data_dir
from fixtures.app import server as server
from fixtures.assistant import teacher as teacher
from fixtures.editor import IPAD as IPAD
from fixtures.editor import MEASURED as MEASURED
from fixtures.editor import NATIVE
from fixtures.editor import TURNED as TURNED
from fixtures.editor import WEBKIT as WEBKIT
from fixtures.editor import browser as browser
from fixtures.editor import editor as editor
from fixtures.editor import playwright as playwright
from fixtures.hang import pytest_configure as pytest_configure
from fixtures.hang import pytest_exception_interact as pytest_exception_interact
from fixtures.hang import pytest_runtest_logfinish as pytest_runtest_logfinish
from fixtures.hang import pytest_runtest_logreport as pytest_runtest_logreport
from fixtures.hang import pytest_runtest_logstart as pytest_runtest_logstart
from fixtures.hang import pytest_sessionfinish as pytest_sessionfinish
from fixtures.hang import pytest_testnodeready as pytest_testnodeready
from fixtures.hang import pytest_unconfigure as pytest_unconfigure
from fixtures.hang import (
    pytest_xdist_node_collection_finished as pytest_xdist_node_collection_finished,
)
from fixtures.hang import swept as swept
from playwright.sync_api import expect
from shards import plan, runs, times
from ui import BROWSER

# How long an `expect` waits for what it expects. It ends the moment the page has it, so the limit
# costs a passing test nothing: it only says when a test that waits has failed. Two seconds were
# right on an idle machine, and a runner with more workers than cores took longer now and then for
# a script or a font to come in (#419, #439). The headed lane presses a key again when a check
# fails (tests/test_native.py), so there the limit is a step of the test, and stays.
expect.set_options(timeout=2000 if NATIVE else 5000)
# The tests that take over 30 s on CI. A test has a minute (pyproject.toml); these have two.
SLOW = {
    "test_a_corpus_file_prints_as_it_shows",
    "test_full_run_fails_when_the_reloaded_editor_lacks_the_word",
    "test_a_block_on_its_way_finds_its_page_after_the_pages_change",
    "test_every_exercise_keeps_every_limit",
    # 22 s alone in WebKit, past 60 s at the end of a loaded shard (#608).
    "test_a_shrunk_table_agrees_on_screen_thumb_and_pdf",
}
# About 35 s with the CI profile alone. On shard 2 of run 41589745056 it was still inside
# Hypothesis when the two minutes ran out, and the worker died with it. Stays under the 180 s
# hang guard, which fires when nothing at all has finished.
SLOWER = {
    "test_every_task_of_three_numbers_keeps_every_limit_and_its_result_is_right",
}


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    """Marks the slow tests, keeps the tests of this lane, and with SHARD=i/n those of the i-th
    of n shards: CI runs the shards side by side."""

    for test in items:
        name = getattr(test, "originalname", None)
        if name in SLOWER:
            test.add_marker(pytest.mark.timeout(150))
        elif name in SLOW:
            test.add_marker(pytest.mark.timeout(120))

    # A test marked native runs in the headed lane, and that lane runs nothing else.
    def other(test):
        return (test.get_closest_marker("native") is None) == NATIVE

    config.hook.pytest_deselected(items=[t for t in items if other(t)])
    items[:] = [t for t in items if not other(t)]
    if WEBKIT:
        # Only a test that opens the browser can differ there.
        config.hook.pytest_deselected(items=[t for t in items if "browser" not in t.fixturenames])
        items[:] = [t for t in items if "browser" in t.fixturenames]
        for item in items:
            for mark in item.iter_markers("webkit_xfail"):
                issue, why = mark.args
                item.add_marker(pytest.mark.xfail(strict=True, reason=f"#{issue}: {why}"))
    shard = mine(config)
    if shard is None:
        return
    config.hook.pytest_deselected(items=[t for t in items if not runs(shard, t.nodeid)])
    items[:] = [t for t in items if runs(shard, t.nodeid)]


def mine(config):
    """With SHARD=i/n, the files of the i-th of n shards (tests/shards.py); None without SHARD.

    The split is by measured time. Each xdist worker computes the same split from the same
    files and times, so all agree.
    """
    shard = os.environ.get("SHARD")
    if not shard:
        return None
    if not hasattr(config, "_shard"):
        i, n = map(int, shard.split("/"))
        assert 1 <= i <= n, f"SHARD={shard}: want i/n with 1 <= i <= n"
        files = sorted(f"tests/{p.name}" for p in (config.rootpath / "tests").glob("test_*.py"))
        config._shard = plan(files, times("native" if NATIVE else BROWSER), n)[i - 1]
    return config._shard


def pytest_ignore_collect(collection_path, config):
    """A shard collects only its own test files: the others cost each worker their import."""
    shard = mine(config)
    if shard is None or not collection_path.name.startswith("test_"):
        return None
    if collection_path.suffix != ".py" or collection_path.parent != config.rootpath / "tests":
        return None
    return True if f"tests/{collection_path.name}" not in shard else None
