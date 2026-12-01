"""`python -m datasums <command>` — the same entry point as the `datasums` command."""

import sys

from datasums.cli import main

sys.exit(main())
