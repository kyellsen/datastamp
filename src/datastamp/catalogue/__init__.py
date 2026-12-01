"""The catalogue commands: fetch, pull, record, place, verify, index.

A catalogue is a directory in Git that describes datasets: per dataset a
manifest and a SHA-256 list, and for a published one the record of its source.
The files themselves lie elsewhere, each folder carrying a copy of its entry.
This subpackage is what keeps the two in step.

It needs the extra `catalogue` (pydantic, PyYAML, python-dotenv). The core of
`datastamp` does not: importing `datastamp` never imports this.
"""
