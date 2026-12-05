"""Export or check the HTTP contract from the same routes used by the server."""

import argparse
import json
from pathlib import Path

from app.main import app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[2] / "contracts/openapi.json"
    content = json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if not path.exists() or path.read_text() != content:
            raise SystemExit("OpenAPI export is stale. Run make contracts.")
    else:
        path.write_text(content)


if __name__ == "__main__":
    main()
