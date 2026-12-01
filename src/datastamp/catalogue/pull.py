"""Pull: one dataset, one way, from the mirror into the data root.

One machine fetches from the sources and keeps the copies, and something
carries its data root to a place rclone can read: the mirror. Any other
machine pulls from there what a project on it needs. Nothing arrives unasked,
and nothing flows back.

The mirror is an rclone path, `<remote>:<path>`, that the catalogue names. A
pull works where a fetch cannot: when the source has gone offline or serves a
newer state. It is judged like a fetch, by the dataset's `SHA256SUMS` alone,
and never records.

rclone copies, never syncs: nothing in the data root is deleted, and with
`--immutable` a file that is already there is never overwritten, so a mirror
that holds other bytes ends the pull instead of replacing a kept copy.
"""

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from datastamp import MANIFEST_NAME, SUMS_NAME, Verdict
from datastamp.catalogue.fetch import data_dir, place, verify
from datastamp.catalogue.manifest import CatalogueError, Dataset

# Copy one dataset folder of the mirror into its folder below the data root.
# The shared implementation is `rclone_copy`; a test passes a fake.
Transfer = Callable[[str, Path], None]

Run = Callable[..., subprocess.CompletedProcess[str]]

# rclone's exit code for a directory that is not there.
NOT_FOUND = 3


class PullError(Exception):
    """A dataset could not be copied from the mirror."""


def source_of(dataset: Dataset, mirror: str) -> str:
    """Return where the dataset lies on the mirror, `<mirror>/<id>`."""
    return f"{mirror.rstrip('/')}/{dataset.ident}"


def pull(dataset: Dataset, root: Path, mirror: str, transfer: Transfer) -> Verdict:
    """Copy one dataset from the mirror, then verify it against its SHA-256 list.

    Raises:
        CatalogueError: The dataset has no SHA-256 list, so a pull could not be judged.
        PullError: The transfer failed.
    """
    if not dataset.sums_file.is_file():
        raise CatalogueError(
            f"{dataset.ident}: no {dataset.sums_file.name}, nothing to judge a pull by"
        )
    transfer(source_of(dataset, mirror), data_dir(dataset, root))
    verdict = verify(dataset, root)
    if verdict.ok:
        place(dataset, root)
    return verdict


def rclone_copy(
    source: str, dest: Path, rate_limit: str | None = None, run: Run = subprocess.run
) -> None:
    """Copy a folder of an rclone remote into `dest`, one way, overwriting nothing.

    Args:
        source: `<remote>:<path>`, the dataset's folder on the mirror.
        dest: The dataset's folder below the data root.
        rate_limit: The download rate limit in curl's notation (`2500k`, `1m`),
            which rclone's `--bwlimit` reads the same way; None for full speed.
        run: `subprocess.run`, or a stand-in for a test.

    Raises:
        PullError: rclone is missing, the remote is not configured, the folder
            is not on the mirror, or the copy failed.
    """
    rclone = shutil.which("rclone")
    if rclone is None:
        raise PullError("rclone is not on PATH")
    remote = source.split(":", 1)[0] + ":"
    remotes = run([rclone, "listremotes"], capture_output=True, text=True)
    if remotes.returncode != 0 or remote not in remotes.stdout.split():
        raise PullError(
            f"no rclone remote '{remote}' on this machine (`rclone listremotes` names them)"
        )
    listing = run([rclone, "lsf", "--max-depth", "1", source], capture_output=True, text=True)
    if listing.returncode not in (0, NOT_FOUND):
        # No network, a refused login: the mirror was not read, so nothing is
        # known about what it holds.
        reason = listing.stderr.strip().splitlines()[-1:] or [f"rclone exit {listing.returncode}"]
        raise PullError(f"{source}: the mirror could not be read: {reason[0]}")
    if listing.returncode == NOT_FOUND or not listing.stdout.strip():
        raise PullError(f"{source} is not on the mirror")
    command = [rclone, "copy", "--immutable", source, str(dest)]
    # The copy of the catalogue entry at the dataset's root is no data: it
    # changes when a list grows or a manifest is edited, which --immutable
    # would take for a mirror holding other bytes. `pull` places this
    # machine's own copy after the verdict instead.
    for name in (MANIFEST_NAME, SUMS_NAME):
        command += ["--exclude", f"/{name}"]
    if rate_limit:
        command += ["--bwlimit", rate_limit]
    result = run(command, capture_output=True, text=True)
    if result.returncode != 0:
        reason = result.stderr.strip().splitlines()[-1:] or [f"rclone exit {result.returncode}"]
        raise PullError(
            f"{source}: {reason[0]} (nothing that was there has been overwritten; "
            "`verify` shows the folder)"
        )
