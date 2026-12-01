"""The shared steps around a dataset: fetch, verify, record, place.

The SHA-256 list in the catalogue is the recorded state of a dataset,
whichever way its files arrived: through a loader for a published dataset,
from a device for an own measurement. The folder that holds the files carries
a copy of the catalogue entry, so it explains and proves itself where the
catalogue is not at hand.
"""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from datastamp import (
    MANIFEST_NAME,
    SUMS_NAME,
    Verdict,
    compare,
    read_sums,
    unlisted_sums,
    write_sums,
)
from datastamp.catalogue.loaders import resolve
from datastamp.catalogue.loaders.base import Download
from datastamp.catalogue.manifest import CatalogueError, Dataset

COPY_HEADER = """\
# {ident}: a copy of this dataset's entry in the catalogue{where}.
# The catalogue is the original and `datastamp catalogue place` there rewrites
# this file: do not edit it here.
#
# SHA256SUMS beside this file names every file of the dataset. To check them
# with nothing but coreutils:
#
#     cd <this folder> && sha256sum -c SHA256SUMS
#
# A file SHA256SUMS does not name is found by `datastamp verify <this folder>`
# or by `rclone checksum sha256`.

"""


class Copy(StrEnum):
    """How the list in a dataset's folder relates to the one in the catalogue."""

    CURRENT = "current"
    ABSENT = "absent"
    BEHIND = "behind"
    AHEAD = "ahead"
    DIFFERS = "differs"


@dataclass(frozen=True)
class Copies:
    """The state of the two files a dataset's folder carries beside its data."""

    sums: Copy
    manifest_current: bool

    @property
    def current(self) -> bool:
        """Whether the folder carries exactly what the catalogue holds."""
        return self.sums is Copy.CURRENT and self.manifest_current

    @property
    def advice(self) -> str:
        """What to do about a copy that is not current, in one sentence."""
        if self.sums is Copy.AHEAD:
            return (
                "the folder's list names files this catalogue does not: "
                "the checkout here is older, `git pull`"
            )
        if self.sums is Copy.DIFFERS:
            return (
                "the folder's list contradicts the catalogue's: `git pull`, "
                "and if it still does, one of the two was rewritten"
            )
        if self.sums is Copy.ABSENT:
            return "the folder carries no copy of its catalogue entry yet: `place`"
        return "the folder's copy of the catalogue entry is stale: `place`"


def data_dir(dataset: Dataset, root: Path) -> Path:
    """Return the folder that holds the dataset's files.

    The manifest's `root` where it names one, otherwise the dataset's id
    below the data root.
    """
    if dataset.manifest.root is not None:
        return Path(dataset.manifest.root).expanduser()
    return root / dataset.ident


def _listed(dataset: Dataset) -> dict[str, str]:
    if not dataset.sums_file.is_file():
        raise CatalogueError(f"{dataset.ident}: no {dataset.sums_file.name} yet, run `record`")
    return read_sums(dataset.sums_file)


def verify(dataset: Dataset, root: Path, *, content: bool = True) -> Verdict:
    """Compare what is on disk with the dataset's SHA-256 list.

    Args:
        dataset: The catalogue entry.
        root: The data root.
        content: Hash every file; without it only the names are compared.

    Raises:
        CatalogueError: The dataset has no list yet (`record` writes one).
    """
    return compare(_listed(dataset), data_dir(dataset, root), content=content)


def manifest_copy(dataset: Dataset) -> str:
    """Return the text of the manifest as a dataset's folder carries it."""
    original = dataset.manifest_file.read_text(encoding="utf-8")
    where = f" {dataset.catalogue}" if dataset.catalogue else ""
    return COPY_HEADER.format(ident=dataset.ident, where=where) + original


def copies(dataset: Dataset, root: Path) -> Copies:
    """Compare the catalogue entry with the copy in the dataset's folder.

    A list only ever gains lines, so two lists that differ are told apart:
    the one that holds every line of the other is the newer one.

    Raises:
        CatalogueError: The dataset has no list yet.
    """
    folder = data_dir(dataset, root)
    manifest = folder / MANIFEST_NAME
    manifest_current = manifest.is_file() and manifest.read_text(encoding="utf-8") == manifest_copy(
        dataset
    )
    original = _listed(dataset).items()
    if not (folder / SUMS_NAME).is_file():
        return Copies(Copy.ABSENT, manifest_current)
    copy = read_sums(folder / SUMS_NAME).items()
    if copy == original:
        state = Copy.CURRENT
    elif copy < original:
        state = Copy.BEHIND
    elif copy > original:
        state = Copy.AHEAD
    else:
        state = Copy.DIFFERS
    return Copies(state, manifest_current)


def place(dataset: Dataset, root: Path, *, force: bool = False) -> list[str]:
    """Write the catalogue entry's copy into the dataset's folder.

    Args:
        dataset: The catalogue entry.
        root: The data root.
        force: Replace a list in the folder that holds lines the catalogue's
            does not. Only a deliberate change to recorded lines does.

    Returns:
        The names of the files written; empty when the copy was current.

    Raises:
        CatalogueError: The dataset has no list yet, its folder is not on
            this machine, or the folder's list is newer than the catalogue's.
    """
    folder = data_dir(dataset, root)
    if not folder.is_dir():
        raise CatalogueError(f"{dataset.ident}: {folder} is not on this machine")
    state = copies(dataset, root)
    if not force and state.sums in (Copy.AHEAD, Copy.DIFFERS):
        raise CatalogueError(f"{dataset.ident}: {state.advice}")
    written = []
    for name, text in (
        (MANIFEST_NAME, manifest_copy(dataset)),
        (SUMS_NAME, dataset.sums_file.read_text(encoding="utf-8")),
    ):
        target = folder / name
        if not target.is_file() or target.read_text(encoding="utf-8") != text:
            target.write_text(text, encoding="utf-8")
            written.append(name)
    return written


def fetch(dataset: Dataset, root: Path, download: Download) -> Verdict:
    """Fetch every live version with the dataset's loader, then verify.

    A folder that matches its list gets the catalogue entry's copy.

    Raises:
        CatalogueError: The dataset is kept, not fetched: its manifest names
            no loader.
    """
    if not dataset.fetched:
        raise CatalogueError(f"{dataset.ident}: nothing to fetch, its files are kept as recorded")
    loader = resolve(dataset)
    for version in dataset.live_versions:
        loader.fetch(dataset, version, data_dir(dataset, root) / version.dir, download)
    verdict = verify(dataset, root)
    if verdict.ok:
        place(dataset, root)
    return verdict


def listed_count(dataset: Dataset) -> int:
    """Return how many files the dataset's list names; none while it has no list."""
    return len(read_sums(dataset.sums_file)) if dataset.sums_file.is_file() else 0


def _named(name: str, paths: Collection[str]) -> bool:
    """Whether a listed file is one of the paths, or lies below one of them."""
    return any(
        path == "." or name == path.rstrip("/") or name.startswith(f"{path.rstrip('/')}/")
        for path in paths
    )


def record(dataset: Dataset, root: Path, *, replace: Collection[str] = ()) -> int:
    """Add the files the dataset's list does not name yet, then place the copy.

    The act that fixes a state. A line once written stays: a file the list
    names is not read again, and `verify` is what says whether it changed.
    The diff of the list in Git is the review.

    Args:
        dataset: The catalogue entry.
        root: The data root.
        replace: Files or folders, relative to the dataset's folder, whose
            lines are written again from what is on disk: a file that changed
            gets its new line, one that is gone loses its line. The one way a
            recorded line changes — for a correction made on purpose, never
            to make a failing `verify` pass. Nothing that is not named is
            touched.

    Returns:
        The number of files the list names afterwards.

    Raises:
        CatalogueError: The dataset has no files on disk, the folder's list
            is newer than the catalogue's, or a path to replace names no
            recorded file.
    """
    folder = data_dir(dataset, root)
    listed = read_sums(dataset.sums_file) if dataset.sums_file.is_file() else {}
    unknown = [path for path in replace if not any(_named(name, [path]) for name in listed)]
    if unknown:
        raise CatalogueError(f"{dataset.ident}: no recorded file at {', '.join(unknown)}")
    if listed and not replace:
        # Recording into a catalogue that is older than the folder would hash
        # again what another machine has already recorded.
        state = copies(dataset, root)
        if state.sums is Copy.AHEAD:
            raise CatalogueError(f"{dataset.ident}: {state.advice}")
    kept = {name: digest for name, digest in listed.items() if not _named(name, replace)}
    sums = kept | unlisted_sums(kept, folder)
    if not sums:
        raise CatalogueError(f"{dataset.ident}: nothing below {folder} to record")
    if sums != listed:
        write_sums(dataset.sums_file, sums)
    place(dataset, root, force=bool(replace))
    return len(sums)
