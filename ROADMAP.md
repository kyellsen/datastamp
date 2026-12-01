# datastamp — Roadmap

> **Status:** v0.1.0 — the core and the catalogue commands, not released yet

---

## Milestone Roadmap

| Milestone | Status |
| --- | --- |
| **The core** — read and write `sha256sum` lists with bare paths, compare a folder with one (missing, changed, unlisted), hash only what a list does not name yet, the state of a folder, one checked file; `datastamp verify` and `datastamp state`; the format proven against the real `sha256sum` and `rclone checksum` | Done (2026-12-01) |
| **The catalogue commands** — manifest, shared loaders (zenodo, dataverse, eidc, opendata_sh), download, fetch, pull, record, place, verify, index, moved here from the catalogue repository they grew in; the catalogue is found by its `datastamp.toml`; the extra `catalogue` carries their dependencies | Done (2026-12-01) |
| **A remote and both laptops** — a GitHub repository, declared in `code_structure_repos` of `the machine's provisioning`, so the checkout its readers name by path exists on both machines | Planned |
| **A first tag** — `v0.1.0`, so a reader can pin a frozen state and a catalogue's CI can install it without a sibling checkout | Planned |

---

## Backlog / Future Ideas
- Hash in parallel, once a folder is large enough for a full check to be felt.
- `datastamp catalogue add <doi>`: fetch the source's record and draft the manifest from it.

---

## See Also
- **[VISION.md](VISION.md)** — Core philosophy and architecture
- **[README.md](README.md)** — Project overview
