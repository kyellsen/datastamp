"""Dataverse installations (Harvard Dataverse, Borealis): one pinned dataset version.

The record is the answer of `/api/datasets/:persistentId/versions/<n.m>`, a
fixed version, never `:latest`. The version's `url` in the manifest is the
installation, `https://borealisdata.ca`.

Dataverse converts a table it can read (CSV, Excel, ...) into its own
tab-separated copy and serves that copy by default, under a `.tab` name and
with a header it wrote. The size and MD5 in the record are the uploaded
file's, so that copy matches neither. The uploaded file is what
`?format=original` delivers, and it is what this loader fetches.
"""

import json

from datastamp.catalogue.loaders.base import FileListLoader, RemoteFile, saved_record, source_url
from datastamp.catalogue.manifest import Dataset, Version


class DataverseLoader(FileListLoader):
    """Fetches the files of a saved Dataverse dataset version, as uploaded."""

    def files(self, dataset: Dataset, version: Version) -> list[RemoteFile]:
        """Return the version's files; a converted table as its uploaded original."""
        base = source_url(dataset, version)
        record = json.loads(saved_record(dataset, version))
        files = []
        for entry in record["data"]["files"]:
            data = entry["dataFile"]
            original = data.get("originalFileName")
            name = original or data["filename"]
            folder = entry.get("directoryLabel")
            checksum = data.get("md5")
            files.append(
                RemoteFile(
                    path=f"{folder}/{name}" if folder else name,
                    url=f"{base}/api/access/datafile/{data['id']}"
                    + ("?format=original" if original else ""),
                    size=data["originalFileSize"] if original else data["filesize"],
                    checksum=f"md5:{checksum}" if checksum else None,
                )
            )
        return files


LOADER = DataverseLoader()
