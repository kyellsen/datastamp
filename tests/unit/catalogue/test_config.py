from pathlib import Path

import pytest

from datastamp.catalogue.config import find_home, load
from datastamp.catalogue.manifest import CatalogueError

MARKER = """\
name = "~/catalogue"
data_root = "~/datasets"
mirror = "remote:/datasets"
data_root_readme = "catalogue/DATA_ROOT.md"
"""


@pytest.fixture
def home(tmp_path: Path) -> Path:
    """A catalogue: a marker at its root and a folder of entries."""
    root = tmp_path / "datasets"
    (root / "catalogue" / "ZENODO").mkdir(parents=True)
    (root / "datastamp.toml").write_text(MARKER, encoding="utf-8")
    return root


@pytest.mark.unit
def test_a_catalogue_is_found_from_any_directory_inside_it(home: Path) -> None:
    assert find_home(home, {}) == home
    assert find_home(home / "catalogue" / "ZENODO", {}) == home


@pytest.mark.unit
def test_outside_a_catalogue_the_error_says_how_to_name_one(tmp_path: Path) -> None:
    with pytest.raises(CatalogueError, match="DATASTAMP_CATALOGUE"):
        find_home(tmp_path, {})


@pytest.mark.unit
def test_the_variable_names_a_catalogue_from_elsewhere(home: Path, tmp_path: Path) -> None:
    assert find_home(tmp_path, {"DATASTAMP_CATALOGUE": str(home)}) == home
    with pytest.raises(CatalogueError, match=r"no datastamp\.toml there"):
        find_home(tmp_path, {"DATASTAMP_CATALOGUE": str(tmp_path)})


@pytest.mark.unit
def test_the_marker_holds_what_is_the_same_on_every_machine(home: Path) -> None:
    settings = load(home, {})

    assert settings.home == home
    assert settings.name == "~/catalogue"
    assert settings.entries == home / "catalogue"
    assert settings.data_root == Path("~/datasets").expanduser()
    assert settings.mirror == "remote:/datasets"
    assert settings.rate_limit is None
    assert settings.data_root_readme == home / "catalogue" / "DATA_ROOT.md"


@pytest.mark.unit
def test_a_machine_overrides_in_its_env_file_and_the_environment_wins(home: Path) -> None:
    (home / ".env").write_text(
        "DATASTAMP_DATA_ROOT=/mnt/elsewhere\nDATASTAMP_RATE_LIMIT=2500k\nDATASTAMP_MIRROR=\n",
        encoding="utf-8",
    )

    from_file = load(home, {})
    from_environment = load(home, {"DATASTAMP_DATA_ROOT": "/mnt/other"})

    assert from_file.data_root == Path("/mnt/elsewhere")
    assert from_file.rate_limit == "2500k"
    assert from_file.mirror == "remote:/datasets"
    assert from_environment.data_root == Path("/mnt/other")


@pytest.mark.unit
def test_an_unknown_key_and_a_missing_data_root_are_refused(home: Path) -> None:
    (home / "datastamp.toml").write_text('data_rot = "~/datasets"\n', encoding="utf-8")
    with pytest.raises(CatalogueError, match="unknown key data_rot"):
        load(home, {})

    (home / "datastamp.toml").write_text('name = "x"\n', encoding="utf-8")
    with pytest.raises(CatalogueError, match="no data_root"):
        load(home, {})
