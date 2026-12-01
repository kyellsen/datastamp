from collections.abc import Callable
from pathlib import Path

import pytest

from datastamp.catalogue.index import human_size, render
from datastamp.catalogue.manifest import Dataset

MakeDataset = Callable[..., Dataset]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("size", "text"),
    [
        (0, "0 B"),
        (884, "884 B"),
        (3497, "3.5 kB"),
        (49_059_652, "49.1 MB"),
        (171_790_003, "172 MB"),
    ],
)
def test_sizes_are_decimal_with_three_digits_at_most(size: int, text: str) -> None:
    assert human_size(size) == text


@pytest.mark.unit
def test_the_index_lists_every_dataset_with_its_files(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(
        catalogue / "ZENODO" / "ALPHA",
        name="Alpha tables",
        summary="Trees | and their\n  heights.",
        concept_doi="10.1234/concept",
        cite=["Someone 2026"],
        versions=[
            {"dir": "v0", "version": "v0", "obtained": "2026-01-01", "removed": "2026-11-18"},
            {
                "dir": "v1",
                "version": "v1",
                "doi": "10.1234/v1",
                "obtained": "2026-11-18",
                "files": [
                    {"file": "b.csv", "bytes": 2000, "what": "a | b"},
                    {"file": "a.csv", "bytes": 500},
                ],
            },
        ],
    )

    index = render([dataset])

    assert "| [ZENODO/ALPHA](#zenodoalpha) | Alpha tables | v1 | 2.5 kB | CC0-1.0 |" in index
    assert "**Alpha tables.** Trees | and their heights." in index
    assert "- Concept DOI (newest version): 10.1234/concept" in index
    assert "Version v1, DOI 10.1234/v1, obtained 2026-11-18." in index
    assert index.index("| `a.csv` | 500 B |  |") < index.index("| `b.csv` | 2.0 kB | a \\| b |")
    assert "v0" not in index
    assert index.endswith("|\n")


@pytest.mark.unit
def test_rendering_twice_gives_the_same_text(catalogue: Path, make_dataset: MakeDataset) -> None:
    datasets = [
        make_dataset(catalogue / "ZENODO" / "ALPHA"),
        make_dataset(catalogue / "DRYAD" / "B"),
    ]

    assert render(datasets) == render(datasets)


@pytest.mark.unit
def test_a_kept_dataset_is_listed_with_its_folder_and_what_the_folder_holds(
    catalogue: Path, make_dataset: MakeDataset
) -> None:
    dataset = make_dataset(
        catalogue / "OWN" / "ALPHA",
        name="A field test",
        repository="A. Researcher",
        licence="unpublished",
        loader=None,
        versions=[],
        root="~/data/project/data/raw",
        contents=[
            {"path": "tms", "what": "what the sensors | wrote"},
            {"path": "metadata", "what": "trees and series"},
        ],
    )

    index = render([dataset])

    assert "| [OWN/ALPHA](#ownalpha) | A field test | — | — | unpublished |" in index
    assert "- Kept as recorded, nothing to fetch; from A. Researcher" in index
    assert "- Folder: `~/data/project/data/raw`" in index
    assert "- Loader:" not in index
    assert index.index("| `tms` | what the sensors \\| wrote |") < index.index("| `metadata` |")
