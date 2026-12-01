from collections.abc import Callable
from pathlib import Path

import pytest

from datastamp.catalogue.manifest import (
    CatalogueError,
    Dataset,
    load_catalogue,
    load_dataset,
    select,
)

MakeDataset = Callable[..., Dataset]


@pytest.mark.unit
def test_the_id_is_repository_folder_and_dataset_folder(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(catalogue / "ZENODO" / "ALPHA")

    assert dataset.ident == "ZENODO/ALPHA"
    assert [version.dir for version in dataset.live_versions] == ["v1"]


@pytest.mark.unit
def test_a_manifest_naming_another_dataset_than_its_folder_is_refused(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    with pytest.raises(CatalogueError, match="in folder 'ALPHA'"):
        make_dataset(catalogue / "ZENODO" / "ALPHA", dataset="BETA")


@pytest.mark.unit
def test_an_unknown_key_is_refused_not_ignored(catalogue: Path, make_dataset: MakeDataset) -> None:
    with pytest.raises(CatalogueError, match="licnce"):
        make_dataset(catalogue / "ZENODO" / "ALPHA", licnce="CC0-1.0")


@pytest.mark.unit
def test_another_schema_is_refused(catalogue: Path, make_dataset: MakeDataset) -> None:
    with pytest.raises(CatalogueError, match="schema 1"):
        make_dataset(catalogue / "ZENODO" / "ALPHA", schema=1)


@pytest.mark.unit
def test_a_folder_without_manifest_is_an_error(catalogue: Path) -> None:
    with pytest.raises(CatalogueError, match="no manifest"):
        load_dataset(catalogue / "ZENODO" / "ALPHA")


@pytest.mark.unit
def test_a_removed_version_is_not_live(catalogue: Path, make_dataset: MakeDataset) -> None:
    dataset = make_dataset(
        catalogue / "ZENODO" / "ALPHA",
        versions=[
            {"dir": "v1", "version": "v1", "obtained": "2026-01-01", "removed": "2026-11-18"},
            {"dir": "v2", "version": "v2", "obtained": "2026-11-18"},
        ],
    )

    assert [version.dir for version in dataset.live_versions] == ["v2"]


@pytest.mark.unit
def test_select_returns_all_without_ids_and_refuses_an_unknown_one(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    make_dataset(catalogue / "ZENODO" / "ALPHA")
    make_dataset(catalogue / "DRYAD" / "BETA")
    datasets = load_catalogue(catalogue)

    assert [dataset.ident for dataset in select(datasets, [])] == ["DRYAD/BETA", "ZENODO/ALPHA"]
    assert [dataset.ident for dataset in select(datasets, ["ZENODO/ALPHA"])] == ["ZENODO/ALPHA"]
    with pytest.raises(CatalogueError, match="ZENODO/GAMMA"):
        select(datasets, ["ZENODO/GAMMA"])


@pytest.mark.unit
def test_a_manifest_without_a_loader_is_a_kept_dataset_that_names_its_folder(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    kept = make_dataset(
        catalogue / "OWN" / "ALPHA",
        loader=None,
        versions=[],
        root="~/data/project/data/raw",
        contents=[{"path": "tms", "what": "what the sensors wrote"}],
    )
    fetched = make_dataset(catalogue / "ZENODO" / "BETA")

    assert not kept.fetched
    assert kept.live_versions == []
    assert [part.path for part in kept.manifest.contents] == ["tms"]
    assert fetched.fetched


@pytest.mark.unit
def test_a_kept_dataset_without_a_folder_or_with_versions_is_refused(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    with pytest.raises(CatalogueError, match="name `root`"):
        make_dataset(catalogue / "OWN" / "ALPHA", loader=None, versions=[])
    with pytest.raises(CatalogueError, match="grows in place"):
        make_dataset(catalogue / "OWN" / "BETA", loader=None, root="~/data/x")
