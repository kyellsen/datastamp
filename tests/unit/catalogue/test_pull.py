"""Pull from the mirror, with rclone replaced: a folder copy, or a recorded command."""

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from datastamp.catalogue.fetch import copies, record
from datastamp.catalogue.manifest import CatalogueError, Dataset
from datastamp.catalogue.pull import PullError, pull, rclone_copy

MakeDataset = Callable[..., Dataset]
MIRROR = "remote:/datasets"


def folder_copy(mirror_root: Path) -> Callable[[str, Path], None]:
    """Stand in for rclone: copy `<mirror_root>/<id>` into dest, keeping what is there."""

    def transfer(source: str, dest: Path) -> None:
        ident = source.removeprefix(f"{MIRROR}/")
        shutil.copytree(mirror_root / ident, dest, dirs_exist_ok=True)

    return transfer


@pytest.fixture
def recorded(catalogue: Path, tmp_path: Path, make_dataset: MakeDataset) -> Dataset:
    """A dataset whose SHA-256 list records one file, `v1/table.csv` = 'recorded'."""
    dataset = make_dataset(catalogue / "ZENODO" / "ALPHA")
    origin = tmp_path / "origin"
    (origin / "ZENODO" / "ALPHA" / "v1").mkdir(parents=True)
    (origin / "ZENODO" / "ALPHA" / "v1" / "table.csv").write_text("recorded", encoding="utf-8")
    record(dataset, origin)
    return dataset


def mirror_with(tmp_path: Path, content: str) -> Path:
    root = tmp_path / "mirror"
    (root / "ZENODO" / "ALPHA" / "v1").mkdir(parents=True)
    (root / "ZENODO" / "ALPHA" / "v1" / "table.csv").write_text(content, encoding="utf-8")
    return root


@pytest.mark.unit
def test_a_pull_of_the_recorded_state_verifies(recorded: Dataset, tmp_path: Path) -> None:
    root = tmp_path / "data"

    verdict = pull(recorded, root, MIRROR, folder_copy(mirror_with(tmp_path, "recorded")))

    assert verdict.ok
    assert (root / "ZENODO" / "ALPHA" / "v1" / "table.csv").is_file()


@pytest.mark.unit
def test_a_mirror_with_other_bytes_differs(recorded: Dataset, tmp_path: Path) -> None:
    verdict = pull(recorded, tmp_path / "data", MIRROR, folder_copy(mirror_with(tmp_path, "newer")))

    assert verdict.changed == ["v1/table.csv"]


@pytest.mark.unit
def test_a_dataset_without_a_list_is_not_pulled(
    catalogue: Path, tmp_path: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(catalogue / "ZENODO" / "BETA")
    called: list[str] = []

    with pytest.raises(CatalogueError, match="nothing to judge a pull by"):
        pull(dataset, tmp_path / "data", MIRROR, lambda source, dest: called.append(source))
    assert called == []


Run = Callable[..., subprocess.CompletedProcess[str]]


def rclone_answering(listing: str = "v1/\n", remotes: str = "remote:\n") -> tuple[Run, list]:
    """A stand-in for rclone that records each command and answers listremotes and lsf."""
    commands: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        commands.append(command)
        verb = command[1]
        if verb == "listremotes":
            return subprocess.CompletedProcess(command, 0, remotes, "")
        if verb == "lsf":
            code = 0 if listing else 3
            return subprocess.CompletedProcess(command, code, listing, "directory not found")
        return subprocess.CompletedProcess(command, 0, "", "")

    return run, commands


@pytest.fixture
def rclone_on_path(mocker: MockerFixture) -> None:
    mocker.patch("datastamp.catalogue.pull.shutil.which", return_value="/brew/bin/rclone")


@pytest.mark.unit
@pytest.mark.usefixtures("rclone_on_path")
def test_rclone_copies_one_way_and_overwrites_nothing(tmp_path: Path) -> None:
    run, commands = rclone_answering()

    rclone_copy(f"{MIRROR}/ZENODO/ALPHA", tmp_path, rate_limit="2500k", run=run)

    copy = commands[-1]
    assert copy[1:5] == ["copy", "--immutable", f"{MIRROR}/ZENODO/ALPHA", str(tmp_path)]
    assert copy[-2:] == ["--bwlimit", "2500k"]
    assert not any("sync" in part or "delete" in part for command in commands for part in command)


@pytest.mark.unit
@pytest.mark.usefixtures("rclone_on_path")
def test_a_dataset_missing_on_the_mirror_says_why(tmp_path: Path) -> None:
    run, commands = rclone_answering(listing="")

    with pytest.raises(PullError, match="is not on the mirror"):
        rclone_copy(f"{MIRROR}/ZENODO/ALPHA", tmp_path, run=run)
    assert all(command[1] != "copy" for command in commands)


@pytest.mark.unit
@pytest.mark.usefixtures("rclone_on_path")
def test_a_mirror_that_cannot_be_read_is_not_called_missing(tmp_path: Path) -> None:
    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        if command[1] == "listremotes":
            return subprocess.CompletedProcess(command, 0, "remote:\n", "")
        return subprocess.CompletedProcess(command, 1, "", "couldn't connect: no route to host")

    with pytest.raises(PullError, match="could not be read: couldn't connect") as failure:
        rclone_copy(f"{MIRROR}/ZENODO/ALPHA", tmp_path, run=run)
    assert "not on the mirror" not in str(failure.value)


@pytest.mark.unit
@pytest.mark.usefixtures("rclone_on_path")
def test_a_missing_remote_names_the_setup(tmp_path: Path) -> None:
    run, _ = rclone_answering(remotes="gdrive:\n")

    with pytest.raises(PullError, match="no rclone remote 'remote:'"):
        rclone_copy(f"{MIRROR}/ZENODO/ALPHA", tmp_path, run=run)


@pytest.mark.unit
def test_a_missing_rclone_says_where_it_comes_from(tmp_path: Path, mocker: MockerFixture) -> None:
    mocker.patch("datastamp.catalogue.pull.shutil.which", return_value=None)

    with pytest.raises(PullError, match="rclone is not on PATH"):
        rclone_copy(f"{MIRROR}/ZENODO/ALPHA", tmp_path, run=rclone_answering()[0])


@pytest.mark.unit
def test_a_pull_that_verifies_leaves_the_copy_of_the_entry_in_the_folder(
    recorded: Dataset, tmp_path: Path
) -> None:
    root = tmp_path / "data"

    pull(recorded, root, MIRROR, folder_copy(mirror_with(tmp_path, "recorded")))

    assert copies(recorded, root).current


@pytest.mark.unit
def test_a_pull_that_differs_places_no_copy(recorded: Dataset, tmp_path: Path) -> None:
    root = tmp_path / "data"

    pull(recorded, root, MIRROR, folder_copy(mirror_with(tmp_path, "newer")))

    assert not (root / "ZENODO" / "ALPHA" / "SHA256SUMS").exists()
    assert not (root / "ZENODO" / "ALPHA" / "manifest.yaml").exists()


@pytest.mark.unit
@pytest.mark.usefixtures("rclone_on_path")
def test_rclone_leaves_the_copy_of_the_entry_out_of_the_transfer(tmp_path: Path) -> None:
    """It changes when a list grows, which --immutable would take for other bytes."""
    run, commands = rclone_answering()

    rclone_copy(f"{MIRROR}/ZENODO/ALPHA", tmp_path, run=run)

    assert commands[-1][5:] == ["--exclude", "/manifest.yaml", "--exclude", "/SHA256SUMS"]
