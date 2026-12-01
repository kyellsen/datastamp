"""Zenodo: any record, from the record JSON kept beside the manifest.

A Zenodo version DOI is immutable, so the URLs in the saved record keep
delivering the same bytes.
"""

import json

from datastamp.catalogue.loaders.base import FileListLoader, RemoteFile, saved_record
from datastamp.catalogue.manifest import Dataset, Version


class ZenodoLoader(FileListLoader):
    """Fetches the files a saved Zenodo record lists."""

    def files(self, dataset: Dataset, version: Version) -> list[RemoteFile]:
        """Return the record's files with the URL, size and MD5 Zenodo gave."""
        record = json.loads(saved_record(dataset, version))
        return [
            RemoteFile(
                path=entry["key"],
                url=entry["links"]["self"],
                size=entry["size"],
                checksum=entry["checksum"],
            )
            for entry in record["files"]
        ]


LOADER = ZenodoLoader()
