from pathlib import Path

import pytest

from datastamp import SUMS_NAME, __version__, state, tree_sums, write_sums
from datastamp.cli import main


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A recorded folder with two files."""
    (tmp_path / "a.csv").write_text("a", encoding="utf-8")
    (tmp_path / "b.csv").write_text("b", encoding="utf-8")
    write_sums(tmp_path / SUMS_NAME, tree_sums(tmp_path))
    return tmp_path


@pytest.mark.unit
def test_a_matching_folder_is_ok_and_exits_zero(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["verify", str(folder)]) == 0

    assert capsys.readouterr().out == f"ok       {folder}  (2 files, content)\n"


@pytest.mark.unit
def test_a_differing_folder_names_each_file_and_exits_one(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "a.csv").write_text("edited", encoding="utf-8")
    (folder / "b.csv").unlink()
    (folder / "c.csv").touch()

    assert main(["verify", str(folder)]) == 1

    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == f"DIFFERS  {folder}  (2 files listed, content)"
    assert lines[1:] == ["  missing  b.csv", "  changed  a.csv", "  unlisted c.csv"]


@pytest.mark.unit
def test_names_only_does_not_see_an_edited_file(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (folder / "a.csv").write_text("edited", encoding="utf-8")

    assert main(["verify", "--names", str(folder)]) == 0

    assert "names only" in capsys.readouterr().out


@pytest.mark.unit
def test_state_prints_the_hash_of_the_list(
    folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["state", str(folder)]) == 0

    assert capsys.readouterr().out.strip() == state(folder)


@pytest.mark.unit
def test_a_folder_without_a_list_is_an_error_and_exits_two(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["verify", str(tmp_path)]) == 2
    assert main(["state", str(tmp_path)]) == 2

    assert "no list" in capsys.readouterr().err


@pytest.mark.unit
def test_version_names_the_package_and_its_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--version"])

    assert stop.value.code == 0
    assert capsys.readouterr().out == f"datastamp {__version__}\n"
