"""Thin CLI shim — delegates to runtime.config.cli."""
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from src.protocols.runtime.config.cli import main

if __name__ == "__main__":
    main()
