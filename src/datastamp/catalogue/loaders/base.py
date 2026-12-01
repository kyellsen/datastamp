"""What a loader is: the one part of a fetch that differs from source to source.

Everything around it is shared and the same for every dataset: reading the
manifest, the download itself, and the SHA-256 comparison that decides whether
the fetch reproduced the recorded state. A loader only says how the bytes of
one version get into its folder.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from datastamp.catalogue.manifest import CatalogueError, Dataset, Version


@dataclass(frozen=True)
class RemoteFile:
    """One file at its source.

    Attributes:
        path: Where it goes, relative to the version's folder.
        url: Where it is fetched from.
        size: Its size in bytes as the source states it, if it does.
        checksum: Its checksum as the source publishes it, `<algorithm>:<hex>`.
    """

    path: str
    url: str
    size: int | None = None
    checksum: str | None = None


def saved_record(dataset: Dataset, version: Version, name: str | None = None) -> str:
    """Return the text of a source record kept beside the manifest.

    The record is the state of the source on the day the dataset was obtained.
    Loaders read it instead of asking the source again, so a fetch asks for
    exactly the files that were recorded.

    Args:
        dataset: The catalogue entry.
        version: The version whose `record` is read.
        name: Another file in the dataset's folder, for a source whose record
            is spread over several.

    Raises:
        CatalogueError: The version names no record, or the file is missing.
    """
    name = name or version.record
    if name is None:
        raise CatalogueError(f"{dataset.ident} {version.dir}: this loader needs `record`")
    path = dataset.directory / name
    if not path.is_file():
        raise CatalogueError(f"{path}: record named in the manifest is missing")
    return path.read_text(encoding="utf-8")


def source_url(dataset: Dataset, version: Version) -> str:
    """Return the version's `url`, for a source whose record does not hold its address.

    Raises:
        CatalogueError: The version names no `url`.
    """
    if version.url is None:
        raise CatalogueError(f"{dataset.ident} {version.dir}: this loader needs `url`")
    return version.url.rstrip("/")


# Fetch one remote file into a version's folder. The shared implementation is
# `datastamp.catalogue.download.download`; a test passes a fake.
Download = Callable[[RemoteFile, Path], None]


class Loader(Protocol):
    """Brings one version of a dataset into its folder."""

    def fetch(self, dataset: Dataset, version: Version, dest: Path, download: Download) -> None:
        """Put the version's files into `dest`, as the source delivers them.

        Must be safe to repeat: a second call on a complete folder changes
        nothing.
        """
        ...


class FileListLoader(ABC):
    """A loader for a source that is a list of files behind URLs.

    That covers most repositories (Zenodo, Dataverse, 4TU, HydroShare): the
    subclass says which files, the shared download fetches them. A source that
    is not a file list (a Git commit, an archive to unpack) implements
    `Loader.fetch` itself.
    """

    @abstractmethod
    def files(self, dataset: Dataset, version: Version) -> list[RemoteFile]:
        """Return the files of one version at their source."""

    def fetch(self, dataset: Dataset, version: Version, dest: Path, download: Download) -> None:
        """Download every file of the version into `dest`."""
        for remote in self.files(dataset, version):
            download(remote, dest)
