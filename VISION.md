# datastamp — Vision

**Whoever holds a recorded folder can tell, years later and without this
package, whether it still is what was recorded.**

---

## Core Philosophy & Mission

> **The Prime Directive:** the list is the recorded state. A folder that
> differs from it is reported, file by file; nothing here adjusts a list to a
> folder on its own.

A measurement cannot be taken again, and a download can vanish at its source.
What can be kept beside the bytes is the proof of what they were: one line per
file, in a format older and more widespread than any tool written for it.

---

## Key Concepts

- **The format is the interface.** The list is `sha256sum`'s own, so
  `sha256sum -c SHA256SUMS` checks a folder on a machine that has never heard
  of this package. The package adds convenience, never a requirement.
- **Three findings.** A file is missing, changed, or not listed. The last one
  is what `sha256sum -c` cannot see, and what a folder that only ever grows
  needs most.
- **Recording adds.** A line once written is never rewritten by recording; a
  new file gets a new line. A folder may grow, it does not change.
- **One value pins a folder.** The SHA-256 of the list names every file in it,
  so a result that carries this value says exactly which data it came from.
- **Readers read.** `verify` and `state` compare and report. Which files a
  list names is decided where the list is kept.
- **The tool and the catalogue are two things.** The tool is this package,
  for anyone. A catalogue is a directory of entries, in Git, one person's or
  one group's, and private if they wish; the tool finds it by its
  `datastamp.toml` and knows nothing else about it.
- **The entry in Git, the bytes outside, a copy beside them.** A dataset's
  folder carries a copy of its entry, so it explains and proves itself where
  the catalogue is not at hand.

---

## Design Principles

1. **No dependency.** Every repository that reads data imports this package.
2. **Fail loudly.** A malformed line is an error with its file and line
   number, a missing list is an error and not an empty one.
3. **Nothing is configured.** Every path comes in as an argument.

---

## See Also
- **[README.md](README.md)** — Project overview
- **[ROADMAP.md](ROADMAP.md)** — Milestone planning
- **[AGENTS.md](AGENTS.md)** — Binding rules for AI coding assistants
