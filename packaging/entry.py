"""Entry point of the packaged app (PyInstaller). Same as `rea-desktop` on the command line."""

from rea_desktop.cli import main

if __name__ == "__main__":  # required: analysis children re-import the main module (multiprocessing spawn)
    raise SystemExit(main())
