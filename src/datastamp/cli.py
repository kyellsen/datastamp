"""The command line: compare a folder with the list at its root, or name its state.

`verify` and `state` are read-only on purpose: which files a list names is
decided where the list is kept, not by whoever reads the folder. Keeping the
lists is `datastamp catalogue ...`, which needs the extra `catalogue`.
"""

import argparse
import sys
from pathlib import Path

from datastamp import __version__
from datastamp.sums import SUMS_NAME, SumsError, read_sums, state, verify


def _verify(folder: Path, names_only: bool) -> int:
    verdict = verify(folder, content=not names_only)
    count = len(read_sums(folder / SUMS_NAME))
    depth = "names only" if names_only else "content"
    if verdict.ok:
        print(f"ok       {folder}  ({count} files, {depth})")
        return 0
    print(f"DIFFERS  {folder}  ({count} files listed, {depth})")
    for label, names in (
        ("missing", verdict.missing),
        ("changed", verdict.changed),
        ("unlisted", verdict.unlisted),
    ):
        for name in names:
            print(f"  {label:<8} {name}")
    return 1


CATALOGUE = "catalogue"


def _catalogue(argv: list[str]) -> int:
    """Hand the rest of the line to the catalogue commands, if the extra is installed."""
    try:
        from datastamp.catalogue.cli import main as catalogue_main
    except ModuleNotFoundError as error:
        print(
            f"error: the catalogue commands need the extra: datastamp[catalogue] ({error.name} "
            "is not installed)",
            file=sys.stderr,
        )
        return 2
    return catalogue_main(argv)


def main(argv: list[str] | None = None) -> int:
    """Run one command; return 0 when the folder matches, 1 when it differs, 2 on an error."""
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == [CATALOGUE]:
        # Dispatched before parsing: the catalogue commands bring their own
        # parser and their own dependencies, which the core must not import.
        return _catalogue(argv[1:])
    parser = argparse.ArgumentParser(prog="datastamp", description=__doc__)
    parser.add_argument("--version", action="version", version=f"datastamp {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    verify_command = commands.add_parser(
        "verify", help=f"compare a folder with the {SUMS_NAME} at its root"
    )
    verify_command.add_argument(
        "--names",
        action="store_true",
        help="compare the file names only and hash nothing: quick, and blind to a changed file",
    )
    state_command = commands.add_parser(
        "state",
        help=f"print the SHA-256 of a folder's {SUMS_NAME}, the value that pins every file",
    )
    commands.add_parser(
        CATALOGUE,
        help="keep a catalogue: list, fetch, pull, verify, record, place, index (extra `catalogue`)",
        add_help=False,
    )
    for command in (verify_command, state_command):
        command.add_argument(
            "folder", nargs="?", type=Path, default=Path(), help="the folder; default: this one"
        )
    args = parser.parse_args(argv)

    try:
        if args.command == "state":
            print(state(args.folder))
            return 0
        return _verify(args.folder, args.names)
    except SumsError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
