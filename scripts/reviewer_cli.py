"""Entry point for the local rabbinical review tool (see docs/RABBI_REVIEWER_GUIDE.md)."""

import sys

from myrabbi.review.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
