"""SHA-256 lists for data folders: record a folder's state and tell whether it still matches.

A recorded folder carries a `SHA256SUMS` at its root, in `sha256sum`'s own
format. A program that reads such a folder asks three things of it:

    import datasums

    datasums.verify(folder)             # missing, changed, unlisted
    datasums.state(folder)              # one value that pins every file
    datasums.checked(folder, "a.csv")   # the path, after its content matched
"""

from datasums.sums import (
    BESIDE,
    MANIFEST_NAME,
    SUMS_NAME,
    SumsError,
    Verdict,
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

__version__ = "0.1.0"

__all__ = [
    "BESIDE",
    "MANIFEST_NAME",
    "SUMS_NAME",
    "SumsError",
    "Verdict",
    "__version__",
    "checked",
    "compare",
    "read_sums",
    "sha256",
    "state",
    "tree_files",
    "tree_sums",
    "unlisted_sums",
    "verify",
    "write_sums",
]
