"""A list this package wrote is one `rclone checksum` reads: a second, independent checker.

rclone compares the names in a list as they stand, so it matches nothing
behind a leading `./`; that is why `write_sums` writes paths bare. rclone is
not on every PATH, so these tests skip without it and the gate does not
depend on it.
"""

import shutil
import subprocess
from pathlib import Path

import pytest

from datastamp import BESIDE, SUMS_NAME, tree_sums, verify, write_sums

RCLONE = shutil.which("rclone")

pytestmark = pytest.mark.skipif(RCLONE is None, reason="no rclone on this machine")


def rclone_checksum(folder: Path) -> tuple[int, set[str]]:
    """Run `rclone checksum` on a recorded folder, the list and the description left out."""
    assert RCLONE is not None
    command = [
        RCLONE,
        "checksum",
        "sha256",
        str(folder / SUMS_NAME),
        str(folder),
        "--combined",
        "-",
    ]
    for name in sorted(BESIDE):
        command += ["--exclude", f"/{name}"]
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    return result.returncode, set(result.stdout.splitlines())


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "sub dir").mkdir()
    for name in ("keep.csv", "change.csv", "sub dir/gone.txt"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    write_sums(tmp_path / SUMS_NAME, tree_sums(tmp_path))
    (tmp_path / "manifest.yaml").touch()
    return tmp_path


@pytest.mark.integration
def test_rclone_matches_every_file_of_a_list_this_package_wrote(folder: Path) -> None:
    code, lines = rclone_checksum(folder)

    assert code == 0
    assert lines == {"= keep.csv", "= change.csv", "= sub dir/gone.txt"}


@pytest.mark.integration
def test_rclone_gives_the_same_three_findings_as_this_package(folder: Path) -> None:
    (folder / "change.csv").write_text("edited", encoding="utf-8")
    (folder / "sub dir" / "gone.txt").unlink()
    (folder / "new.csv").touch()

    code, lines = rclone_checksum(folder)
    verdict = verify(folder)

    assert code != 0
    assert lines == {"= keep.csv", "* change.csv", "+ sub dir/gone.txt", "- new.csv"}
    assert (verdict.changed, verdict.missing, verdict.unlisted) == (
        ["change.csv"],
        ["sub dir/gone.txt"],
        ["new.csv"],
    )
