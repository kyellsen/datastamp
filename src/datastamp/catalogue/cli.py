"""The catalogue commands: list, fetch, pull, verify, record, place, index.

Each runs on the catalogue that holds the current directory, or the one
`DATASTAMP_CATALOGUE` names.
"""

import argparse
import logging
import shutil
import sys
from functools import partial

from datastamp import SumsError, Verdict
from datastamp.catalogue import config
from datastamp.catalogue.config import Settings
from datastamp.catalogue.download import DownloadError, download
from datastamp.catalogue.fetch import (
    Copies,
    copies,
    data_dir,
    fetch,
    listed_count,
    place,
    record,
    verify,
)
from datastamp.catalogue.index import INDEX_NAME, render
from datastamp.catalogue.manifest import CatalogueError, Dataset, load_catalogue, select
from datastamp.catalogue.pull import PullError, pull, rclone_copy

KEPT = "kept"


def _report(dataset: Dataset, verdict: Verdict, copy: Copies | None = None) -> bool:
    """Print how a dataset's folder compares with the catalogue; return whether it matches."""
    stale = copy is not None and not copy.current
    if verdict.ok and not stale:
        print(f"ok       {dataset.ident}")
        return True
    print(f"{'DIFFERS' if not verdict.ok else 'COPY':<8} {dataset.ident}")
    for label, names in (
        ("missing", verdict.missing),
        ("changed", verdict.changed),
        ("unlisted", verdict.unlisted),
    ):
        for name in names:
            print(f"  {label:<8} {name}")
    if copy is not None and stale:
        print(f"  {'copy':<8} {copy.advice}")
    return False


def _place_readme(settings: Settings) -> None:
    """Keep the data root's README the catalogue's copy, so the tree explains itself."""
    source = settings.data_root_readme
    if source is None or not source.is_file():
        return
    target = settings.data_root / "README.md"
    if not target.is_file() or target.read_bytes() != source.read_bytes():
        settings.data_root.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)


def _list(datasets: list[Dataset], settings: Settings, _: argparse.Namespace) -> bool:
    for dataset in datasets:
        versions = ", ".join(version.dir for version in dataset.live_versions) or "-"
        here = data_dir(dataset, settings.data_root).is_dir()
        absent = "not fetched" if dataset.fetched else "not here"
        print(
            f"{dataset.ident:<34} {versions:<12} {dataset.manifest.loader or KEPT:<12} "
            f"{'on disk' if here else absent}"
        )
    return True


def _fetch(datasets: list[Dataset], settings: Settings, _: argparse.Namespace) -> bool:
    _place_readme(settings)
    transfer = partial(download, rate_limit=settings.rate_limit)
    results = []
    for dataset in datasets:
        if not dataset.fetched:
            # No source to ask: its files came from a device, and a lost one
            # comes back from the backup.
            print(f"{KEPT:<8} {dataset.ident}")
            continue
        print(f"fetch    {dataset.ident}", flush=True)
        # One dataset that cannot be judged (a new one has no list yet) does
        # not keep the others from being fetched.
        try:
            results.append(_report(dataset, fetch(dataset, settings.data_root, transfer)))
        except CatalogueError as error:
            print(f"UNJUDGED {error}")
            results.append(False)
    return all(results)


def _pull(datasets: list[Dataset], settings: Settings, _: argparse.Namespace) -> bool:
    if settings.mirror is None:
        raise CatalogueError(
            f"no mirror: name one in {config.MARKER} or as {config.ENV_MIRROR} on this machine"
        )
    _place_readme(settings)
    transfer = partial(rclone_copy, rate_limit=settings.rate_limit)
    results = []
    for dataset in datasets:
        print(f"pull     {dataset.ident}", flush=True)
        try:
            verdict = pull(dataset, settings.data_root, settings.mirror, transfer)
        except (CatalogueError, PullError) as error:
            print(f"FAILED   {error}")
            results.append(False)
            continue
        if not _report(dataset, verdict):
            print("  the mirror does not hold the recorded state; nothing was overwritten")
        results.append(verdict.ok)
    return all(results)


def _verify(datasets: list[Dataset], settings: Settings, args: argparse.Namespace) -> bool:
    # Every dataset is checked before the verdict, so one failure does not hide another.
    results = []
    for dataset in datasets:
        verdict = verify(dataset, settings.data_root, content=not args.names)
        # A folder that is not on this machine has no copy to be stale.
        here = data_dir(dataset, settings.data_root).is_dir()
        copy = copies(dataset, settings.data_root) if here else None
        results.append(_report(dataset, verdict, copy))
    return all(results)


def _record(datasets: list[Dataset], settings: Settings, args: argparse.Namespace) -> bool:
    for dataset in datasets:
        before = listed_count(dataset)
        total = record(dataset, settings.data_root, replace=args.replace)
        how = f"{total - before:+d} files" if args.replace else f"{total - before} added"
        print(f"recorded {dataset.ident}: {total} files, {how}")
        for path in args.replace:
            print(f"  replaced {path}")
    return True


def _place(datasets: list[Dataset], settings: Settings, _: argparse.Namespace) -> bool:
    results = []
    for dataset in datasets:
        if not data_dir(dataset, settings.data_root).is_dir():
            continue
        try:
            written = place(dataset, settings.data_root)
        except CatalogueError as error:
            print(f"REFUSED  {error}")
            results.append(False)
            continue
        print(f"{'placed' if written else 'current':<8} {dataset.ident}")
        results.append(True)
    return all(results)


def _index(datasets: list[Dataset], settings: Settings, check: bool) -> bool:
    target = settings.entries / INDEX_NAME
    wanted = render(datasets)
    current = target.read_text(encoding="utf-8") if target.is_file() else None
    if current == wanted:
        return True
    shown = target.relative_to(settings.home)
    if check:
        print(f"{shown} is stale: run `index`")
        return False
    target.write_text(wanted, encoding="utf-8")
    print(f"wrote    {shown}")
    return True


COMMANDS = {
    "list": (_list, "show the catalogue and what is on disk"),
    "fetch": (_fetch, "download into the data root, then verify"),
    "pull": (_pull, "copy from the mirror into the data root, then verify"),
    "verify": (_verify, "compare the folders with the recorded SHA-256 lists"),
    "record": (_record, "add the files a dataset's SHA-256 list does not name yet"),
    "place": (_place, "write each catalogue entry's copy into its dataset's folder"),
}


def main(argv: list[str] | None = None, prog: str = "datastamp catalogue") -> int:
    """Run one command; return the exit code (1 when anything differs or fails)."""
    parser = argparse.ArgumentParser(prog=prog, description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    parsers = {}
    for name, (_, text) in COMMANDS.items():
        parsers[name] = commands.add_parser(name, help=text)
        parsers[name].add_argument(
            "ids",
            nargs="+" if name in ("record", "pull") else "*",
            metavar="ID",
            help="<REPOSITORY>/<DATASET>"
            + ("" if name in ("record", "pull") else "; all when none is given"),
        )
    parsers["verify"].add_argument(
        "--names",
        action="store_true",
        help="compare the file names only and hash nothing: quick, and blind to a changed file",
    )
    parsers["record"].add_argument(
        "--replace",
        nargs="+",
        default=[],
        metavar="PATH",
        help="files or folders, relative to the dataset's folder, whose recorded lines are "
        "written again from disk: the one way a line changes, for a correction made on purpose",
    )
    index = commands.add_parser("index", help="write the catalogue's table of contents")
    index.add_argument("--check", action="store_true", help="fail if it is stale; write nothing")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    try:
        settings = config.load()
        everything = load_catalogue(settings.entries, settings.name)
        if args.command == "index":
            succeeded = _index(everything, settings, args.check)
        else:
            datasets = select(everything, args.ids)
            if getattr(args, "replace", None) and len(datasets) != 1:
                raise CatalogueError("--replace names paths in one dataset: give one id")
            succeeded = COMMANDS[args.command][0](datasets, settings, args)
    except (CatalogueError, DownloadError, SumsError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0 if succeeded else 1
