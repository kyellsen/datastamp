"""SHA-256 lists: what a folder's files must be, and whether the folder matches.

A list is a text file in `sha256sum`'s own format, one line per file, the
paths relative to the folder it describes. So a list is checked without this
package too: `cd <folder> && sha256sum -c SHA256SUMS`.

Paths are written bare, `tms/a.tsw`, not `./tms/a.tsw`. `sha256sum` reads
both, but `rclone checksum` compares the names as they stand and matches
nothing behind a `./`; written bare, a list has two independent checkers.
Both forms are read. A line GNU `sha256sum` escaped is read as well, but none
is written: a name with a line break is refused.
"""

import hashlib
import string
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

SUMS_NAME = "SHA256SUMS"
MANIFEST_NAME = "manifest.yaml"

# What lies at a recorded folder's root beside its data: the list itself and
# the description of the folder. Neither is listed, neither counts as unlisted.
BESIDE: frozenset[str] = frozenset({SUMS_NAME, MANIFEST_NAME})

_HEX_LENGTH = 64
# GNU `sha256sum` puts a backslash in front of a line whose name it escaped.
# Such a line is read here; none is written (`_line`).
_UNESCAPES = {"\\": "\\", "n": "\n", "r": "\r"}


class SumsError(Exception):
    """A list is missing or malformed, or a file is not what its list says."""


@dataclass(frozen=True)
class Verdict:
    """How a folder differs from its list. Empty in all three means identical."""

    missing: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    unlisted: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Whether the folder holds exactly the listed files with the listed content."""
        return not (self.missing or self.changed or self.unlisted)


def sha256(path: Path) -> str:
    """Return the SHA-256 of a file as lower-case hex."""
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def tree_files(root: Path, exclude: Collection[str] = BESIDE) -> list[str]:
    """Name every file below a folder by its POSIX path relative to it, sorted.

    Args:
        root: The folder; one that does not exist holds no files.
        exclude: Paths relative to `root` that are not data.
    """
    if not root.is_dir():
        return []
    names = (path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file())
    return sorted(name for name in names if name not in exclude)


def tree_sums(root: Path, exclude: Collection[str] = BESIDE) -> dict[str, str]:
    """Hash every file below a folder, keyed by its POSIX path relative to it."""
    return {name: sha256(root / name) for name in tree_files(root, exclude)}


def _unescape(name: str) -> str:
    out: list[str] = []
    chars = iter(name)
    for char in chars:
        if char != "\\":
            out.append(char)
            continue
        follower = next(chars, "")
        out.append(_UNESCAPES.get(follower, "\\" + follower))
    return "".join(out)


def read_sums(file: Path) -> dict[str, str]:
    """Read a `sha256sum` list into {relative path: hex}.

    Blank lines and lines starting with `#` are skipped, as `sha256sum -c`
    skips them.

    Raises:
        SumsError: The file is missing, or a line is not `<hex>  <name>`.
    """
    try:
        text = file.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise SumsError(f"{file}: no list") from error
    sums: dict[str, str] = {}
    # Split at the line feed alone: a name may hold any other character that
    # `str.splitlines` would break at.
    for number, raw in enumerate(text.split("\n"), start=1):
        if not raw.strip() or raw.startswith("#"):
            continue
        escaped = raw.startswith("\\")
        line = raw[1:] if escaped else raw
        digest, mark, name = (
            line[:_HEX_LENGTH],
            line[_HEX_LENGTH : _HEX_LENGTH + 2],
            line[_HEX_LENGTH + 2 :],
        )
        # Two spaces mark a file read as text, a space and an asterisk one read
        # as binary; the digest is the same either way.
        if (
            len(digest) != _HEX_LENGTH
            or not all(char in string.hexdigits for char in digest)
            or mark not in ("  ", " *")
            or not name
        ):
            raise SumsError(f"{file}:{number}: not a sha256sum line")
        sums[(_unescape(name) if escaped else name).removeprefix("./")] = digest.lower()
    return sums


def _line(name: str, digest: str) -> str:
    # GNU sha256sum would escape such a name and mark the line with a leading
    # backslash, a form that other checkers (uutils' sha256sum, rclone) do not
    # read. A list every checker reads is worth more than a file name with a
    # line break in it, so that name is refused; a backslash needs no escape
    # as long as the line carries no mark.
    if "\n" in name or "\r" in name:
        raise SumsError(f"a file name with a line break cannot be listed: {name!r}")
    return f"{digest}  {name}\n"


def write_sums(file: Path, sums: Mapping[str, str]) -> None:
    """Write {relative path: hex} as a `sha256sum` list, sorted by path.

    Raises:
        SumsError: A name holds a line break; nothing is written then.
    """
    lines = [_line(name, digest) for name, digest in sorted(sums.items())]
    file.write_text("".join(lines) or "\n", encoding="utf-8")


def compare(
    expected: Mapping[str, str],
    root: Path,
    *,
    content: bool = True,
    exclude: Collection[str] = BESIDE,
) -> Verdict:
    """Compare a folder with a list: files missing, changed, or not listed.

    Args:
        expected: The list, {relative path: hex}.
        root: The folder the paths are relative to.
        content: Hash every listed file. Without it only the names are
            compared, which takes milliseconds where hashing takes minutes,
            and `changed` stays empty.
        exclude: Paths relative to `root` that are not data.
    """
    present = set(tree_files(root, exclude))
    listed = sorted(expected)
    changed = (
        [name for name in listed if name in present and sha256(root / name) != expected[name]]
        if content
        else []
    )
    return Verdict(
        missing=[name for name in listed if name not in present],
        changed=changed,
        unlisted=sorted(present - expected.keys()),
    )


def unlisted_sums(
    expected: Mapping[str, str], root: Path, exclude: Collection[str] = BESIDE
) -> dict[str, str]:
    """Hash the files below a folder that a list does not name yet.

    What recording adds. A file the list already names is not read: its line
    stays as it is, whatever the file holds now, and `compare` is what says
    so.
    """
    return {name: sha256(root / name) for name in tree_files(root, exclude) if name not in expected}


def verify(folder: Path, *, content: bool = True) -> Verdict:
    """Compare a folder with the list at its root.

    Raises:
        SumsError: The folder has no list, or the list is malformed.
    """
    return compare(read_sums(folder / SUMS_NAME), folder, content=content)


def state(folder: Path) -> str:
    """Return the SHA-256 of the list at a folder's root.

    One value that pins every listed file: a result that names it names the
    exact data it was computed from.

    Raises:
        SumsError: The folder has no list.
    """
    file = folder / SUMS_NAME
    if not file.is_file():
        raise SumsError(f"{file}: no list")
    return sha256(file)


def checked(folder: Path, name: str) -> Path:
    """Return a file's path after its content matched the list at the folder's root.

    For a program that wants to read only what was recorded. It reads the
    whole list on every call; a caller with many files reads it once with
    `read_sums` and compares `sha256` itself.

    Args:
        folder: The recorded folder.
        name: The file's POSIX path relative to it.

    Raises:
        SumsError: The folder has no list, the list does not name the file,
            the file is missing, or its content differs.
    """
    sums = read_sums(folder / SUMS_NAME)
    path = folder / name
    if name not in sums:
        raise SumsError(f"{path}: not in {folder / SUMS_NAME}")
    if not path.is_file():
        raise SumsError(f"{path}: listed but missing")
    actual = sha256(path)
    if actual != sums[name]:
        raise SumsError(f"{path}: SHA-256 {actual}, the list says {sums[name]}")
    return path
