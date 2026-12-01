"""The command, end to end, through a fresh interpreter."""

import subprocess
import sys
from pathlib import Path

import pytest

import datastamp


def run(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "datastamp", *arguments], capture_output=True, text=True, check=False
    )


@pytest.mark.system
def test_a_fresh_interpreter_verifies_a_recorded_folder(tmp_path: Path) -> None:
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "a.csv").write_text("a", encoding="utf-8")
    datastamp.write_sums(
        tmp_path / "raw" / datastamp.SUMS_NAME, datastamp.tree_sums(tmp_path / "raw")
    )

    matching = run("verify", str(tmp_path / "raw"))
    named = run("state", str(tmp_path / "raw"))
    (tmp_path / "raw" / "a.csv").write_text("edited", encoding="utf-8")
    differing = run("verify", str(tmp_path / "raw"))

    assert matching.returncode == 0, matching.stderr
    assert named.stdout.strip() == datastamp.state(tmp_path / "raw")
    assert differing.returncode == 1
    assert "changed  a.csv" in differing.stdout


@pytest.mark.system
def test_the_version_is_the_one_the_install_task_compares() -> None:
    """`shell_scripts` in the machine's provisioning reinstalls when `--version` lacks pyproject's version."""
    result = run("--version")

    assert result.returncode == 0
    assert datastamp.__version__ in result.stdout
