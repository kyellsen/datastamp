"""The loaders, and how a manifest's `loader:` finds one.

Two kinds, one interface (`base.Loader`):

- **Shared loaders** live in this package, one module per kind of source, and
  are named in `BUILTIN`. A manifest picks one by name: `loader: zenodo`.
- **A dataset's own loader** is a `loader.py` beside its manifest, picked with
  `loader: local`. It exports `LOADER`. That is the place for a source no
  other dataset shares, so a one-off never grows a branch in shared code.
"""

import importlib.util
from pathlib import Path

from datastamp.catalogue.loaders import dataverse, eidc, file_list, opendata_sh, zenodo
from datastamp.catalogue.loaders.base import Loader
from datastamp.catalogue.manifest import CatalogueError, Dataset

LOCAL = "local"
LOCAL_MODULE = "loader.py"

BUILTIN: dict[str, Loader] = {
    "dataverse": dataverse.LOADER,
    "eidc": eidc.LOADER,
    "file_list": file_list.LOADER,
    "opendata_sh": opendata_sh.LOADER,
    "zenodo": zenodo.LOADER,
}


def _local(path: Path, ident: str) -> Loader:
    if not path.is_file():
        raise CatalogueError(f"{ident}: `loader: {LOCAL}` but no {path}")
    spec = importlib.util.spec_from_file_location(f"_dataset_loader_{path.parent.name}", path)
    if spec is None or spec.loader is None:
        raise CatalogueError(f"{path}: not importable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    loader = getattr(module, "LOADER", None)
    if loader is None or not callable(getattr(loader, "fetch", None)):
        raise CatalogueError(f"{path}: must export LOADER with a fetch() method")
    return loader


def resolve(dataset: Dataset) -> Loader:
    """Return the loader a dataset's manifest names.

    Raises:
        CatalogueError: The manifest names no loader, the name is neither a
            shared loader nor `local`, or the dataset's own `loader.py` is
            missing or exports no `LOADER`.
    """
    name = dataset.manifest.loader
    if name is None:
        raise CatalogueError(f"{dataset.ident}: no loader, its files are kept as recorded")
    if name == LOCAL:
        return _local(dataset.directory / LOCAL_MODULE, dataset.ident)
    if name not in BUILTIN:
        known = ", ".join([*BUILTIN, LOCAL])
        raise CatalogueError(f"{dataset.ident}: unknown loader '{name}' (known: {known})")
    return BUILTIN[name]
