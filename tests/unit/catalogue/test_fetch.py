"""Record, verify and the copy a dataset's folder carries, for a kept and a fetched dataset."""

from collections.abc import Callable
from pathlib import Path

import pytest

import datastamp
from datastamp.catalogue.cli import _report
from datastamp.catalogue.fetch import Copies, Copy, copies, data_dir, fetch, place, record, verify
from datastamp.catalogue.loaders.base import Download
from datastamp.catalogue.manifest import CatalogueError, Dataset

MakeDataset = Callable[..., Dataset]

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

LOCAL_LOADER = '''\
"""A loader that needs no source: it writes the one file of every version."""


class _Loader:
    def fetch(self, dataset, version, dest, download):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "a.csv").write_text("a", encoding="utf-8")


LOADER = _Loader()
'''


@pytest.fixture
def raw(tmp_path: Path) -> Path:
    """The folder of an own measurement, outside the data root, with one file."""
    folder = tmp_path / "project" / "data" / "raw"
    (folder / "tms").mkdir(parents=True)
    (folder / "tms" / "first.tsw").write_text("first", encoding="utf-8")
    return folder


@pytest.fixture
def kept(catalogue: Path, raw: Path, make_dataset: MakeDataset) -> Dataset:
    """A dataset without a loader: kept where it was recorded."""
    return make_dataset(catalogue / "OWN" / "ALPHA", loader=None, versions=[], root=str(raw))


@pytest.mark.unit
def test_a_dataset_lies_below_the_data_root_unless_its_manifest_names_a_folder(
    catalogue: Path, tmp_path: Path, kept: Dataset, raw: Path, make_dataset: MakeDataset
) -> None:
    fetched = make_dataset(catalogue / "ZENODO" / "BETA")

    assert data_dir(fetched, tmp_path / "data") == tmp_path / "data" / "ZENODO" / "BETA"
    assert data_dir(kept, tmp_path / "data") == raw


@pytest.mark.unit
def test_recording_writes_the_list_and_places_the_copy_in_the_folder(
    tmp_path: Path, kept: Dataset, raw: Path
) -> None:
    assert record(kept, tmp_path) == 1

    assert set(datastamp.read_sums(kept.sums_file)) == {"tms/first.tsw"}
    assert verify(kept, tmp_path).ok
    assert copies(kept, tmp_path).current
    # The folder proves itself without the catalogue.
    assert datastamp.verify(raw).ok
    copy = (raw / "manifest.yaml").read_text(encoding="utf-8")
    assert copy.startswith("# OWN/ALPHA: a copy of this dataset's entry in the catalogue")
    assert "sha256sum -c SHA256SUMS" in copy
    assert copy.endswith(kept.manifest_file.read_text(encoding="utf-8"))


@pytest.mark.unit
def test_recording_again_adds_what_is_new_and_leaves_every_line_as_it_was(
    tmp_path: Path, kept: Dataset, raw: Path
) -> None:
    record(kept, tmp_path)
    before = datastamp.read_sums(kept.sums_file)
    (raw / "tms" / "first.tsw").write_text("edited after it was recorded", encoding="utf-8")
    (raw / "tms" / "second.tsw").touch()

    assert record(kept, tmp_path) == 2

    after = datastamp.read_sums(kept.sums_file)
    assert after == before | {"tms/second.tsw": EMPTY_SHA256}
    assert verify(kept, tmp_path).changed == ["tms/first.tsw"]
    assert copies(kept, tmp_path).current


@pytest.mark.unit
def test_replacing_writes_the_named_lines_again_and_touches_no_other(
    tmp_path: Path, kept: Dataset, raw: Path
) -> None:
    (raw / "metadata").mkdir()
    for name in ("tms/second.tsw", "metadata/README.md", "metadata/old.csv"):
        (raw / name).write_text("as recorded", encoding="utf-8")
    record(kept, tmp_path)
    before = datastamp.read_sums(kept.sums_file)
    (raw / "metadata" / "README.md").write_text("corrected on purpose", encoding="utf-8")
    (raw / "metadata" / "old.csv").unlink()
    (raw / "tms" / "second.tsw").write_text("edited, and not named", encoding="utf-8")

    assert record(kept, tmp_path, replace=["metadata"]) == 3

    after = datastamp.read_sums(kept.sums_file)
    assert set(after) == {"tms/first.tsw", "tms/second.tsw", "metadata/README.md"}
    assert after["metadata/README.md"] != before["metadata/README.md"]
    assert after["tms/second.tsw"] == before["tms/second.tsw"]
    assert verify(kept, tmp_path).changed == ["tms/second.tsw"]
    assert copies(kept, tmp_path).current


@pytest.mark.unit
def test_a_path_to_replace_that_names_no_recorded_file_is_refused(
    tmp_path: Path, kept: Dataset
) -> None:
    record(kept, tmp_path)
    before = kept.sums_file.read_text(encoding="utf-8")

    with pytest.raises(CatalogueError, match=r"no recorded file at tms/typo\.tsw"):
        record(kept, tmp_path, replace=["tms/typo.tsw"])
    assert kept.sums_file.read_text(encoding="utf-8") == before


@pytest.mark.unit
def test_an_empty_folder_is_not_recorded(tmp_path: Path, kept: Dataset, raw: Path) -> None:
    (raw / "tms" / "first.tsw").unlink()

    with pytest.raises(CatalogueError, match="nothing below"):
        record(kept, tmp_path)
    assert not kept.sums_file.exists()


@pytest.mark.unit
def test_the_copy_is_told_apart_as_absent_behind_ahead_or_differing(
    tmp_path: Path, kept: Dataset, raw: Path
) -> None:
    record(kept, tmp_path)
    listed = datastamp.read_sums(kept.sums_file)
    assert copies(kept, tmp_path) == Copies(Copy.CURRENT, manifest_current=True)

    datastamp.write_sums(kept.sums_file, listed | {"tms/later.tsw": EMPTY_SHA256})
    assert copies(kept, tmp_path).sums is Copy.BEHIND

    datastamp.write_sums(kept.sums_file, listed)
    datastamp.write_sums(raw / "SHA256SUMS", listed | {"tms/elsewhere.tsw": EMPTY_SHA256})
    assert copies(kept, tmp_path).sums is Copy.AHEAD

    datastamp.write_sums(raw / "SHA256SUMS", {"tms/first.tsw": EMPTY_SHA256})
    assert copies(kept, tmp_path).sums is Copy.DIFFERS

    (raw / "SHA256SUMS").unlink()
    assert copies(kept, tmp_path).sums is Copy.ABSENT


@pytest.mark.unit
def test_an_edited_manifest_makes_the_copy_stale_until_it_is_placed(
    tmp_path: Path, kept: Dataset
) -> None:
    record(kept, tmp_path)
    kept.manifest_file.write_text(
        kept.manifest_file.read_text(encoding="utf-8") + "summary: now described\n",
        encoding="utf-8",
    )

    assert not copies(kept, tmp_path).manifest_current
    assert place(kept, tmp_path) == ["manifest.yaml"]
    assert copies(kept, tmp_path).current
    assert place(kept, tmp_path) == []


@pytest.mark.unit
def test_a_catalogue_older_than_the_folder_neither_places_nor_records(
    tmp_path: Path, kept: Dataset, raw: Path
) -> None:
    """The other machine recorded a file; its copy arrived, its commit did not."""
    record(kept, tmp_path)
    listed = datastamp.read_sums(kept.sums_file)
    (raw / "tms" / "elsewhere.tsw").touch()
    datastamp.write_sums(raw / "SHA256SUMS", listed | {"tms/elsewhere.tsw": EMPTY_SHA256})

    with pytest.raises(CatalogueError, match="git pull"):
        place(kept, tmp_path)
    with pytest.raises(CatalogueError, match="git pull"):
        record(kept, tmp_path)
    assert datastamp.read_sums(kept.sums_file) == listed
    assert set(datastamp.read_sums(raw / "SHA256SUMS")) == {"tms/first.tsw", "tms/elsewhere.tsw"}


@pytest.mark.unit
def test_a_folder_that_is_not_on_this_machine_gets_no_copy(
    catalogue: Path, tmp_path: Path, make_dataset: MakeDataset
) -> None:
    elsewhere = make_dataset(
        catalogue / "OWN" / "BETA", loader=None, versions=[], root=str(tmp_path / "absent")
    )
    datastamp.write_sums(elsewhere.sums_file, {"a.csv": EMPTY_SHA256})

    with pytest.raises(CatalogueError, match="not on this machine"):
        place(elsewhere, tmp_path)
    assert verify(elsewhere, tmp_path).missing == ["a.csv"]


@pytest.mark.unit
def test_a_kept_dataset_has_nothing_to_fetch(
    tmp_path: Path, kept: Dataset, fake_download: Download
) -> None:
    with pytest.raises(CatalogueError, match="nothing to fetch"):
        fetch(kept, tmp_path, fake_download)


@pytest.mark.unit
def test_a_fetch_that_matches_its_list_leaves_the_copy_in_the_folder(
    catalogue: Path, tmp_path: Path, make_dataset: MakeDataset, fake_download: Download
) -> None:
    dataset = make_dataset(catalogue / "LOCAL" / "ALPHA", loader="local")
    (dataset.directory / "loader.py").write_text(LOCAL_LOADER, encoding="utf-8")
    root = tmp_path / "data"
    with pytest.raises(CatalogueError, match="run `record`"):
        fetch(dataset, root, fake_download)
    record(dataset, root)
    folder = data_dir(dataset, root)
    (folder / "SHA256SUMS").unlink()
    (folder / "manifest.yaml").unlink()

    verdict = fetch(dataset, root, fake_download)

    assert verdict.ok
    assert copies(dataset, root).current
    assert datastamp.verify(folder).ok


@pytest.mark.unit
def test_the_report_names_a_stale_copy_apart_from_differing_files(
    kept: Dataset, capsys: pytest.CaptureFixture[str]
) -> None:
    matching = datastamp.Verdict()
    differing = datastamp.Verdict(unlisted=["tms/new.tsw"])
    absent = Copies(Copy.ABSENT, manifest_current=False)
    ahead = Copies(Copy.AHEAD, manifest_current=True)

    assert _report(kept, matching, Copies(Copy.CURRENT, manifest_current=True))
    assert not _report(kept, matching, absent)
    assert not _report(kept, differing, ahead)

    assert capsys.readouterr().out.splitlines() == [
        "ok       OWN/ALPHA",
        "COPY     OWN/ALPHA",
        f"  copy     {absent.advice}",
        "DIFFERS  OWN/ALPHA",
        "  unlisted tms/new.tsw",
        f"  copy     {ahead.advice}",
    ]
    # What to do differs: a missing or stale copy is written here, a list that
    # is ahead means the catalogue has to catch up first.
    assert "`place`" in absent.advice
    assert "`place`" in Copies(Copy.BEHIND, manifest_current=True).advice
    assert "`git pull`" in ahead.advice
    assert "`git pull`" in Copies(Copy.DIFFERS, manifest_current=True).advice
