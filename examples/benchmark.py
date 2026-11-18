"""Measure snapshots over a synthetic local journal. Run as a module at the repo root."""

from datetime import date, timedelta
import json
from pathlib import Path
import platform
import sqlite3
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from tracker.store import Store


def main():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "benchmark.sqlite3"
        store = Store(path)
        store.initialize()
        start = date(2024, 1, 1)
        dates = [(start + timedelta(days=i)).isoformat() for i in range(100)]
        began = perf_counter()
        with store.transaction(write=True) as db:
            db.executemany("INSERT INTO books VALUES (?, ?, 'Fictional Author', 300, 'reading')",
                           ((i, f"Synthetic book {i}") for i in range(1, 201)))
            db.executemany("INSERT INTO tags VALUES (?, ?, ?)", ((i, f"Tag {i}", f"tag {i}") for i in (1, 2)))
            db.executemany("INSERT INTO book_tags VALUES (?, ?)", ((i, tag) for i in range(1, 201) for tag in (1, 2)))
            db.executemany("INSERT INTO reading_sessions(book_id, date, pages) VALUES (?, ?, 12)",
                           ((i, day) for i in range(1, 201) for day in dates))
        load_ms = (perf_counter() - began) * 1000
        times = []
        for _ in range(9):
            began = perf_counter()
            snapshot = store.snapshot()
            times.append((perf_counter() - began) * 1000)
        assert sum(month["pages"] for month in snapshot["months"]) == 240_000
        print(json.dumps({
            "platform": platform.platform(), "python": platform.python_version(),
            "sqlite": sqlite3.sqlite_version, "books": 200, "sessions": 20000,
            "database_bytes": path.stat().st_size, "batch_insert_ms": round(load_ms, 2),
            "snapshot_first_ms": round(times[0], 2),
            "snapshot_warm_median_ms": round(median(times[1:]), 2), "warm_runs": len(times) - 1,
        }, indent=2))


if __name__ == "__main__":
    main()
