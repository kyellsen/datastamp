"""Shared fixtures: datasets in a temp catalogue, and a download that needs no network."""

from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from datastamp.catalogue.loaders.base import Download, RemoteFile
from datastamp.catalogue.manifest import Dataset, load_dataset


@pytest.fixture
def catalogue(tmp_path: Path) -> Path:
    """An empty catalogue root."""
    root = tmp_path / "catalogue"
    root.mkdir()
    return root


@pytest.fixture
def make_dataset() -> Callable[..., Dataset]:
    """Write a minimal valid manifest into a catalogue folder and load it."""

    def make(directory: Path, **overrides: object) -> Dataset:
        directory.mkdir(parents=True, exist_ok=True)
        manifest: dict[str, object] = {
            "schema": 2,
            "dataset": directory.name,
            "name": "A test dataset",
            "repository": "Zenodo",
            "loader": "zenodo",
            "licence": "CC0-1.0",
            "versions": [{"dir": "v1", "version": "v1", "obtained": "2026-11-18"}],
        }
        manifest.update(overrides)
        (directory / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
        return load_dataset(directory)

    return make


@pytest.fixture
def fake_download() -> Download:
    """Stand in for the network: a fetched file's content is its URL."""

    def download(remote: RemoteFile, dest: Path) -> None:
        target = dest / remote.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(remote.url, encoding="utf-8")

    return download
