# datastamp

> SHA-256 lists for data folders: record a folder's state and tell whether it still matches

**Author:** Kyell Jensen ()

A recorded folder carries a `SHA256SUMS` at its root: one line per file, in
`sha256sum`'s own format. This package reads and writes that list and compares
a folder with it, naming every file that is missing, changed or not listed. It
has no dependency, so any repository that reads data can import it.

## 🔍 Check a folder

Without this package, with what every Linux ships:

```bash
cd <folder> && sha256sum -c SHA256SUMS
```

`rclone` reads the same list and, unlike `sha256sum`, also names a file the
list does not know. That is why paths are written bare, without `./`: rclone
matches nothing behind one.

```bash
rclone checksum sha256 <folder>/SHA256SUMS <folder> --combined - --exclude /SHA256SUMS --exclude /manifest.yaml
```

With this package, which finds the same three things:

```bash
datastamp verify <folder>           # the content of every listed file
datastamp verify --names <folder>   # the names only: quick, and blind to a changed file
datastamp state <folder>            # the SHA-256 of the list: one value that pins every file
```

The command comes with the package: `uv run datastamp ...` in this repository
and in every one that depends on it. Its exit code is 0 when the folder
matches, 1 when it differs and 2 when it has no list. It never writes: the
list is kept by whoever decides the folder's state, with `unlisted_sums` and
`write_sums` from the library. For Kyell's datasets that is the catalogue in
`~/catalogue`, which places a copy of each list in its folder.

## 🐍 Check from a program

```python
from pathlib import Path

import datastamp

raw = Path("~/data/<project>/data/raw").expanduser()

verdict = datastamp.verify(raw, content=False)  # before a run: nothing missing, nothing unlisted
if not verdict.ok:
    raise SystemExit(f"{raw} is not the recorded state: {verdict}")

table = datastamp.checked(raw, "metadata/tree.csv")  # this one file, content included
result_was_computed_from = datastamp.state(raw)  # write this beside the result
```

## 📦 Use it from another repository

```toml
# pyproject.toml of the consumer, while developing side by side:
[tool.uv.sources]
datastamp = { path = "../../packages/datastamp", editable = true }
# for a frozen state, pin a tag instead:
# datastamp = { git = "ssh://git@github.com/<owner>/datastamp.git", tag = "vX.Y.Z" }
```

## 🚀 Work on it

This project is built with [uv](https://github.com/astral-sh/uv) and [just](https://github.com/casey/just).

```bash
just setup    # venv, dependencies, git hooks
just fix      # format and autofix lint issues
just check    # the static gate
just test     # unit + integration
just ci       # the gate, then every test tier
```

- `src/datastamp/` — the package: `sums.py` (lists and comparison), `cli.py` (the command)
- `tests/` — unit, integration (against the real `sha256sum`), system (the command, end to end)
- `scripts/` — build and lifecycle scripts, called from the `justfile`
