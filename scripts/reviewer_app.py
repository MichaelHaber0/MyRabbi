"""Start the local, authenticated reviewer web application (see docs/REVIEWER_APP.md).

    uv run python scripts/reviewer_app.py --demo                 # synthetic demo, nothing real
    uv run python scripts/reviewer_app.py --workspace DIR --corpus library.db

The server only ever listens on a loopback address. It is a review tool: it never releases
anything to users and nothing it shows is a ruling.
"""

import sys

from myrabbi.reviewer_app.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
