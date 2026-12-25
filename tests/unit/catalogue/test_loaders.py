import json
from collections.abc import Callable
from pathlib import Path

import pytest

from datastamp.catalogue.fetch import fetch, record, verify
from datastamp.catalogue.loaders import resolve
from datastamp.catalogue.loaders.base import Download, RemoteFile
from datastamp.catalogue.loaders.dataverse import DataverseLoader
from datastamp.catalogue.loaders.eidc import EidcLoader
from datastamp.catalogue.loaders.file_list import SavedFileListLoader
from datastamp.catalogue.loaders.opendata_sh import OpenDataShLoader
from datastamp.catalogue.loaders.zenodo import ZenodoLoader
from datastamp.catalogue.manifest import CatalogueError, Dataset

MakeDataset = Callable[..., Dataset]

RECORD = {
    "files": [
        {
            "key": "table.csv",
            "size": 12,
            "checksum": "md5:0123",
            "links": {"self": "https://zenodo.org/api/records/1/files/table.csv/content"},
        }
    ]
}

LOCAL_LOADER = """
from datastamp.catalogue.loaders.base import FileListLoader, RemoteFile


class OneFile(FileListLoader):
    def files(self, dataset, version):
        return [RemoteFile(path="sub/own.txt", url=f"local:{version.dir}")]


LOADER = OneFile()
"""


@pytest.fixture
def zenodo_dataset(catalogue: Path, make_dataset: MakeDataset) -> Dataset:
    """A dataset with the zenodo loader and a one-file record beside its manifest."""
    directory = catalogue / "ZENODO" / "ALPHA"
    dataset = make_dataset(
        directory,
        versions=[{"dir": "v1", "version": "v1", "obtained": "2026-11-18", "record": "rec.json"}],
    )
    (directory / "rec.json").write_text(json.dumps(RECORD), encoding="utf-8")
    return dataset


@pytest.mark.unit
def test_the_zenodo_loader_takes_url_size_and_checksum_from_the_saved_record(
    zenodo_dataset: Dataset,
) -> None:
    files = ZenodoLoader().files(zenodo_dataset, zenodo_dataset.live_versions[0])

    assert files == [
        RemoteFile(
            path="table.csv",
            url="https://zenodo.org/api/records/1/files/table.csv/content",
            size=12,
            checksum="md5:0123",
        )
    ]


@pytest.mark.unit
def test_the_zenodo_loader_needs_a_record(catalogue: Path, make_dataset: MakeDataset) -> None:
    dataset = make_dataset(catalogue / "ZENODO" / "ALPHA")

    with pytest.raises(CatalogueError, match="needs `record`"):
        ZenodoLoader().files(dataset, dataset.live_versions[0])


@pytest.mark.unit
def test_an_unknown_loader_name_is_refused(catalogue: Path, make_dataset: MakeDataset) -> None:
    dataset = make_dataset(catalogue / "ZENODO" / "ALPHA", loader="ftp")

    with pytest.raises(CatalogueError, match="unknown loader 'ftp'"):
        resolve(dataset)


@pytest.mark.unit
def test_local_without_a_loader_file_is_refused(catalogue: Path, make_dataset: MakeDataset) -> None:
    dataset = make_dataset(catalogue / "ELSEWHERE" / "OWN", loader="local")

    with pytest.raises(CatalogueError, match=r"no .*loader\.py"):
        resolve(dataset)


@pytest.mark.unit
def test_a_dataset_brings_its_own_loader_beside_its_manifest(
    catalogue: Path, tmp_path: Path, make_dataset: MakeDataset, fake_download: Download
) -> None:
    dataset = make_dataset(catalogue / "ELSEWHERE" / "OWN", loader="local")
    (dataset.directory / "loader.py").write_text(LOCAL_LOADER, encoding="utf-8")
    root = tmp_path / "data"

    with pytest.raises(CatalogueError, match="run `record`"):
        fetch(dataset, root, fake_download)
    fetched = root / "ELSEWHERE" / "OWN" / "v1" / "sub" / "own.txt"
    assert fetched.read_text(encoding="utf-8") == "local:v1"

    assert record(dataset, root) == 1
    assert fetch(dataset, root, fake_download).ok


@pytest.mark.unit
def test_a_fetch_that_delivers_other_bytes_than_recorded_differs(
    zenodo_dataset: Dataset, tmp_path: Path, fake_download: Download
) -> None:
    root = tmp_path / "data"
    recorded = RemoteFile(path="table.csv", url="the recorded bytes")
    fake_download(recorded, root / "ZENODO" / "ALPHA" / "v1")
    record(zenodo_dataset, root)

    verdict = fetch(zenodo_dataset, root, fake_download)

    assert verdict.changed == ["v1/table.csv"]
    assert not verify(zenodo_dataset, root).ok


DATAVERSE_VERSION = {
    "data": {
        "files": [
            {"dataFile": {"id": 7, "filename": "wind.txt", "filesize": 30, "md5": "aa"}},
            {
                "directoryLabel": "tables",
                "dataFile": {
                    "id": 8,
                    "filename": "trees.tab",
                    "filesize": 99,
                    "md5": "bb",
                    "originalFileName": "trees.csv",
                    "originalFileSize": 80,
                },
            },
        ]
    }
}

EIDC_LISTING = """<pre><a href="../">../</a>
<a href="Strain_data/">Strain_data/</a>          18-Dec-2018 11:15        -
<a href="T1%20NE.txt">T1 NE.txt</a>              18-Dec-2018 11:15     1207
<a href="__README.html">__README.html</a>        01-Dec-2023 10:11     4453
</pre>"""

EIDC_SUBLISTING = """<pre><a href="../">../</a>
<a href="C1_Raw.txt">C1_Raw.txt</a>              18-Dec-2018 11:08       31
</pre>"""


@pytest.mark.unit
def test_dataverse_asks_for_a_converted_table_as_it_was_uploaded(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(
        catalogue / "BOREALIS" / "ALPHA",
        versions=[
            {
                "dir": "v2.0",
                "version": "2.0",
                "obtained": "2026-11-18",
                "record": "version.json",
                "url": "https://dataverse.example/",
            }
        ],
    )
    (dataset.directory / "version.json").write_text(json.dumps(DATAVERSE_VERSION), encoding="utf-8")

    files = DataverseLoader().files(dataset, dataset.live_versions[0])

    assert files == [
        RemoteFile("wind.txt", "https://dataverse.example/api/access/datafile/7", 30, "md5:aa"),
        RemoteFile(
            "tables/trees.csv",
            "https://dataverse.example/api/access/datafile/8?format=original",
            80,
            "md5:bb",
        ),
    ]


@pytest.mark.unit
def test_dataverse_needs_the_installations_address(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(catalogue / "BOREALIS" / "ALPHA")

    with pytest.raises(CatalogueError, match="needs `url`"):
        DataverseLoader().files(dataset, dataset.live_versions[0])


@pytest.mark.unit
def test_eidc_reads_the_listing_and_its_subfolders_and_leaves_the_portal_pages(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(
        catalogue / "EIDC" / "ALPHA",
        versions=[
            {
                "dir": "2026-11-18",
                "version": "as of 2026-11-18",
                "obtained": "2026-11-18",
                "record": "listing.html",
                "url": "https://store.example/abc/",
            }
        ],
    )
    (dataset.directory / "listing.html").write_text(EIDC_LISTING, encoding="utf-8")
    (dataset.directory / "listing_Strain_data.html").write_text(EIDC_SUBLISTING, encoding="utf-8")

    files = EidcLoader().files(dataset, dataset.live_versions[0])

    assert files == [
        RemoteFile(
            "Strain_data/C1_Raw.txt", "https://store.example/abc/Strain_data/C1_Raw.txt", 31
        ),
        RemoteFile("T1 NE.txt", "https://store.example/abc/T1%20NE.txt", 1207),
    ]


CKAN_PACKAGE = {
    "success": True,
    "result": {
        "name": "alpha",
        "resources": [
            {"url": "https://portal.example/data/office/picture.png", "size": 9, "hash": "aa"},
            {"url": "https://portal.example/data/office/Alpha.zip", "size": 1, "hash": "stale"},
        ],
    },
}


def opendata_sh_dataset(make_dataset: MakeDataset, directory: Path, url: str) -> Dataset:
    """A dataset with the opendata_sh loader, a served version and one kept from disk."""
    dataset = make_dataset(
        directory,
        loader="opendata_sh",
        versions=[
            {
                "dir": "2026-12-01",
                "version": "as served on 2026-12-01",
                "obtained": "2026-12-01",
                "record": "package.json",
                "url": url,
                "files": [{"file": "Alpha.zip", "bytes": 4711}],
            },
            {
                "dir": "2023",
                "version": "an earlier state, no longer served",
                "obtained": "2023-11-01",
                "files": [{"file": "alpha.shp", "bytes": 12}],
            },
        ],
    )
    (directory / "package.json").write_text(json.dumps(CKAN_PACKAGE), encoding="utf-8")
    return dataset


@pytest.mark.unit
def test_opendata_sh_asks_for_the_named_resource_with_the_size_the_manifest_recorded(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    url = "https://portal.example/data/office/Alpha.zip"
    dataset = opendata_sh_dataset(make_dataset, catalogue / "OPENDATA_SH" / "ALPHA", url)

    files = OpenDataShLoader().files(dataset, dataset.live_versions[0])

    assert files == [RemoteFile("Alpha.zip", url, 4711)]


@pytest.mark.unit
def test_opendata_sh_refuses_an_address_the_record_does_not_list(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = opendata_sh_dataset(
        make_dataset, catalogue / "OPENDATA_SH" / "ALPHA", "https://portal.example/data/Other.zip"
    )

    with pytest.raises(CatalogueError, match="no resource at"):
        OpenDataShLoader().files(dataset, dataset.live_versions[0])


@pytest.mark.unit
def test_opendata_sh_never_fills_a_version_the_portal_no_longer_serves(
    catalogue: Path, tmp_path: Path, make_dataset: MakeDataset, fake_download: Download
) -> None:
    url = "https://portal.example/data/office/Alpha.zip"
    dataset = opendata_sh_dataset(make_dataset, catalogue / "OPENDATA_SH" / "ALPHA", url)
    root = tmp_path / "data"
    kept = dataset.live_versions[1]

    with pytest.raises(CatalogueError, match="only from the backup"):
        OpenDataShLoader().fetch(dataset, kept, root / "2023", fake_download)
    assert not (root / "2023").exists()

    (root / "2023").mkdir(parents=True)
    (root / "2023" / "alpha.shp").write_text("kept", encoding="utf-8")
    OpenDataShLoader().fetch(dataset, kept, root / "2023", fake_download)
    assert (root / "2023" / "alpha.shp").read_text(encoding="utf-8") == "kept"


def file_list_dataset(make_dataset: MakeDataset, directory: Path, names: list[str]) -> Dataset:
    """A dataset with the file_list loader whose one version names the given files."""
    dataset = make_dataset(
        directory,
        loader="file_list",
        versions=[
            {
                "dir": "2026-12-01",
                "version": "as served on 2026-12-01",
                "obtained": "2026-12-01",
                "record": "files.json",
                "files": [{"file": name, "bytes": 3} for name in names],
            }
        ],
    )
    listed = [
        {"file": "2005/report.pdf", "url": "https://office.example/r05.pdf", "bytes": 3},
        {"file": "2009/table.xlsx", "url": "https://office.example/t09"},
        {"file": "other.pdf", "url": "https://office.example/other.pdf", "bytes": 9},
    ]
    (directory / "files.json").write_text(json.dumps({"files": listed}), encoding="utf-8")
    return dataset


@pytest.mark.unit
def test_file_list_asks_for_the_files_the_version_names_at_the_recorded_addresses(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = file_list_dataset(
        make_dataset, catalogue / "OFFICE" / "ALPHA", ["2005/report.pdf", "2009/table.xlsx"]
    )

    files = SavedFileListLoader().files(dataset, dataset.live_versions[0])

    assert files == [
        RemoteFile("2005/report.pdf", "https://office.example/r05.pdf", 3),
        RemoteFile("2009/table.xlsx", "https://office.example/t09", None),
    ]
    assert isinstance(resolve(dataset), SavedFileListLoader)


@pytest.mark.unit
def test_file_list_refuses_a_file_the_record_has_no_address_for(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = file_list_dataset(make_dataset, catalogue / "OFFICE" / "ALPHA", ["2013/lost.pdf"])

    with pytest.raises(CatalogueError, match=r"no address for 2013/lost\.pdf"):
        SavedFileListLoader().files(dataset, dataset.live_versions[0])
