"""Run the command line tool as ``python -m safejoin``."""

import sys

from ._cli import main

if __name__ == "__main__":
    sys.exit(main())
