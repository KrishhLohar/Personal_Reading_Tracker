"""Fictional journal with independently calculable totals."""

BOOKS = (
    (1, "The Atlas of Quiet Places", "Nora Vale", 224, "completed"),
    (2, "A Field Guide to Tomorrow", "Iris Calder", 280, "to-read"),
    (3, "Gardens at the Edge of Night", "Mira Sen", 304, "reading"),
    (4, "The Cartographer’s Table", "Ellis Rowan", 320, "reading"),
)
TAGS = ((1, "Fiction"), (2, "Nature"), (3, "Speculative"), (4, "Essays"))
LINKS = ((1, 4), (2, 3), (3, 1), (3, 2), (4, 1))
SESSIONS = (
    (1, "2026-07-12", 224),
    (3, "2026-08-18", 53),
    (4, "2026-09-28", 84),
    (3, "2026-10-21", 42),
    (4, "2026-10-31", 45),
    (4, "2026-11-01", 46),
    (3, "2026-11-10", 38),
    (4, "2026-11-16", 47),
    (3, "2026-11-18", 32),
)
