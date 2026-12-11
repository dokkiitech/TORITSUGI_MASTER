from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .store import FileStore
from .worker import run


def main():
    parser = argparse.ArgumentParser(prog="python -m toritsugi", description="Toritsugi Master")
    parser.add_argument("--state", type=Path, default=Path(".local/state.json"))
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("tick", help="run the worker once against the local state (syncs if due, sends due notifications)")
    sub.add_parser("sync", help="sync now against the local state")
    sub.add_parser("serve", help="run the web UI locally (see toritsugi.devserver)")
    args, rest = parser.parse_known_args()
    if args.command == "serve":
        from .devserver import main as serve
        sys.argv = [sys.argv[0], "--state", str(args.state), *rest]
        return serve()
    result = run(FileStore(args.state), force_sync=args.command == "sync")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
