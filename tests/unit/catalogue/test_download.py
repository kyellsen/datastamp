"""The shared download, with curl replaced by a function that writes the file."""

import hashlib
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pytest_mock import MockerFixture

from datastamp.catalogue import download as download_module
from datastamp.catalogue.download import DownloadError, download, target_of
from datastamp.catalogue.loaders.base import RemoteFile

CONTENT = b"ten bytes!"
MD5 = f"md5:{hashlib.md5(CONTENT).hexdigest()}"
URL = "https://example.org/a.csv"

Curl = Callable[..., subprocess.CompletedProcess[str]]


def remote(size: int | None = len(CONTENT), checksum: str | None = MD5) -> RemoteFile:
    return RemoteFile(path="a.csv", url=URL, size=size, checksum=checksum)


def curl_writing(
    content: bytes, returncode: int = 0, stderr: str = "", status: str = "200", failures: int = 99
) -> Curl:
    """A stand-in for curl: append `content` to the --output file, like a resumed transfer.

    With a `returncode`, the first `failures` calls fail with it and write
    `content`; later ones complete the file.
    """
    left = {"failures": failures if returncode else 0}

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        output = Path(command[command.index("--output") + 1])
        if left["failures"]:
            left["failures"] -= 1
            with output.open("ab") as handle:
                handle.write(content)
            return subprocess.CompletedProcess(command, returncode, status, stderr)
        have = output.stat().st_size if output.is_file() else 0
        with output.open("ab") as handle:
            handle.write(CONTENT[have:] if returncode else content)
        return subprocess.CompletedProcess(command, 0, "200", "")

    return run


@pytest.fixture
def curl(mocker: MockerFixture) -> Callable[[Curl], list[list[str]]]:
    """Install a stand-in for curl; return the commands it was called with."""

    def install(run: Curl) -> list[list[str]]:
        commands: list[list[str]] = []

        def recording(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
            commands.append(command)
            return run(command, **kwargs)

        mocker.patch.object(download_module.subprocess, "run", recording)
        mocker.patch.object(download_module.time, "sleep")
        return commands

    return install


@pytest.mark.unit
def test_a_fetched_file_takes_its_name_only_after_the_check(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    commands = curl(curl_writing(CONTENT))

    download(remote(), tmp_path)

    assert (tmp_path / "a.csv").read_bytes() == CONTENT
    assert not (tmp_path / "a.csv.part").exists()
    assert commands[0][-1] == URL
    assert "--continue-at" not in commands[0]
    assert "--limit-rate" not in commands[0]


@pytest.mark.unit
def test_a_complete_file_is_not_fetched_again(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    (tmp_path / "a.csv").write_bytes(CONTENT)
    commands = curl(curl_writing(b"never"))

    download(remote(), tmp_path)

    assert commands == []


@pytest.mark.unit
def test_a_file_with_other_content_is_replaced(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    (tmp_path / "a.csv").write_bytes(b"ten wrong!")
    curl(curl_writing(CONTENT))

    download(remote(), tmp_path)

    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_a_partial_file_is_continued_when_the_source_states_the_size(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    (tmp_path / "a.csv.part").write_bytes(CONTENT[:4])
    commands = curl(curl_writing(CONTENT[4:]))

    download(remote(), tmp_path)

    assert "--continue-at" in commands[0]
    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_a_partial_file_is_started_over_when_the_size_is_unknown(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    (tmp_path / "a.csv.part").write_bytes(b"stale")
    commands = curl(curl_writing(CONTENT))

    download(remote(size=None), tmp_path)

    assert "--continue-at" not in commands[0]
    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_a_partial_file_that_is_already_whole_needs_no_transfer(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    (tmp_path / "a.csv.part").write_bytes(CONTENT)
    commands = curl(curl_writing(b"never"))

    download(remote(), tmp_path)

    assert commands == []
    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_a_stalled_transfer_is_continued_by_the_next_attempt(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    commands = curl(curl_writing(CONTENT[:4], returncode=28, failures=1))

    download(remote(), tmp_path)

    assert "--continue-at" not in commands[0]
    assert "--continue-at" in commands[1]
    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_a_line_that_stays_down_fails_and_keeps_the_partial_file(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    commands = curl(curl_writing(b"", returncode=28, stderr="curl: (28) Operation too slow"))
    (tmp_path / "a.csv.part").write_bytes(CONTENT[:4])

    with pytest.raises(DownloadError, match=r"Operation too slow \(5 attempts\)"):
        download(remote(), tmp_path)

    assert len(commands) == 5
    assert (tmp_path / "a.csv.part").read_bytes() == CONTENT[:4]
    assert not (tmp_path / "a.csv").exists()


@pytest.mark.unit
def test_a_file_the_server_does_not_have_fails_at_once(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    commands = curl(curl_writing(b"", returncode=22, status="404", stderr="curl: (22) 404"))

    with pytest.raises(DownloadError, match="404"):
        download(remote(), tmp_path)

    assert len(commands) == 1


@pytest.mark.unit
def test_a_server_that_says_wait_is_asked_again(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    commands = curl(curl_writing(b"", returncode=22, status="429", failures=2))

    download(remote(), tmp_path)

    assert len(commands) == 3
    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_a_server_that_cannot_continue_gets_the_file_asked_for_whole(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    (tmp_path / "a.csv.part").write_bytes(CONTENT[:4])
    commands = curl(curl_writing(b"", returncode=33, failures=1))

    download(remote(), tmp_path)

    assert "--continue-at" in commands[0]
    assert "--continue-at" not in commands[1]
    assert (tmp_path / "a.csv").read_bytes() == CONTENT


@pytest.mark.unit
def test_other_bytes_than_the_source_published_never_take_the_name(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    curl(curl_writing(b"ten wrong!"))

    with pytest.raises(DownloadError, match=r"md5 \w+, the source says"):
        download(remote(), tmp_path)

    assert not (tmp_path / "a.csv").exists()
    assert not (tmp_path / "a.csv.part").exists()


@pytest.mark.unit
def test_another_size_than_the_source_states_fails(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    curl(curl_writing(CONTENT))

    with pytest.raises(DownloadError, match="10 bytes, the source says 99"):
        download(remote(size=99, checksum=None), tmp_path)


@pytest.mark.unit
def test_an_unknown_checksum_algorithm_is_an_error_not_a_pass(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    curl(curl_writing(CONTENT))

    with pytest.raises(DownloadError, match="checksum 'crc99:00'"):
        download(remote(checksum="crc99:00"), tmp_path)


@pytest.mark.unit
def test_the_rate_limit_reaches_curl(
    tmp_path: Path, curl: Callable[[Curl], list[list[str]]]
) -> None:
    commands = curl(curl_writing(CONTENT))

    download(remote(), tmp_path, rate_limit="800k")

    assert commands[0][commands[0].index("--limit-rate") + 1] == "800k"


@pytest.mark.unit
def test_a_machine_without_curl_says_so(tmp_path: Path, mocker: MockerFixture) -> None:
    mocker.patch.object(download_module.subprocess, "run", side_effect=FileNotFoundError("curl"))

    with pytest.raises(DownloadError, match="curl is not on PATH"):
        download(remote(), tmp_path)


@pytest.mark.unit
@pytest.mark.parametrize("path", ["../escape.csv", "/etc/passwd", "a/../../b", "."])
def test_a_remote_path_that_leaves_the_version_folder_is_refused(tmp_path: Path, path: str) -> None:
    with pytest.raises(DownloadError, match="not a path below"):
        target_of(RemoteFile(path=path, url="https://example.org/x"), tmp_path)


@pytest.mark.unit
def test_a_remote_path_may_have_subfolders(tmp_path: Path) -> None:
    target = target_of(RemoteFile(path="a/b.csv", url="https://example.org/x"), tmp_path)

    assert target == tmp_path.resolve() / "a" / "b.csv"
