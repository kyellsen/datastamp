"""The catalogue commands end to end, in a catalogue of their own in a temp folder."""

from collections.abc import Callable
from pathlib import Path

import pytest

import datastamp
from datastamp.catalogue.manifest import Dataset
from datastamp.cli import main

MakeDataset = Callable[..., Dataset]


@pytest.fixture
def home(tmp_path: Path, make_dataset: MakeDataset, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A catalogue with one kept dataset whose folder holds one file; the command runs in it."""
    root = tmp_path / "home"
    raw = tmp_path / "project" / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "a.csv").write_text("a", encoding="utf-8")
    make_dataset(
        root / "catalogue" / "OWN" / "ALPHA",
        loader=None,
        versions=[],
        root=str(raw),
        contents=[{"path": "a.csv", "what": "one file"}],
    )
    (root / "datastamp.toml").write_text(
        f'name = "the test catalogue"\ndata_root = "{tmp_path / "data"}"\n', encoding="utf-8"
    )
    monkeypatch.delenv("DATASTAMP_CATALOGUE", raising=False)
    monkeypatch.delenv("DATASTAMP_DATA_ROOT", raising=False)
    monkeypatch.chdir(root)
    return root


@pytest.mark.unit
def test_record_verify_and_place_run_on_the_catalogue_the_command_stands_in(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = tmp_path / "project" / "data" / "raw"

    assert main(["catalogue", "record", "OWN/ALPHA"]) == 0
    assert main(["catalogue", "verify"]) == 0
    assert main(["catalogue", "index"]) == 0
    assert main(["catalogue", "index", "--check"]) == 0
    out = capsys.readouterr().out

    assert "recorded OWN/ALPHA: 1 files, 1 added" in out
    assert "ok       OWN/ALPHA" in out
    assert "wrote    catalogue/INDEX.md" in out
    # The folder proves itself, and its copy says which catalogue recorded it.
    assert datastamp.verify(raw).ok
    copy = (raw / "manifest.yaml").read_text(encoding="utf-8")
    assert copy.startswith("# OWN/ALPHA: a copy of this dataset's entry in the catalogue the test")


@pytest.mark.unit
def test_a_new_file_is_unlisted_until_it_is_recorded(
    home: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(["catalogue", "record", "OWN/ALPHA"])
    (tmp_path / "project" / "data" / "raw" / "b.csv").touch()

    assert main(["catalogue", "verify", "--names"]) == 1
    assert "  unlisted b.csv" in capsys.readouterr().out
    assert main(["catalogue", "record", "OWN/ALPHA"]) == 0
    assert "2 files, 1 added" in capsys.readouterr().out


@pytest.mark.unit
def test_outside_a_catalogue_the_command_says_so(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("DATASTAMP_CATALOGUE", raising=False)
    monkeypatch.chdir(tmp_path)

    assert main(["catalogue", "list"]) == 1
    assert "no datastamp.toml" in capsys.readouterr().err


@pytest.mark.unit
def test_without_the_extra_the_command_names_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import builtins

    real_import = builtins.__import__

    def refuse(name: str, *args: object, **kwargs: object) -> object:
        if name == "datastamp.catalogue.cli":
            raise ModuleNotFoundError("No module named 'pydantic'", name="pydantic")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)

    assert main(["catalogue", "list"]) == 2
    assert "datastamp[catalogue]" in capsys.readouterr().err
