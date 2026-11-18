from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from tracker.store import Store, TrackerError, calendar_date, integer
from tracker.web import make_server


class JournalTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "journal.sqlite3"
        self.store = Store(self.path)
        self.store.initialize()

    def book(self, title="Example"):
        return self.store.save_book(title, "Fictional Author", 200, "reading")["id"]

    def test_t2_01_validation(self):
        for values in [(" ", "Author", 20, "reading"), ("Title", "", 20, "reading"),
                       ("Title", "Author", 0, "reading"), ("Title", "Author", 100001, "reading"),
                       ("Title", "Author", True, "reading"), ("Title", "Author", 4, "done")]:
            with self.subTest(values=values), self.assertRaises(TrackerError):
                self.store.save_book(*values)
        self.assertEqual(self.store.snapshot()["books"], [])

    def test_t2_02_month_boundary(self):
        book = self.book()
        self.store.log(book, "2026-11-01", 17)
        self.store.log(book, "2026-10-31", 25)
        self.store.log(book, "2026-11-01", 10)
        snapshot = self.store.snapshot()
        self.assertEqual(snapshot["months"], [
            {"month": "2026-11", "pages": 27, "sessions": 2},
            {"month": "2026-10", "pages": 25, "sessions": 1},
        ])
        self.assertEqual([row["pages"] for row in snapshot["sessions"]], [10, 17, 25])

    def test_t2_03_tags_do_not_multiply(self):
        tags = [self.store.save_tag(name)["id"] for name in ("Fiction", "Nature")]
        book = self.store.save_book("Example", "Author", 200, "reading", tags)["id"]
        self.store.log(book, "2026-11-01", 17)
        self.store.save_tag("Literature", tags[0])
        snapshot = self.store.snapshot()
        self.assertEqual(snapshot["books"][0]["tags"], tags)
        self.assertEqual(snapshot["books"][0]["pages_read"], 17)
        self.assertEqual(snapshot["months"][0]["pages"], 17)
        self.assertEqual({row["name"] for row in snapshot["tags"]}, {"Literature", "Nature"})

    def test_t2_04_process_restart(self):
        self.store.seed()
        output = subprocess.check_output([sys.executable, "-m", "tracker", "--db", str(self.path), "dashboard"])
        self.assertEqual(json.loads(output), self.store.snapshot())
        self.assertEqual([row["pages"] for row in json.loads(output)["months"]], [163, 87, 84, 53, 224])

    def test_t2_05_explicit_status(self):
        book = self.book()
        self.store.log(book, "2026-11-01", 200)
        self.assertEqual(self.store.snapshot()["completed"], [])
        self.store.save_book("Example", "Fictional Author", 200, "completed", book_id=book)
        self.assertEqual(self.store.snapshot()["completed"][0]["id"], book)
        self.store.save_book("Example", "Fictional Author", 200, "to-read", book_id=book)
        self.assertEqual(self.store.snapshot()["completed"], [])

    def test_validation_calendar_limits(self):
        for invalid in ("2026-02-29", "20261118", "2026-W01-1", "0000-11-18", "2026-11-18T00:00", None):
            with self.subTest(invalid=invalid), self.assertRaises(TrackerError):
                calendar_date(invalid)
        for valid in ("0001-01-01", "2024-02-29", "9999-12-31"):
            self.assertEqual(calendar_date(valid), valid)
            self.store.log(self.book(valid), valid, 1)
        for invalid in (True, 1.0, "10"):
            with self.assertRaises(TrackerError):
                integer(invalid, "test value")

    def test_atomic_book_edit_and_recovery(self):
        book = self.book()
        self.store.log(book, "2026-11-01", 35)
        before = self.store.snapshot()
        for args in [("Shorter", 33, []), ("Changed", 200, [999])]:
            title, pages, tags = args
            with self.assertRaises(TrackerError):
                self.store.save_book(title, "Author", pages, "completed", tags, book)
            self.assertEqual(self.store.snapshot(), before)
        with self.assertRaises(TrackerError):
            self.store.log(book, "2026-11-01", 201)
        self.store.log(book, "2026-11-02", 20)
        self.assertEqual(self.store.snapshot()["months"][0]["pages"], 55)

    def test_concurrent_duplicate_sessions(self):
        book = self.book()

        def log():
            try:
                self.store.log(book, "2026-11-01", 10)
                return "saved"
            except TrackerError as error:
                return error.code

        with ThreadPoolExecutor(max_workers=2) as workers:
            self.assertCountEqual(workers.map(lambda _: log(), range(2)), ["saved", "conflict"])
        self.assertEqual(len(self.store.snapshot()["sessions"]), 1)

    def test_duplicate_seed_tags_and_books(self):
        self.store.seed()
        before = self.store.snapshot()
        with self.assertRaises(TrackerError):
            self.store.seed()
        with self.assertRaises(TrackerError):
            self.store.save_tag("  FICTION  ")
        book = before["books"][0]
        with self.assertRaises(TrackerError):
            self.store.save_book(book["title"], book["author"], book["pages"], book["status"])
        self.assertEqual(self.store.snapshot(), before)

    def test_backup_and_schema_version(self):
        self.store.seed()
        destination = self.path.with_name("backup.sqlite3")
        self.store.backup(destination)
        self.assertEqual(Store(destination).snapshot(), self.store.snapshot())
        with self.assertRaises(FileExistsError):
            self.store.backup(destination)
        with self.store.transaction(write=True) as connection:
            self.assertEqual(connection.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertFalse(connection.execute("PRAGMA foreign_key_check").fetchall())
            connection.execute("PRAGMA user_version = 2")
        with self.assertRaises(TrackerError):
            self.store.initialize()

    def test_cli_invalid_exit_and_json(self):
        run = subprocess.run([sys.executable, "-m", "tracker", "--db", str(self.path),
                              "add-book", " ", "Author", "20", "reading"], capture_output=True)
        self.assertEqual(run.returncode, 1)
        self.assertEqual(json.loads(run.stderr)["error"]["code"], "invalid_input")

    def test_persistence_constraints(self):
        with self.assertRaises(TrackerError), self.store.transaction(write=True) as db:
            db.execute("INSERT INTO reading_sessions(book_id, date, pages) VALUES (999, '2026-11-01', 1)")
        with self.assertRaises(TrackerError), self.store.transaction(write=True) as db:
            db.execute("INSERT INTO books(title, author, pages, status) VALUES ('Title', 'Author', -1, 'reading')")
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
        db.close()

    def test_http_contract_and_policy(self):
        server = make_server(self.store, 0)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        origin = f"http://127.0.0.1:{server.server_port}"

        def request(method, path, content=None, **overrides):
            connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
            try:
                headers = {"Content-Type": "application/json", "Origin": origin, **overrides}
                connection.request(method, path, content, headers)
                response = connection.getresponse()
                self.assertIn("default-src 'self'", response.getheader("Content-Security-Policy"))
                return response.status, json.loads(response.read())
            finally:
                connection.close()

        payload = json.dumps({"title": "A Book", "author": "Author", "pages": 33, "status": "reading"})
        self.assertEqual(request("POST", "/api/books", payload, Origin="http://different.invalid")[0], 403)
        self.assertEqual(request("GET", "/api/journal", Host="different.invalid")[0], 403)
        self.assertEqual(request("POST", "/api/books", payload, **{"Content-Type": "text/plain"})[0], 415)
        self.assertEqual(request("POST", "/api/books", " " * 16385)[0], 413)
        self.assertEqual(request("POST", "/api/books", "{")[0], 400)
        self.assertEqual(request("POST", "/api/books", payload), (201, {"id": 1}))
        self.assertEqual(request("POST", "/api/books", payload)[0], 409)
        self.assertEqual(request("GET", "/api/journal")[1]["books"][0]["title"], "A Book")


if __name__ == "__main__":
    unittest.main()
