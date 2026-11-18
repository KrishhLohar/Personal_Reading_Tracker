"""Validation, transactions, and reporting shared by both interfaces."""

from contextlib import contextmanager
from datetime import date
from pathlib import Path
import sqlite3
import unicodedata

STATUSES = ("to-read", "reading", "completed")
MAX_PAGES = 100_000
MAX_ID = 2**63 - 1

SCHEMA = (
    """CREATE TABLE books (
        id INTEGER PRIMARY KEY, title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 200),
        author TEXT NOT NULL CHECK(length(trim(author)) BETWEEN 1 AND 120),
        pages INTEGER NOT NULL CHECK(pages BETWEEN 1 AND 100000),
        status TEXT NOT NULL CHECK(status IN ('to-read', 'reading', 'completed')),
        UNIQUE(title, author)
    ) STRICT""",
    """CREATE TABLE tags (
        id INTEGER PRIMARY KEY, name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 40),
        key TEXT NOT NULL UNIQUE
    ) STRICT""",
    """CREATE TABLE book_tags (
        book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
        tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
        PRIMARY KEY(book_id, tag_id)
    ) STRICT""",
    """CREATE TABLE reading_sessions (
        id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id),
        date TEXT NOT NULL CHECK(substr(date, 1, 4) <> '0000'
            AND coalesce(date(date, '+0 days') = date, 0)),
        pages INTEGER NOT NULL CHECK(pages BETWEEN 1 AND 100000),
        UNIQUE(book_id, date, pages)
    ) STRICT""",
    "CREATE INDEX session_history ON reading_sessions(date DESC, id DESC)",
    "CREATE INDEX tags_by_tag ON book_tags(tag_id)",
)


class TrackerError(Exception):
    def __init__(self, message, code="invalid_input"):
        super().__init__(message)
        self.code = code


def clean_text(value, label, maximum):
    if isinstance(value, str):
        value = unicodedata.normalize("NFC", value.strip())
        if 1 <= len(value) <= maximum and not any(
            unicodedata.category(char) in {"Cc", "Cs"} for char in value
        ):
            return value
    raise TrackerError(f"Enter {label} with 1 to {maximum} characters.")


def integer(value, label, maximum=MAX_PAGES):
    if type(value) is int and 1 <= value <= maximum:
        return value
    raise TrackerError(f"Enter {label} as a whole number from 1 to {maximum:,}.")


def calendar_date(value):
    try:
        if isinstance(value, str) and date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise TrackerError("Enter a real calendar date in YYYY-MM-DD format.")


class Store:
    def __init__(self, path):
        self.path = Path(path)

    @contextmanager
    def transaction(self, write=False):
        connection = sqlite3.connect(self.path, timeout=3)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
            connection.commit()
        except sqlite3.IntegrityError as error:
            raise TrackerError("This entry already exists or conflicts with saved data.", "conflict") from error
        finally:
            connection.close()

    def initialize(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.transaction(write=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                for statement in SCHEMA:
                    db.execute(statement)
                db.execute("PRAGMA user_version = 1")
            elif version != 1:
                raise TrackerError("This database needs a compatible version of the tracker.", "database_version")

    def save_book(self, title, author, pages, status, tag_ids=None, book_id=None):
        title = clean_text(title, "a title", 200)
        author = clean_text(author, "an author", 120)
        pages = integer(pages, "the book length")
        if status not in STATUSES:
            raise TrackerError("Choose To read, Reading, or Completed.")
        if tag_ids is not None:
            if not isinstance(tag_ids, list) or len(tag_ids) > 100:
                raise TrackerError("Choose up to 100 tags.")
            tag_ids = {integer(item, "a tag ID", MAX_ID) for item in tag_ids}
        with self.transaction(write=True) as db:
            if book_id is None:
                book_id = db.execute(
                    "INSERT INTO books(title, author, pages, status) VALUES (?, ?, ?, ?)",
                    (title, author, pages, status),
                ).lastrowid
            else:
                integer(book_id, "a book ID", MAX_ID)
                if db.execute(
                    "SELECT 1 FROM reading_sessions WHERE book_id = ? AND pages > ?", (book_id, pages)
                ).fetchone():
                    raise TrackerError("Book length cannot be shorter than one of its reading sessions.")
                updated = db.execute(
                    "UPDATE books SET title = ?, author = ?, pages = ?, status = ? WHERE id = ?",
                    (title, author, pages, status, book_id),
                )
                if not updated.rowcount:
                    raise TrackerError("Choose a book that exists.", "not_found")
            if tag_ids is not None:
                for tag_id in tag_ids:
                    if not db.execute("SELECT 1 FROM tags WHERE id = ?", (tag_id,)).fetchone():
                        raise TrackerError("A selected tag no longer exists. Refresh and choose again.", "not_found")
                db.execute("DELETE FROM book_tags WHERE book_id = ?", (book_id,))
                db.executemany("INSERT INTO book_tags VALUES (?, ?)", ((book_id, tag) for tag in tag_ids))
        return {"id": book_id}

    def save_tag(self, name, tag_id=None):
        name = clean_text(name, "a tag name", 40)
        key = name.casefold()
        with self.transaction(write=True) as db:
            if tag_id is None:
                tag_id = db.execute("INSERT INTO tags(name, key) VALUES (?, ?)", (name, key)).lastrowid
            else:
                integer(tag_id, "a tag ID", MAX_ID)
                if not db.execute("UPDATE tags SET name = ?, key = ? WHERE id = ?", (name, key, tag_id)).rowcount:
                    raise TrackerError("Choose a tag that exists.", "not_found")
        return {"id": tag_id}

    def log(self, book_id, date, pages):
        integer(book_id, "a book ID", MAX_ID)
        calendar_date(date)
        integer(pages, "the session pages")
        with self.transaction(write=True) as db:
            book = db.execute("SELECT pages FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                raise TrackerError("Choose a book that exists.", "not_found")
            if pages > book["pages"]:
                raise TrackerError(f"Enter at most {book['pages']:,} pages for this book.")
            session_id = db.execute(
                "INSERT INTO reading_sessions(book_id, date, pages) VALUES (?, ?, ?)", (book_id, date, pages)
            ).lastrowid
        return {"id": session_id}

    def snapshot(self):
        with self.transaction() as db:
            books = {row["id"]: dict(row, tags=[]) for row in db.execute("""
                WITH totals AS (SELECT book_id, sum(pages) AS pages FROM reading_sessions GROUP BY book_id)
                SELECT books.*, coalesce(totals.pages, 0) AS pages_read
                FROM books LEFT JOIN totals ON books.id = totals.book_id ORDER BY books.id DESC
            """)}
            for link in db.execute("SELECT * FROM book_tags ORDER BY tag_id"):
                books[link["book_id"]]["tags"].append(link["tag_id"])
            tags = [dict(row) for row in db.execute("SELECT id, name FROM tags ORDER BY key, id")]
            sessions = [dict(row) for row in db.execute("""
                SELECT s.*, b.title FROM reading_sessions s JOIN books b ON b.id = s.book_id
                ORDER BY s.date DESC, s.id DESC
            """)]
            months = [dict(row) for row in db.execute("""
                SELECT substr(date, 1, 7) AS month, sum(pages) AS pages, count(*) AS sessions
                FROM reading_sessions GROUP BY month ORDER BY month DESC
            """)]
        return {
            "books": list(books.values()), "tags": tags, "sessions": sessions, "months": months,
            "completed": [book for book in books.values() if book["status"] == "completed"],
        }

    def backup(self, destination):
        destination = Path(destination)
        with destination.open("xb"):
            pass
        try:
            with self.transaction() as source:
                target = sqlite3.connect(destination)
                try:
                    source.backup(target)
                finally:
                    target.close()
        except Exception:
            destination.unlink()
            raise
        return {"backup": str(destination)}

    def seed(self):
        """Populate an empty journal atomically with fictional records."""
        from .sample import BOOKS, TAGS, LINKS, SESSIONS

        with self.transaction(write=True) as db:
            if db.execute("SELECT EXISTS(SELECT 1 FROM books UNION ALL SELECT 1 FROM tags)").fetchone()[0]:
                raise TrackerError("Sample data requires an empty journal. Choose a new database.", "conflict")
            db.executemany("INSERT INTO books VALUES (?, ?, ?, ?, ?)", BOOKS)
            db.executemany("INSERT INTO tags VALUES (?, ?, ?)", ((i, name, name.casefold()) for i, name in TAGS))
            db.executemany("INSERT INTO book_tags VALUES (?, ?)", LINKS)
            db.executemany("INSERT INTO reading_sessions(book_id, date, pages) VALUES (?, ?, ?)", SESSIONS)
        return {"books": len(BOOKS), "sessions": len(SESSIONS)}
