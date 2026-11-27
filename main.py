"""Convenience entry point to run the calculator directly via `python3 main.py`."""

import sys

from calculator.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
