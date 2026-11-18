# Personal Reading Tracker

Reading Room is a local journal for readers who want to reconstruct what they read and see how their reading adds up over time. Add and edit books, organize them with reusable tags, log reading sessions, browse history and monthly totals, and filter for books explicitly marked completed.

![Reading Room dashboard with fictional data](docs/overview.png)

## Start locally

Install a current Python 3.12 patch release, then open a terminal in the source checkout. The app uses Python’s standard library, SQLite and a buildless browser UI. An up-to-date browser with native dialog support is required. See [verification](docs/verification.md) for the measured environment.

```sh
python3.12 -m tracker --help
python3.12 -m tracker serve
```

Open [Reading Room](http://127.0.0.1:8765/). Stop the server with Ctrl+C. The default database is `~/.local/share/reading-tracker/journal.sqlite3`. Use `--db PATH` before any command or set `READING_TRACKER_DB` to override it. Use `serve --port PORT` to select a different port. Port 0 asks the OS for an available port and prints the URL.

## Review with fictional data

Run these commands from a fresh directory copy of the source, or use a new database path.

```sh
python3.12 -m tracker --db demo.sqlite3 seed
python3.12 -m tracker --db demo.sqlite3 monthly
python3.12 -m tracker --db demo.sqlite3 serve
```

1. Open Overview. The sample has four books, two currently reading, one completed and nine sessions.
2. Open History. July through November totals are respectively 224, 53, 84, 87 and 163 pages. October is 42 + 45. November is 46 + 38 + 47 + 32.
3. In Tags, add a tag. In Library, add a 200-page book, assign the new tag and mark it Reading. Try a title made entirely of spaces, then correct it and save.
4. Log 20 pages on October 31, 2026 and 24 on November 1, 2026. October and November should now show 107 and 187. Repeat the second session to check duplicate feedback. Cancel or correct the entry to continue.
5. Edit the book and set it to Completed. Verify that it appears in the Library’s Completed view. Stop and restart with the same database path, then reopen History.

The seeded dates are fixed. “Pages this month” follows the browser’s current local calendar month. Sessions keep the date you enter with no timezone conversion. Book progress reflects all logged pages and can exceed the book length on rereads. Exact duplicate book title and author pairs and exact duplicate sessions are rejected. For two same-size readings of the same book on the same date, log one combined session when it fits the book length. Dates before or after today are permitted. Tag names are case-insensitively unique.

## CLI

All commands use `python3.12 -m tracker [--db PATH] COMMAND`. Writes return JSON objects, reports return JSON arrays except for `dashboard`, which returns the combined journal. Expected application errors return JSON on stderr, exit 1. Command syntax errors use argparse help and exit 2.

| Commands | Arguments or result |
|---|---|
| `add-book` | `TITLE AUTHOR PAGES STATUS [--tag ID ...]` |
| `edit-book` | `ID TITLE AUTHOR PAGES STATUS [--tag ID ... \| --clear-tags]`. Omitting tags keeps existing assignments. |
| `add-tag`, `rename-tag` | `NAME` or `ID NAME` |
| `log` | `BOOK_ID YYYY-MM-DD PAGES` |
| `books`, `tags`, `history`, `monthly`, `completed`, `dashboard` | Read the corresponding collection or the whole journal |
| `seed`, `backup`, `serve` | Seed an empty database, back up to `DESTINATION`, or launch on `--port PORT` |

```sh
python3.12 -m tracker --db demo.sqlite3 add-tag 'Field notes'
python3.12 -m tracker --db demo.sqlite3 add-book 'A Fictional Book' 'A Fictional Author' 200 reading --tag 5
python3.12 -m tracker --db demo.sqlite3 log 5 2026-11-18 20
python3.12 -m tracker --db demo.sqlite3 edit-book 5 'A Fictional Book' 'A Fictional Author' 200 completed
python3.12 -m tracker --db demo.sqlite3 completed
```

## Local HTTP API

Writes require exact local Origin and `Content-Type: application/json`. Request bodies are capped at 16 KiB. Each mutation returns `{"id": number}`, status 201 for POST and 200 for PUT. `tag_ids` is optional. Sending an empty array clears assignments. Only documented fields are accepted.

| Method and path | JSON or result |
|---|---|
| GET `/api/journal` | `books` and `completed` entries have `id, title, author, pages, status, pages_read, tags` (tag IDs). `tags` entries have `id, name`. `sessions` entries have `id, book_id, title, date, pages`. `months` entries have `month, pages, sessions`. |
| POST `/api/books`, PUT `/api/books/ID` | `{"title":"An Example","author":"Fictional Author","pages":200,"status":"reading","tag_ids":[]}`. Status is `to-read`, `reading` or `completed`. |
| POST `/api/tags`, PUT `/api/tags/ID` | `{"name":"Field notes"}` |
| POST `/api/sessions` | `{"book_id":1,"date":"2026-11-18","pages":20}` |

Errors use `{"error":{"code":"invalid_input","message":"…"}}`. HTTP codes include 400 for invalid data, 403 for unexpected host/origin, 404 for missing records, 409 for conflicts, 413 for oversized bodies, 415 for the wrong media type and 503 for storage failures. The browser refreshes the journal following each write. Reload after a separate CLI change.

## Maintenance and limitations

- Back up with `python3.12 -m tracker --db demo.sqlite3 backup demo-backup.sqlite3`. The destination must be new. To restore or reset, stop all processes using the journal, move the old database aside and start with a copy of the backup or a new file path.
- If the port is busy, use a different `--port`. For database errors check directory permissions, file path, and open writers, then retry. The server prints the local URL and application errors appear in the browser or CLI. Request bodies and journal contents stay out of server logs.
- Keep the database and backups in a private folder. SQLite files are ordinary unencrypted files. The design assumes a trusted local OS user and browser. There are no accounts, external services or sync.
- The first release has no session deletion or editing, no tag deletion, and no completion dates. A paginated history and session correction workflow are possible extensions.
- Distribution is the source checkout. GitHub visibility and license are pending an owner decision. Design and feature scope credit the owner's Personal Reading Tracker handbook. Sample records and artwork are fictional. Python and SQLite are supplied by the installed runtime.

## Development

Run `python3.12 -m unittest discover -s tests -v` and `python3.12 -m examples.benchmark`. See the [architecture](docs/architecture.md), [verification](docs/verification.md), [contribution guide](CONTRIBUTING.md) and [security notes](SECURITY.md).
