# Architecture

The browser and CLI call the same Python store. Validation runs before writes. SQLite uses schema version 1, foreign keys on every connection, immediate transactions for writers and deferred transactions for consistent snapshots. Schema changes require an explicit migration and a pre-migration backup. An unknown schema version is rejected.

![Tracker schema](diagrams/schema.svg)

Books have an explicit status and independent tags. Tags are normalized for uniqueness using Unicode normalization and case folding. The junction table enforces one link per pair. Sessions are unique by book, date and pages to catch duplicate saves. Two sessions on the same day with different page counts are allowed. Pages read may exceed a book’s length across sessions to support rereads, but an individual session cannot exceed the book length. A book cannot be shortened below its longest saved session. Any recorded calendar date is allowed.

Monthly totals group sessions by the first seven characters of a validated ISO date. Book progress is aggregated per book before tags are loaded separately. Session history sorts by date descending, then ID descending. An index serves history and another serves per-book aggregation. Dashboard queries read the journal in one snapshot. The full snapshot scales with the size of the journal.

The local server binds IPv4 loopback and accepts its exact host header. Writes require same-origin JSON with a capped request body. The browser renders stored content via text nodes. SQLite files can be backed up online using the CLI. Close all interfaces before restoring a backup.
