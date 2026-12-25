"""A list of files behind URLs, written down when the dataset was obtained.

For a source with no interface to ask: a web page with links, a statistical
office's download folder, a copy in a web archive. The record is JSON written
for the catalogue, not an answer of the source:

    {"source": "<where the list was read>", "obtained": "<date>",
     "files": [{"file": "<path in the version's folder>", "url": "...", "bytes": 1}]}

Any other key is for the reader. A version is given the files its manifest
names, so one record may serve several versions.

Two things a reader would not expect:

- **Such a source replaces files in place** and says nothing. What was
  obtained is pinned by the catalogue's SHA-256 alone, and a file that comes
  back with another content fails the fetch: the new state is a new version.
- **`bytes` is the size of the file as it was received.** Many of these
  servers state no length, or that of a compressed transfer.
"""

import json

from datastamp.catalogue.loaders.base import FileListLoader, RemoteFile, saved_record
from datastamp.catalogue.manifest import CatalogueError, Dataset, Version


class SavedFileListLoader(FileListLoader):
    """Fetches the files a hand-written record names."""

    def files(self, dataset: Dataset, version: Version) -> list[RemoteFile]:
        """Return each file the version names, with the record's address and size.

        Raises:
            CatalogueError: The manifest names a file the record has no address for.
        """
        listed = {
            item["file"]: item for item in json.loads(saved_record(dataset, version))["files"]
        }
        unlisted = [entry.file for entry in version.files if entry.file not in listed]
        if unlisted:
            raise CatalogueError(
                f"{dataset.ident} {version.dir}: {version.record} has no address for "
                f"{', '.join(unlisted)}"
            )
        return [
            RemoteFile(
                path=entry.file,
                url=listed[entry.file]["url"],
                size=listed[entry.file].get("bytes"),
            )
            for entry in version.files
        ]


LOADER = SavedFileListLoader()
