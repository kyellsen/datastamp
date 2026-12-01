from pathlib import Path

import pytest

from datastamp import (
    BESIDE,
    SUMS_NAME,
    SumsError,
    checked,
    compare,
    read_sums,
    sha256,
    state,
    tree_files,
    tree_sums,
    unlisted_sums,
    verify,
    write_sums,
)

EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"


def record(folder: Path) -> None:
    """Write the list at a folder's root from what the folder holds."""
    write_sums(folder / SUMS_NAME, tree_sums(folder))


@pytest.mark.unit
def test_sha256_of_an_empty_file(tmp_path: Path) -> None:
    (tmp_path / "empty").touch()

    assert sha256(tmp_path / "empty") == EMPTY_SHA256


@pytest.mark.unit
def test_a_written_list_reads_back_and_is_sha256sum_format(tmp_path: Path) -> None:
    (tmp_path / "v1").mkdir()
    (tmp_path / "v1" / "a.csv").write_text("a", encoding="utf-8")
    (tmp_path / "v1" / "b.csv").touch()
    sums = tree_sums(tmp_path)
    listing = tmp_path.parent / "SHA256SUMS"

    write_sums(listing, sums)

    assert read_sums(listing) == sums
    assert f"{EMPTY_SHA256}  v1/b.csv" in listing.read_text(encoding="utf-8").splitlines()


@pytest.mark.unit
def test_a_list_is_sorted_by_path_whatever_order_it_was_given_in(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"

    write_sums(listing, {"b": EMPTY_SHA256, "a/z": EMPTY_SHA256, "a-b": EMPTY_SHA256})

    names = [line.split("  ", 1)[1] for line in listing.read_text(encoding="utf-8").splitlines()]
    assert names == ["a-b", "a/z", "b"]


@pytest.mark.unit
def test_a_line_is_split_by_position_so_odd_names_survive(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"
    listing.write_text(
        f"{EMPTY_SHA256}  ./ leading space\n"
        f"{EMPTY_SHA256}  *starred\n"
        f"{EMPTY_SHA256.upper()} *read as binary\n"
        f"{EMPTY_SHA256}  no prefix\n",
        encoding="utf-8",
    )

    assert read_sums(listing) == {
        " leading space": EMPTY_SHA256,
        "*starred": EMPTY_SHA256,
        "read as binary": EMPTY_SHA256,
        "no prefix": EMPTY_SHA256,
    }


@pytest.mark.unit
def test_blank_lines_and_comments_are_skipped(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"
    listing.write_text(f"# a note\n\n{EMPTY_SHA256}  ./a\n", encoding="utf-8")

    assert read_sums(listing) == {"a": EMPTY_SHA256}


@pytest.mark.unit
def test_a_malformed_line_is_named_by_file_and_number(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"
    listing.write_text(f"{EMPTY_SHA256}  ./a\nnot a line\n", encoding="utf-8")

    with pytest.raises(SumsError, match="SHA256SUMS:2: not a sha256sum line"):
        read_sums(listing)


@pytest.mark.unit
def test_a_missing_list_is_an_error_not_an_empty_one(tmp_path: Path) -> None:
    with pytest.raises(SumsError, match="no list"):
        read_sums(tmp_path / "SHA256SUMS")


@pytest.mark.unit
def test_a_backslash_is_written_as_it_is_and_a_line_break_is_refused(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"

    write_sums(listing, {"a\\b": EMPTY_SHA256, "plain": EMPTY_SHA256})

    assert f"{EMPTY_SHA256}  a\\b\n" in listing.read_text(encoding="utf-8")
    assert read_sums(listing) == {"a\\b": EMPTY_SHA256, "plain": EMPTY_SHA256}
    with pytest.raises(SumsError, match="line break"):
        write_sums(listing, {"two\nlines": EMPTY_SHA256})
    assert read_sums(listing) == {"a\\b": EMPTY_SHA256, "plain": EMPTY_SHA256}


@pytest.mark.unit
def test_a_line_gnu_sha256sum_escaped_is_read(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"
    listing.write_text(
        f"\\{EMPTY_SHA256}  a\\\\b\n\\{EMPTY_SHA256}  two\\nlines\n", encoding="utf-8"
    )

    assert read_sums(listing) == {"a\\b": EMPTY_SHA256, "two\nlines": EMPTY_SHA256}


@pytest.mark.unit
def test_compare_names_what_is_missing_changed_and_unlisted(tmp_path: Path) -> None:
    for name in ("kept", "changed", "gone"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    expected = tree_sums(tmp_path)
    assert compare(expected, tmp_path).ok

    (tmp_path / "changed").write_text("other", encoding="utf-8")
    (tmp_path / "gone").unlink()
    (tmp_path / "extra").touch()
    verdict = compare(expected, tmp_path)

    assert not verdict.ok
    assert verdict.missing == ["gone"]
    assert verdict.changed == ["changed"]
    assert verdict.unlisted == ["extra"]


@pytest.mark.unit
def test_comparing_names_only_sees_no_changed_file(tmp_path: Path) -> None:
    for name in ("changed", "gone"):
        (tmp_path / name).write_text(name, encoding="utf-8")
    expected = tree_sums(tmp_path)
    (tmp_path / "changed").write_text("other", encoding="utf-8")
    (tmp_path / "gone").unlink()
    (tmp_path / "extra").touch()

    verdict = compare(expected, tmp_path, content=False)

    assert verdict.missing == ["gone"]
    assert verdict.changed == []
    assert verdict.unlisted == ["extra"]


@pytest.mark.unit
def test_a_folder_that_does_not_exist_misses_everything(tmp_path: Path) -> None:
    verdict = compare({"v1/a.csv": EMPTY_SHA256}, tmp_path / "absent")

    assert verdict.missing == ["v1/a.csv"]


@pytest.mark.unit
def test_the_list_and_the_description_at_the_root_are_not_data(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    for name in ("a.csv", "SHA256SUMS", "manifest.yaml", "sub/manifest.yaml"):
        (tmp_path / name).touch()

    assert frozenset({"SHA256SUMS", "manifest.yaml"}) == BESIDE
    assert tree_files(tmp_path) == ["a.csv", "sub/manifest.yaml"]
    assert tree_files(tmp_path, exclude=()) == [
        "SHA256SUMS",
        "a.csv",
        "manifest.yaml",
        "sub/manifest.yaml",
    ]
    assert compare({"a.csv": EMPTY_SHA256, "sub/manifest.yaml": EMPTY_SHA256}, tmp_path).ok


@pytest.mark.unit
def test_recording_hashes_only_what_the_list_does_not_name(tmp_path: Path) -> None:
    (tmp_path / "old").write_text("as recorded", encoding="utf-8")
    expected = tree_sums(tmp_path)
    (tmp_path / "old").write_text("edited since", encoding="utf-8")
    (tmp_path / "new").touch()

    added = unlisted_sums(expected, tmp_path)

    assert added == {"new": EMPTY_SHA256}
    assert compare(expected | added, tmp_path).changed == ["old"]


@pytest.mark.unit
def test_verify_reads_the_list_at_the_root_of_the_folder(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("a", encoding="utf-8")
    with pytest.raises(SumsError, match="no list"):
        verify(tmp_path)
    record(tmp_path)

    assert verify(tmp_path).ok
    (tmp_path / "a.csv").write_text("b", encoding="utf-8")
    assert verify(tmp_path).changed == ["a.csv"]
    assert verify(tmp_path, content=False).ok


@pytest.mark.unit
def test_the_state_changes_exactly_when_the_list_does(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_text("a", encoding="utf-8")
    with pytest.raises(SumsError, match="no list"):
        state(tmp_path)
    record(tmp_path)
    before = state(tmp_path)

    (tmp_path / "a.csv").write_text("edited, not recorded", encoding="utf-8")
    assert state(tmp_path) == before

    (tmp_path / "b.csv").touch()
    record(tmp_path)
    assert state(tmp_path) != before
    assert state(tmp_path) == sha256(tmp_path / SUMS_NAME)


@pytest.mark.unit
def test_checked_hands_out_a_path_only_after_its_content_matched(tmp_path: Path) -> None:
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "a.csv").write_text("a", encoding="utf-8")
    (tmp_path / "gone.csv").touch()
    record(tmp_path)

    assert checked(tmp_path, "sub/a.csv") == tmp_path / "sub" / "a.csv"

    (tmp_path / "sub" / "a.csv").write_text("b", encoding="utf-8")
    (tmp_path / "gone.csv").unlink()
    (tmp_path / "new.csv").touch()
    with pytest.raises(SumsError, match="the list says"):
        checked(tmp_path, "sub/a.csv")
    with pytest.raises(SumsError, match="listed but missing"):
        checked(tmp_path, "gone.csv")
    with pytest.raises(SumsError, match="not in"):
        checked(tmp_path, "new.csv")


@pytest.mark.unit
def test_paths_are_written_bare_and_a_list_with_dot_slash_still_reads(tmp_path: Path) -> None:
    listing = tmp_path / "SHA256SUMS"

    write_sums(listing, {"sub/a.csv": EMPTY_SHA256})

    assert listing.read_text(encoding="utf-8") == f"{EMPTY_SHA256}  sub/a.csv\n"
    listing.write_text(f"{EMPTY_SHA256}  ./sub/a.csv\n", encoding="utf-8")
    assert read_sums(listing) == {"sub/a.csv": EMPTY_SHA256}
