"""Allow running the calculator package via `python3 -m calculator`."""

import sys

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
