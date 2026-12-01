"""Where a catalogue is and where its datasets go. Read once, at the entry point.

A catalogue is marked by a `datastamp.toml` at its root, the way a repository
is marked by `.git`: a command finds the one that holds the directory it runs
in. The file holds what is the same on every machine, in Git; a `.env` beside
it holds what one machine does differently.

    name = "~/catalogue"               # how a placed copy names this catalogue
    entries = "catalogue"              # the folder of <REPOSITORY>/<DATASET>/
    data_root = "~/datasets"           # where a dataset's folder lies by default
    mirror = "remote:/datasets"        # the rclone path `pull` copies from
    data_root_readme = "catalogue/DATA_ROOT.md"   # placed at the data root

Every key but `data_root` is optional.
"""

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from datastamp.catalogue.manifest import CatalogueError

MARKER = "datastamp.toml"

# Names the directory that holds the marker, for a command run from elsewhere.
ENV_CATALOGUE = "DATASTAMP_CATALOGUE"
# What one machine does differently, in the environment or the `.env` beside
# the marker.
ENV_DATA_ROOT = "DATASTAMP_DATA_ROOT"
ENV_MIRROR = "DATASTAMP_MIRROR"
ENV_RATE_LIMIT = "DATASTAMP_RATE_LIMIT"

KEYS = {"name", "entries", "data_root", "mirror", "data_root_readme"}


@dataclass(frozen=True)
class Settings:
    """One catalogue as one machine sees it."""

    home: Path
    name: str
    entries: Path
    data_root: Path
    mirror: str | None
    rate_limit: str | None
    data_root_readme: Path | None


def find_home(start: Path, environ: Mapping[str, str]) -> Path:
    """Return the directory that holds the catalogue's marker.

    `DATASTAMP_CATALOGUE` where it is set, otherwise `start` or the nearest
    directory above it with a `datastamp.toml`.

    Raises:
        CatalogueError: The variable names a directory without a marker, or no
            directory from `start` upward has one.
    """
    named = environ.get(ENV_CATALOGUE)
    if named:
        home = Path(named).expanduser()
        if not (home / MARKER).is_file():
            raise CatalogueError(f"{ENV_CATALOGUE}={named}: no {MARKER} there")
        return home.resolve()
    for directory in (start.resolve(), *start.resolve().parents):
        if (directory / MARKER).is_file():
            return directory
    raise CatalogueError(
        f"no {MARKER} in {start.resolve()} or above it: run this in a catalogue, "
        f"or name one with {ENV_CATALOGUE}"
    )


def load(start: Path | None = None, environ: Mapping[str, str] | None = None) -> Settings:
    """Read the catalogue that holds `start`, with this machine's own settings applied.

    Args:
        start: Where to look from; the current directory when omitted.
        environ: The environment; the process's own when omitted. It wins
            over the `.env` beside the marker.

    Raises:
        CatalogueError: No catalogue is found, its marker is malformed, holds
            an unknown key, or names no `data_root`.
    """
    environ = os.environ if environ is None else environ
    home = find_home(start or Path.cwd(), environ)
    marker = home / MARKER
    try:
        table = tomllib.loads(marker.read_text(encoding="utf-8"))
    except tomllib.TOMLDecodeError as error:
        raise CatalogueError(f"{marker}: {error}") from error
    unknown = sorted(table.keys() - KEYS)
    if unknown:
        raise CatalogueError(f"{marker}: unknown key {', '.join(unknown)}")
    local = {key: value for key, value in dotenv_values(home / ".env").items() if value}
    machine = {**local, **{key: value for key, value in environ.items() if value}}
    data_root = machine.get(ENV_DATA_ROOT) or table.get("data_root")
    if not data_root:
        raise CatalogueError(f"{marker}: no data_root, and no {ENV_DATA_ROOT} on this machine")
    readme = table.get("data_root_readme")
    return Settings(
        home=home,
        name=str(table.get("name", "")),
        entries=home / str(table.get("entries", "catalogue")),
        data_root=Path(str(data_root)).expanduser(),
        mirror=machine.get(ENV_MIRROR) or table.get("mirror"),
        rate_limit=machine.get(ENV_RATE_LIMIT),
        data_root_readme=home / str(readme) if readme else None,
    )
