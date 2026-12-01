"""The core has no dependency: importing it brings none of the catalogue's along."""

import subprocess
import sys

import pytest

PROBE = """
import sys
import datastamp
import datastamp.cli
heavy = sorted(name for name in ("pydantic", "yaml", "dotenv") if name in sys.modules)
print(",".join(heavy))
print("datastamp.catalogue" in sys.modules)
"""


@pytest.mark.system
def test_importing_the_core_imports_nothing_of_the_catalogue() -> None:
    result = subprocess.run(
        [sys.executable, "-c", PROBE], capture_output=True, text=True, check=False
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["", "False"]
