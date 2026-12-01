"""The shared download: one remote file into a folder, checked against its source.

curl does the transfer, hashlib the checksum. curl because the hard part of
fetching a multi-gigabyte archive is the line, not the request: it continues a
partial file, gives up on a stalled connection and limits its rate, each with
one option, and it is `/usr/bin/curl` on every machine.

A file arrives as `<name>.part` and takes its name only once its size and
checksum match what the source published. An interrupted fetch therefore
leaves a partial file that the next one continues, and never a file that looks
complete and is not.

Which failure is worth another attempt is decided here, not by curl's
`--retry`: every attempt is a new curl that continues the partial file, and a
failure that will not go away (a missing file, a full disk) ends the fetch at
once. `--retry-all-errors` does neither: it tried a file that does not exist
six times over fifty seconds.
"""

import hashlib
import logging
import subprocess
import time
from pathlib import Path

from datastamp.catalogue.loaders.base import RemoteFile

log = logging.getLogger(__name__)

# Below 1 kB/s for a minute counts as stalled. The HTTP status goes to stdout
# so a refusal that passes (429, 503) can be told from one that does not (404).
CURL = [
    "curl",
    "--fail",
    "--location",
    "--silent",
    "--show-error",
    "--connect-timeout",
    "30",
    "--speed-limit",
    "1024",
    "--speed-time",
    "60",
    "--write-out",
    "%{http_code}",
]

# A transfer is tried five times, pausing 10, 20, 40 and 80 seconds in between.
ATTEMPTS = 5
PAUSE_SECONDS = 10

# curl exit codes that another attempt does not cure: unsupported protocol,
# malformed URL, write error (a full disk), unreadable file:// source.
PERMANENT = {1, 3, 23, 37}
# The server refused the request (--fail); permanent unless the status says wait.
HTTP_ERROR = 22
TRANSIENT_STATUS = {"408", "429", "500", "502", "503", "504"}
# The server cannot continue a partial file: start that file over.
NO_RESUME = {33, 36}


class DownloadError(Exception):
    """A file could not be fetched as its source describes it."""


def target_of(remote: RemoteFile, dest: Path) -> Path:
    """Return where a remote file lands, refusing a path that leaves the folder.

    The path comes from a third party's record, so it is not trusted to stay
    below `dest`.

    Raises:
        DownloadError: The path is absolute or climbs out of `dest`.
    """
    target = (dest / remote.path).resolve()
    if not target.is_relative_to(dest.resolve()) or target == dest.resolve():
        raise DownloadError(f"{remote.path}: not a path below {dest}")
    return target


def mismatch(path: Path, remote: RemoteFile) -> str | None:
    """Say how a file differs from what its source published, or None if it does not.

    Raises:
        DownloadError: The source names a checksum algorithm hashlib does not have.
    """
    size = path.stat().st_size
    if remote.size is not None and size != remote.size:
        return f"{size} bytes, the source says {remote.size}"
    if remote.checksum is not None:
        algorithm, _, expected = remote.checksum.partition(":")
        try:
            with path.open("rb") as handle:
                actual = hashlib.file_digest(handle, algorithm).hexdigest()
        except ValueError as error:
            raise DownloadError(f"{remote.path}: checksum '{remote.checksum}': {error}") from error
        if actual != expected.lower():
            return f"{algorithm} {actual}, the source says {expected}"
    return None


def _transfer(remote: RemoteFile, part: Path, rate_limit: str | None) -> None:
    """Bring the partial file to its end, trying again where that can help."""
    for attempt in range(1, ATTEMPTS + 1):
        # A partial file is only continued when the source states the size:
        # without it a complete partial file cannot be told from an incomplete
        # one, and the server answers a range past the end with an error.
        resumable = remote.size is not None and part.is_file()
        if not resumable:
            part.unlink(missing_ok=True)
        elif part.stat().st_size == remote.size:
            return
        command = [*CURL, "--output", str(part)]
        if resumable:
            command += ["--continue-at", "-"]
        if rate_limit:
            command += ["--limit-rate", rate_limit]
        log.info("  get      %s", remote.path)
        try:
            result = subprocess.run([*command, remote.url], capture_output=True, text=True)
        except FileNotFoundError as error:
            raise DownloadError(f"{remote.path}: curl is not on PATH") from error
        if result.returncode == 0:
            return
        if result.returncode in NO_RESUME and resumable:
            part.unlink()
            continue
        refused = result.returncode == HTTP_ERROR and result.stdout.strip() not in TRANSIENT_STATUS
        reason = result.stderr.strip() or f"curl exit {result.returncode}"
        if refused or result.returncode in PERMANENT:
            raise DownloadError(f"{remote.path}: {reason}")
        if attempt == ATTEMPTS:
            raise DownloadError(f"{remote.path}: {reason} ({ATTEMPTS} attempts)")
        time.sleep(PAUSE_SECONDS * 2 ** (attempt - 1))


def download(remote: RemoteFile, dest: Path, rate_limit: str | None = None) -> None:
    """Fetch one remote file into `dest` and check it against size and checksum.

    A file that is already there and matches is left alone; one that does not
    match is fetched again.

    Args:
        remote: The file at its source.
        dest: The version's folder.
        rate_limit: curl's `--limit-rate` (`2500k`, `1m`); None for full speed.

    Raises:
        DownloadError: The transfer failed, or the file is not what the source
            said it would be.
    """
    target = target_of(remote, dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_file() and mismatch(target, remote) is None:
        return

    part = target.with_name(f"{target.name}.part")
    _transfer(remote, part, rate_limit)

    problem = mismatch(part, remote)
    if problem is not None:
        # Continuing these bytes would never produce the right file.
        part.unlink()
        raise DownloadError(f"{remote.path}: {problem}")
    part.replace(target)
