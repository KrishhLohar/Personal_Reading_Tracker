# Review build verification

Physical environment was macOS 26.5.1 on Apple M2, Python 3.12.13, SQLite 3.53.4 and Chrome 157.0.8103.79. CI is configured for Linux, macOS and Windows with Python 3.12. GitHub execution is pending publication. The measured support claim is this Mac and browser.

| Check | Executed result |
|---|---|
| `python3.12 -m unittest discover -s tests -v` | 13 passed, including every handbook T2 case. |
| Coverage.py 7.17.3 with subprocess tracing | 87% Python statement coverage, 259 of 297 statements. Store 95%, HTTP adapter 83%, CLI 78%. Browser JavaScript excluded. |
| Browser actions | Passed empty state, tag creation and rename, book creation and edit, title validation and correction, session save and duplicate recovery, monthly totals, completed filter, fetch failure and retry, server restart. |
| Browser accessibility | Six axe scans against WCAG 2.0 A/AA and WCAG 2.1 AA tags yielded zero violations across the scanned states. Desktop 1440×1050 and mobile 390×844 screenshots were inspected. |
| Storage and local HTTP review | Integrity and foreign-key checks, duplicate concurrency, backup and reopen, origin and host rejection, typed JSON, bounded body, parsing errors, parameter bindings and DOM text rendering checked. |
| Runtime/package review | No third-party runtime packages or remote assets. Optional browser tooling is pinned in its npm lockfile. npm audit reported zero known vulnerabilities at verification. |
| Performance | 200 books, 20,000 sessions, two tags per book. 1,515,520-byte database. Batch insert 58.26 ms, first Python snapshot 53.13 ms, median of eight subsequent snapshots 54.06 ms. Excludes browser rendering and HTTP. |

## Reproduce

Run the Python tests and benchmark from the checkout root. The workload is synthetic and validates a total of 240,000 pages.

With Node 25 and Chrome installed, run `npm ci --prefix tests/browser`, then `npm --prefix tests/browser test`. The script starts separate fictional and empty local journals, selects unused ports, tests in headless Chrome and cleans up. `READING_QA_PYTHON` or `READING_QA_CHROME` can override executable discovery.

Coverage can be reproduced using Coverage.py 7.17.3 in a temporary environment. Create a coverage configuration with `[run]`, `source = tracker` and `patch = subprocess`. Use it for `coverage run -m unittest discover -s tests -v`, `coverage combine` and `coverage report -m`.

The runtime reference is the maintained [Python 3.12 series](https://devguide.python.org/versions/). See the [Python license](https://docs.python.org/3.12/license.html), [SQLite public-domain terms](https://www.sqlite.org/copyright.html), and [sqlite3 API](https://docs.python.org/3.12/library/sqlite3.html). The browser-check tools are development-only. Playwright Core uses Apache-2.0, and axe packages use MPL-2.0, as declared in their installed package metadata.

The handbook currently pairs numbered cases with requirement IDs whose scenario names sometimes describe adjacent features. The traceability retains those pairings and lists direct verification separately. The handbook’s diagram on page 9 depicts a different application. The tracker schema is shown in the replacement [architecture diagram](diagrams/schema.svg).
