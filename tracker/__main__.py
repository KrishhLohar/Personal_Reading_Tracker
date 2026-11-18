import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys

from .store import STATUSES, Store, TrackerError
from .web import make_server


def main():
    parser = argparse.ArgumentParser(description="Personal Reading Tracker")
    parser.add_argument("--db", type=Path, default=os.environ.get("READING_TRACKER_DB") or
                        Path.home() / ".local/share/reading-tracker/journal.sqlite3")
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="Start the local web app")
    serve.add_argument("--port", type=int, default=8765, choices=range(0, 65536), metavar="PORT")
    for operation in ("dashboard", "books", "tags", "history", "monthly", "completed", "seed"):
        commands.add_parser(operation)
    for operation in ("add-book", "edit-book"):
        book = commands.add_parser(operation)
        if operation == "edit-book":
            book.add_argument("book_id", type=int)
            book.add_argument("--clear-tags", action="store_true")
        book.add_argument("title")
        book.add_argument("author")
        book.add_argument("pages", type=int)
        book.add_argument("status", choices=STATUSES)
        book.add_argument("--tag", type=int, action="append")
    commands.add_parser("add-tag").add_argument("name")
    tag = commands.add_parser("rename-tag")
    tag.add_argument("tag_id", type=int)
    tag.add_argument("name")
    log = commands.add_parser("log")
    log.add_argument("book_id", type=int)
    log.add_argument("date")
    log.add_argument("pages", type=int)
    commands.add_parser("backup").add_argument("destination", type=Path)
    args = parser.parse_args()
    store = Store(args.db)
    try:
        store.initialize()
        command = args.command
        if command == "serve":
            with make_server(store, args.port) as server:
                print(f"Reading Tracker is running at http://127.0.0.1:{server.server_port}/", flush=True)
                try:
                    server.serve_forever()
                except KeyboardInterrupt:
                    pass
            return 0
        if command in {"add-book", "edit-book"}:
            clear = getattr(args, "clear_tags", False)
            if clear and args.tag:
                raise TrackerError("Choose either --clear-tags or --tag.")
            result = store.save_book(args.title, args.author, args.pages, args.status, [] if clear else args.tag,
                                     getattr(args, "book_id", None))
        elif command in {"add-tag", "rename-tag"}:
            result = store.save_tag(args.name, getattr(args, "tag_id", None))
        elif command == "log":
            result = store.log(args.book_id, args.date, args.pages)
        elif command == "seed":
            result = store.seed()
        elif command == "backup":
            result = store.backup(args.destination)
        else:
            result = store.snapshot()
            if command != "dashboard":
                result = result[{"history": "sessions", "monthly": "months"}.get(command, command)]
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return 0
    except TrackerError as error:
        code, message = error.code, str(error)
    except FileExistsError:
        code, message = "conflict", "Choose a backup destination that does not exist."
    except (sqlite3.Error, OSError):
        code, message = "unavailable", "Check database path, file permissions, locks, or the selected port."
    print(json.dumps({"error": {"code": code, "message": message}}), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
