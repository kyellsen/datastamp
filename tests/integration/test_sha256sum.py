"""The list format is `sha256sum`'s, proven against the real command in both directions.

That is the promise a recorded folder rests on: whoever holds it checks it
with a tool every Linux ships, without this package.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

from datastamp import SUMS_NAME, read_sums, tree_sums, verify, write_sums

SHA256SUM = shutil.which("sha256sum")

pytestmark = pytest.mark.skipif(SHA256SUM is None, reason="no sha256sum on this machine")


def sha256sum(folder: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    assert SHA256SUM is not None
    return subprocess.run(
        [SHA256SUM, *arguments], cwd=folder, capture_output=True, text=True, check=False
    )


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A folder with the names that break a naive reader or writer."""
    (tmp_path / "sub dir").mkdir()
    for name in ("plain.csv", "sub dir/with space.txt", " leading", "*starred", "back\\slash"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    (tmp_path / "two\nlines").write_text("line break in the name", encoding="utf-8")
    return tmp_path


@pytest.mark.integration
def test_sha256sum_accepts_a_list_this_package_wrote(folder: Path) -> None:
    write_sums(folder / SUMS_NAME, tree_sums(folder))

    result = sha256sum(folder, "--check", "--strict", SUMS_NAME)

    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.count(": OK") == 6


@pytest.mark.integration
def test_sha256sum_fails_on_a_changed_file_as_this_package_does(folder: Path) -> None:
    write_sums(folder / SUMS_NAME, tree_sums(folder))
    (folder / "plain.csv").write_text("edited", encoding="utf-8")

    result = sha256sum(folder, "--check", SUMS_NAME)

    assert result.returncode != 0
    assert "plain.csv: FAILED" in result.stdout
    assert verify(folder).changed == ["plain.csv"]


@pytest.mark.integration
@pytest.mark.parametrize("mode", ["--text", "--binary"])
def test_this_package_reads_a_list_sha256sum_wrote(folder: Path, mode: str) -> None:
    names = sorted(
        path.relative_to(folder).as_posix() for path in folder.rglob("*") if path.is_file()
    )
    listing = sha256sum(folder, mode, "--", *names)
    assert listing.returncode == 0, listing.stderr
    (folder / SUMS_NAME).write_text(listing.stdout, encoding="utf-8")

    assert read_sums(folder / SUMS_NAME) == tree_sums(folder)
    assert verify(folder).ok
