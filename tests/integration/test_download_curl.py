"""The real curl on a file:// URL: the options are ones curl accepts. No network."""

import hashlib
from pathlib import Path

import pytest

from datastamp.catalogue.download import DownloadError, download
from datastamp.catalogue.loaders.base import RemoteFile

CONTENT = bytes(range(256)) * 64


@pytest.fixture
def source(tmp_path: Path) -> RemoteFile:
    """A file on disk, described the way a repository's record would."""
    origin = tmp_path / "origin.bin"
    origin.write_bytes(CONTENT)
    return RemoteFile(
        path="sub/copy.bin",
        url=origin.as_uri(),
        size=len(CONTENT),
        checksum=f"md5:{hashlib.md5(CONTENT).hexdigest()}",
    )


@pytest.mark.integration
def test_curl_fetches_a_file_and_it_passes_the_check(tmp_path: Path, source: RemoteFile) -> None:
    dest = tmp_path / "dest"

    download(source, dest, rate_limit="100m")

    assert (dest / "sub" / "copy.bin").read_bytes() == CONTENT


@pytest.mark.integration
def test_curl_continues_a_partial_file(tmp_path: Path, source: RemoteFile) -> None:
    dest = tmp_path / "dest"
    (dest / "sub").mkdir(parents=True)
    (dest / "sub" / "copy.bin.part").write_bytes(CONTENT[:5000])

    download(source, dest)

    assert (dest / "sub" / "copy.bin").read_bytes() == CONTENT


@pytest.mark.integration
def test_a_url_that_does_not_exist_fails_with_curls_own_message(tmp_path: Path) -> None:
    missing = RemoteFile(path="x.bin", url=(tmp_path / "absent.bin").as_uri())

    with pytest.raises(DownloadError, match="curl"):
        download(missing, tmp_path / "dest")
