"""The sheet model's own tests: vitest and fast-check on frontend/src, with no browser."""

import os
import signal
import subprocess
from pathlib import Path

import pytest

FRONTEND = Path(__file__).parent.parent / "frontend"


# On CI, beside the suite, the run took 30 to 54 s and passed the suite's 60 s (#957): it gets 3 minutes.
@pytest.mark.timeout(240)
def test_the_properties_of_the_sheet_model_hold():
    """One run of `mise run test:model`. A property that fails prints its seed, and the seed is
    in what vitest wrote, so it stands in the failure here."""
    # A group of its own: bun starts vitest, and a kill of bun alone would leave vitest running.
    run = subprocess.Popen(
        ["bun", "run", "--cwd", str(FRONTEND), "test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        # The run takes about 12 s alone. Three minutes are its whole budget, on a machine busy with the suite.
        said, _ = run.communicate(timeout=180)
    except subprocess.TimeoutExpired:
        os.killpg(run.pid, signal.SIGKILL)
        said, _ = run.communicate()
        raise AssertionError(f"no end after three minutes, and until then:\n{said}") from None
    assert run.returncode == 0, said
