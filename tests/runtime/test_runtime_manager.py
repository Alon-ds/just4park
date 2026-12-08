"""CI wrapper for the runtime manager acceptance tests.

The real assertions live in ``run_acceptance.sh`` (a self-contained,
sandboxed bash harness that never touches the live runtime). This wrapper
runs it so the suite is covered by the existing pytest CI gate.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

_SCRIPT = Path(__file__).resolve().parent / "run_acceptance.sh"


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash required")
@pytest.mark.skipif(shutil.which("git") is None, reason="git required")
def test_runtime_manager_acceptance() -> None:
    result = subprocess.run(
        ["bash", str(_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=180,
    )
    # Surface the harness output on failure for debugging.
    assert result.returncode == 0, (
        f"acceptance harness failed (rc={result.returncode})\n"
        f"STDOUT:\n{result.stdout}\n"
        f"STDERR:\n{result.stderr}"
    )
