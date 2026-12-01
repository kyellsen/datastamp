"""`python -m datastamp <command>` — the same entry point as the `datastamp` command."""

import sys

from datastamp.cli import main

sys.exit(main())
