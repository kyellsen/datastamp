# datastamp — Roadmap

> **Status:** v0.1.0 — the list, the comparison and a read-only command

---

## Milestone Roadmap

| Milestone | Status |
| --- | --- |
| **The core** — read and write `sha256sum` lists, compare a folder with one (missing, changed, unlisted), hash only what a list does not name yet, the state of a folder, one checked file; the command `datastamp verify` and `datastamp state`; the format proven against the real `sha256sum` | Done (2026-12-01) |
| **A remote and both laptops** — a GitHub repository, declared in `code_structure_repos` of `the machine's provisioning`, so the checkout its readers name by path exists on both machines | Planned |
| **The first readers** — `~/catalogue` takes its lists and its verdict from here (built on its branch `hybrid`, 2026-12-01, not merged yet); `a reading project` checks its raw data before a run and writes the state beside its results | Planned |

---

## Backlog / Future Ideas
- Hash in parallel, once a folder is large enough for a full check to be felt.

---

## See Also
- **[VISION.md](VISION.md)** — Core philosophy and architecture
- **[README.md](README.md)** — Project overview
