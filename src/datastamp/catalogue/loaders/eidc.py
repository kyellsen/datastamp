"""NERC EIDC (UK Centre for Ecology & Hydrology): a dataset's file store.

The source has no API for its files, only the web server's directory listing
at `https://catalogue.ceh.ac.uk/datastore/eidchub/<id>/`, which is the
version's `url`. The record is that listing saved as HTML. A subfolder's
listing is saved beside it as `<record stem>_<folder>.html`.

The listing gives name and size, no checksum: what was obtained is pinned by
this catalogue's SHA-256 alone. `.html` entries are left out. They are the
portal's pages about the dataset, served with a wrapper that changes with the
portal, so their bytes are not the dataset's; a copy is kept in the catalogue
folder instead.
"""

import re
from pathlib import PurePosixPath
from urllib.parse import unquote

from datastamp.catalogue.loaders.base import FileListLoader, RemoteFile, saved_record, source_url
from datastamp.catalogue.manifest import Dataset, Version

# <a href="T1_NE.txt">T1_NE.txt</a>     18-Dec-2018 11:15     1207024608
# The date is spelled out and the gaps hold no newline, so the `../` line,
# which has neither date nor size, cannot swallow the entry after it.
ENTRY = re.compile(
    r'<a href="(?P<href>[^"?#]+)">[^<]*</a>[ \t]+\d{2}-\w{3}-\d{4} \d{2}:\d{2}[ \t]+(?P<size>\d+|-)'
)


class EidcLoader(FileListLoader):
    """Fetches the files a saved EIDC directory listing names."""

    def files(self, dataset: Dataset, version: Version) -> list[RemoteFile]:
        """Return every file of the listing and of the listings of its subfolders."""
        return self._folder(dataset, version, source_url(dataset, version), "", None)

    def _folder(
        self, dataset: Dataset, version: Version, base: str, prefix: str, record: str | None
    ) -> list[RemoteFile]:
        files: list[RemoteFile] = []
        for entry in ENTRY.finditer(saved_record(dataset, version, record)):
            href = entry["href"]
            if href.startswith(("..", "/")) or href.endswith(".html"):
                continue
            if href.endswith("/"):
                folder = unquote(href.rstrip("/"))
                stem = PurePosixPath(version.record or "").stem
                files += self._folder(
                    dataset, version, base, f"{prefix}{folder}/", f"{stem}_{folder}.html"
                )
            else:
                files.append(
                    RemoteFile(
                        path=f"{prefix}{unquote(href)}",
                        url=f"{base}/{prefix}{href}",
                        size=int(entry["size"]),
                    )
                )
        return files


LOADER = EidcLoader()
