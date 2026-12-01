# AGENTS.md

What applies in this repository. Tools and versions are pinned in the files
that define them — `pyproject.toml`, `.python-version`, `justfile`,
`scripts/check.py` — and are not restated here. Run `just check`, the static
gate, before every commit.

👤 **Human?** Read **[README.md](README.md)** for overview and quick start.

**Commit default:** propose — draft the message, the maintainer commits. Change
this line to `execute` once atomic commits should be carried out without review.

## 1. What this project is

Two parts in one package. The core: the list at a stamped folder's root
(`SHA256SUMS`), the comparison of a folder with it, and two read-only
commands; every repository that reads recorded data may import it. The
catalogue commands, `src/datastamp/catalogue/`: what keeps a catalogue of such
folders, behind the extra `catalogue`. The why is in [VISION.md](VISION.md).

- **The core has no dependency, ever.** `dependencies` in `pyproject.toml`
  stays empty, and nothing outside `datastamp.catalogue` imports from it or
  from pydantic, PyYAML or dotenv; `tests/system/test_core_stands_alone.py`
  holds that.
  **Why:** whatever the core needed would become a dependency of every
  repository that reads data.
- **The repository is public, and commits here carry GitHub's noreply
  address.** `git config user.email <id>+<login>@users.noreply.github.com` in
  every clone; `pyproject.toml` names the author without an address. The
  gate's "Public Identity" stage holds both.
  **Why:** an address in a commit or a file of a public repository is
  published for good; the first history of this one was rewritten for that.
- **Nothing here knows a house.** No path, machine name, remote or dataset of
  a particular catalogue is in the code or its messages; a catalogue says
  those in its `datastamp.toml`, its `.env` and its own documents.
  **Why:** the tool is for whoever keeps data; the catalogue is one person's.
- **Shared code knows no dataset and no source.** What differs per source is
  a loader: a module in `catalogue/loaders/` when several datasets share the
  source, a `loader.py` beside the manifest, in the catalogue, when one does.
  **Why:** a branch per source in the shared path makes every new dataset a
  change to all of them.
- **No test touches the network or a real data root** below the system tier;
  the download and the transfer are passed in and faked.
- **Whatever `write_sums` writes must pass `sha256sum --check --strict`, and
  whatever `sha256sum` writes must read back.** A change to the format code
  changes `tests/integration/test_sha256sum.py` with it.
  **Why:** a recorded folder has to be checkable without this package, by
  someone who has only the folder.
- **`datastamp verify` and `datastamp state` never write a list.** Recording
  is `datastamp catalogue record`, where the list is kept.
  **Why:** a reader that could write would let a folder's list run ahead of
  the place its state is decided in.
- **Recording never touches an existing line.** `unlisted_sums` hashes only
  the files a list does not name.
  **Why:** a recorded folder grows, it does not change; a line rewritten in
  passing would make a changed file look recorded.

## 2. Stack

The tools and their versions are in `pyproject.toml`; ty's rules are
`[tool.ty]` there and its targets `TYPE_TARGETS` in `scripts/project_checks.py`.
Choices those files do not explain:

- **ty is the one type checker** the gate runs; the editor's Pylance only
  navigates.
- Every filesystem path is a `pathlib.Path` (ruff's PTH rules).

| Item | Value |
|---|---|
| Package | `src/datastamp/` |

## 3. Verbs

The same in every repository built from this template; `just --list` has more.

| Verb | Does |
|---|---|
| `just setup` | build the venv, wire the git hooks |
| `just check` | the static gate, stacks at once; a stage whose inputs are unchanged since it passed is skipped (`--full` runs all) |
| `just fix` | format and apply the safe lint fixes |
| `just test` | unit + integration (`test-unit`, `test-int`, `test-system` one tier each); `just test <path>...` only the Python tests under the paths |
| `just ci` | `check`, then every test tier — a manual CI run; a push runs `ci-push`, the tiers `[tool.tiers]` names |
| `just update-template` | the next template release, base layer and overlays |

The template owns `justfile`, `scripts/*.py` and `scripts/git-hooks/`, and an
update overwrites them: this project's own recipes go into `local.just` — its
own steps inside a verb into the hooks there (`setup-local`, `fix-local`,
`test-<tier>-local`, `nuke-local`, named in `justfile`) —, its own gate stages
into `scripts/project_checks.py`, its CI runner setup into `scripts/ci-setup.sh`.

## 4. Conventions

- **English** for code, comments, docs, configs and commit messages, and Google
  style for docstrings. Another language only where this file names it, each
  place with a comment saying why.
- **Commits** follow Conventional Commits as `@commitlint/config-conventional`
  checks them; the `commit-msg` hook enforces it.
- **Tests:** every test carries exactly one tier marker and lives in the
  matching directory under `tests/` — `unit` (no network, local I/O under 1 MB,
  under a second), `integration` (real files or checked-in data, never the
  network), `system` (the full pipeline, end to end).
- **Configuration** comes in as arguments: the library code reads no
  environment variable, and ruff refuses `os.environ` and `os.getenv` in it
  (TID251). A command line the library ships reads its environment in its own
  entry point — `cli.py`, `__main__.py` — once, and passes the values down.

## 5. Project structure

| Path | Purpose |
|---|---|
| `src/datastamp/` | Main Python package |
| `tests/` | Test suite (unit / integration / system) |
| `scripts/` | Build and lifecycle scripts, called from the `justfile` |
| `docs/development/` | Developer guidelines |
| `LOGBOOK.md` | Dated incidents — what went wrong, how it was diagnosed |

**Library constraint:** this package reads no environment variable and writes
nothing its caller did not name; configuration comes in as arguments. A
consumer pins it by path while developing side by side and by git tag for a
frozen state — a path is never a pin.

## See Also

- **[README.md](README.md)** — project overview, quick start
- **[docs/STRUCTURE.md](docs/STRUCTURE.md)** — where documentation belongs
