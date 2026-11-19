from __future__ import annotations

from rea_desktop.cli import main

# The guard matters: job workers use multiprocessing "spawn", which re-imports the main module in each
# child. Without it, `python -m rea_desktop` would start a second app inside every analysis process.
if __name__ == "__main__":
    raise SystemExit(main())
