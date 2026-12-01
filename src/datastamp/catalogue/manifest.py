"""The manifest of one dataset: what it is, where it came from, each version.

The schema is documented for readers in `catalogue/README.md`; this module is
its definition. Unknown keys are refused, so a typo in a manifest fails the
catalogue test instead of being ignored.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from datastamp import MANIFEST_NAME, SUMS_NAME

SCHEMA = 2

__all__ = [
    "MANIFEST_NAME",
    "SCHEMA",
    "SUMS_NAME",
    "CatalogueError",
    "Content",
    "Dataset",
    "FileEntry",
    "Manifest",
    "Version",
    "load_catalogue",
    "load_dataset",
    "select",
]


class CatalogueError(Exception):
    """The catalogue contradicts itself or lacks what a command needs."""


class FileEntry(BaseModel):
    """One file of a version, as the repository published it."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    file: str
    size: int = Field(alias="bytes")
    md5: str | None = None
    what: str = ""


class Version(BaseModel):
    """One published version of a dataset and the folder it is fetched into."""

    model_config = ConfigDict(extra="forbid")

    dir: str
    version: str
    doi: str | None = None
    published: str | None = None
    obtained: str
    record: str | None = None
    url: str | None = None
    removed: str | None = None
    files: list[FileEntry] = []


class Content(BaseModel):
    """One part of a dataset that is described as a folder, not file by file."""

    model_config = ConfigDict(extra="forbid")

    path: str
    what: str


class Manifest(BaseModel):
    """What `manifest.yaml` holds.

    A manifest with a `loader` is an order: it names a source the files are
    fetched from, version by version. One without is a dataset that is kept
    where it was recorded — an own measurement — and grows in place.
    """

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    schema_version: int = Field(alias="schema")
    dataset: str
    name: str
    repository: str
    loader: str | None = None
    root: str | None = None
    concept_doi: str | None = None
    licence: str
    cite: list[str] = []
    zotero: list[str] = []
    used_by: list[str] = []
    summary: str = ""
    contents: list[Content] = []
    versions: list[Version] = []

    @model_validator(mode="after")
    def _a_kept_dataset_names_its_folder_and_no_version(self) -> Self:
        if self.loader is None and self.root is None:
            raise ValueError("without `loader` the files are kept where they are: name `root`")
        if self.loader is None and self.versions:
            raise ValueError("without `loader` there are no `versions`: the dataset grows in place")
        return self


@dataclass(frozen=True)
class Dataset:
    """A catalogue entry: its id, its folder in the catalogue, its manifest."""

    ident: str
    directory: Path
    manifest: Manifest
    # How the catalogue names itself, for the copy of an entry that lies in a
    # dataset's folder; empty where nobody said.
    catalogue: str = ""

    @property
    def sums_file(self) -> Path:
        """The SHA-256 list of every file of this dataset, relative to its data folder."""
        return self.directory / SUMS_NAME

    @property
    def manifest_file(self) -> Path:
        """The manifest this entry was read from."""
        return self.directory / MANIFEST_NAME

    @property
    def fetched(self) -> bool:
        """Whether the manifest names a source to fetch from; a dataset without one is kept."""
        return self.manifest.loader is not None

    @property
    def live_versions(self) -> list[Version]:
        """The versions that are kept on disk; a removed one stays in the manifest only."""
        return [version for version in self.manifest.versions if version.removed is None]


def load_dataset(directory: Path, catalogue: str = "") -> Dataset:
    """Read and validate the manifest in one catalogue folder.

    Raises:
        CatalogueError: The manifest is missing, malformed, of another schema,
            or names a dataset other than its folder.
    """
    path = directory / MANIFEST_NAME
    if not path.is_file():
        raise CatalogueError(f"{path}: no manifest")
    try:
        manifest = Manifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (yaml.YAMLError, ValueError) as error:
        raise CatalogueError(f"{path}: {error}") from error
    if manifest.schema_version != SCHEMA:
        raise CatalogueError(f"{path}: schema {manifest.schema_version}, expected {SCHEMA}")
    if manifest.dataset != directory.name:
        raise CatalogueError(f"{path}: dataset '{manifest.dataset}' in folder '{directory.name}'")
    return Dataset(
        ident=f"{directory.parent.name}/{directory.name}",
        directory=directory,
        manifest=manifest,
        catalogue=catalogue,
    )


def load_catalogue(entries: Path, catalogue: str = "") -> list[Dataset]:
    """Read every dataset below the folder of entries, sorted by id.

    Args:
        entries: The folder that holds one `<REPOSITORY>/<DATASET>/` per dataset.
        catalogue: How the catalogue names itself in the copies it places.
    """
    return [
        load_dataset(path.parent, catalogue)
        for path in sorted(entries.glob(f"*/*/{MANIFEST_NAME}"))
    ]


def select(datasets: list[Dataset], idents: list[str]) -> list[Dataset]:
    """Pick the datasets named, or all of them when none is named.

    Raises:
        CatalogueError: An id is not in the catalogue.
    """
    if not idents:
        return datasets
    by_ident = {dataset.ident: dataset for dataset in datasets}
    unknown = [ident for ident in idents if ident not in by_ident]
    if unknown:
        known = ", ".join(by_ident) or "none"
        raise CatalogueError(f"not in the catalogue: {', '.join(unknown)} (known: {known})")
    return [by_ident[ident] for ident in idents]
