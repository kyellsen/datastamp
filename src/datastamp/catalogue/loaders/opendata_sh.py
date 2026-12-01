"""Open Data Schleswig-Holstein: one file of a dataset on the Land's CKAN portal.

The record is the answer of
`https://opendata.schleswig-holstein.de/api/3/action/package_show?id=<name>`.
A package lists resources — an archive, a picture, a WFS — and the version's
`url` names the one it is: the address in the record, character for character.
The file is saved under the last part of that address.

Three things a reader would not expect:

- **The record's `size` and `hash` are not the file's.** For the files on the
  portal's own data server (`/data/<office>/...`) they are entered by hand and
  outlive a replacement: the record of `biotopkartierung` says 287,874,374
  bytes while the server delivers 246,161,149. The size this loader asks for
  is the one in the manifest, measured when the file was obtained, and what
  was obtained is pinned by this catalogue's SHA-256 alone.
- **Files are replaced in place.** The portal keeps the address and swaps
  the bytes, with no version number. A fetch whose file has changed fails;
  the new state is a new version.
- **A state the portal no longer serves** is a version without `record` and
  `url`: its files came from an earlier download and are kept from it. This
  loader never fills such a folder. A file of it that is missing comes back
  only from the backup, and the fetch says so.
"""

import json
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlparse

from datastamp.catalogue.loaders.base import (
    Download,
    FileListLoader,
    RemoteFile,
    saved_record,
    source_url,
)
from datastamp.catalogue.manifest import CatalogueError, Dataset, Version


def served(version: Version) -> bool:
    """Whether the portal still serves this version, as far as the manifest says."""
    return version.record is not None or version.url is not None


class OpenDataShLoader(FileListLoader):
    """Fetches the one resource of a saved CKAN package that a version names."""

    def files(self, dataset: Dataset, version: Version) -> list[RemoteFile]:
        """Return the version's file at its address, with the size the manifest recorded.

        A version the portal no longer serves is listed as its manifest names
        it, with no address: there is nothing to ask the portal for.

        Raises:
            CatalogueError: The record has no resource at the version's `url`,
                or the manifest does not name the file that address delivers.
        """
        if not served(version):
            return [RemoteFile(path=entry.file, url="", size=entry.size) for entry in version.files]
        url = version.url or ""
        record = json.loads(saved_record(dataset, version))
        addresses = [resource.get("url") for resource in record["result"]["resources"]]
        if url not in addresses:
            raise CatalogueError(
                f"{dataset.ident} {version.dir}: no resource at {url} in {version.record}"
            )
        name = unquote(PurePosixPath(urlparse(source_url(dataset, version)).path).name)
        sizes = {entry.file: entry.size for entry in version.files}
        if name not in sizes:
            raise CatalogueError(f"{dataset.ident} {version.dir}: the manifest names no {name}")
        return [RemoteFile(path=name, url=url, size=sizes[name])]

    def fetch(self, dataset: Dataset, version: Version, dest: Path, download: Download) -> None:
        """Download the version's file, or check that a kept version is still complete.

        Raises:
            CatalogueError: A version the portal no longer serves lacks a file;
                only the backup can bring it back.
        """
        if served(version):
            super().fetch(dataset, version, dest, download)
            return
        missing = [entry.file for entry in version.files if not (dest / entry.file).is_file()]
        if missing:
            raise CatalogueError(
                f"{dataset.ident} {version.dir}: the source no longer serves this version; "
                f"{', '.join(missing)} can come back only from the backup"
            )


LOADER = OpenDataShLoader()
