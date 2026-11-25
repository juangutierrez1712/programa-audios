"""Lanzador para PyInstaller (equivale a `python -m separa`)."""
import sys

from separa.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
