# Mini Analytics Dashboard

Upload a CSV, get a dashboard. The app infers what each column actually is
(number, date, category, free text), loads the rows in the background, and then
serves filterable summary stats and charts — with every aggregate computed in
Postgres rather than in Python.

Built with Django 5, DRF, Celery, and Postgres JSONB. The front end is server-
rendered templates plus HTMX and Chart.js; there is no SPA.

## What it does

- Sign up / log in, upload a CSV, manage several datasets
- Ingestion runs as a Celery task; the page polls itself until it's ready and
  shows the parse error instead if the file was bad
- Column types are inferred from the data, not declared by the user
- Dashboard: row counts, per-column stats, a time series and a category
  breakdown, plus a date-range / category / measure filter bar that reloads the
  panel over HTMX without a full page refresh
- The same numbers are available as JSON from the REST API

## Running it

```bash
docker compose up --build
```

Then open http://localhost:8000 and create an account. `sample_data/web_traffic.csv`
(1,800 rows of made-up marketing data) is there to try it with.

Without Docker, you need Postgres and Redis reachable, then:

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/python manage.py migrate
.venv/bin/celery -A config worker --loglevel=info &
.venv/bin/python manage.py runserver
```

## Tests

```bash
.venv/bin/python -m pytest
```

44 tests covering type inference, the ingestion task (run eagerly via
`CELERY_TASK_ALWAYS_EAGER`), the aggregation math against a known fixture, the
API, and the HTMX views. Postgres has to be running — the JSONB queries are the
point, so there is no SQLite fallback.

## Architecture

```mermaid
flowchart LR
    B[Browser<br/>HTMX + Chart.js] -->|upload| W[Django]
    W -->|enqueue| R[(Redis)]
    R --> C[Celery worker]
    C -->|pandas parse<br/>bulk insert| P[(Postgres<br/>JSONB rows)]
    W -->|GROUP BY / aggregates| P
    B -->|filter change| W
```

| Module | Responsibility |
| --- | --- |
| `datasets/ingest.py` | CSV → schema + JSON-safe row dicts. No Django imports, so it's testable on its own. |
| `datasets/tasks.py` | The Celery task: parse, bulk insert, move the dataset's status along. |
| `datasets/query.py` | Filters and aggregations, expressed as ORM queries over the JSONB column. |
| `datasets/api.py` | DRF viewset — the JSON API. |
| `datasets/views.py` | The HTML pages and the HTMX partials. |

## API

All endpoints are session-authenticated and scoped to the logged-in user.

```
POST   /api/datasets/              multipart: file, name  → 201, ingestion queued
GET    /api/datasets/              list your datasets
GET    /api/datasets/{id}/         detail + inferred column schema
DELETE /api/datasets/{id}/         delete the dataset and its rows
GET    /api/datasets/{id}/summary/ per-column stats
GET    /api/datasets/{id}/rows/    filtered, paginated raw rows
GET    /api/datasets/{id}/charts/  the two chart series
```

Filter params, shared by `summary`, `rows`, and `charts`:

| Param | Meaning |
| --- | --- |
| `date_from`, `date_to` | Inclusive range on `date_column` (defaults to the first datetime column) |
| `category` | Exact match on `category_column` (defaults to the first categorical column) |
| `value_column` | Which numeric column the charts sum |
| `granularity` | `day` or `month` |
| `limit`, `offset` | `rows` only — max 500 per page |

```
$ curl -s "localhost:8000/api/datasets/1/summary/?date_from=2024-02-01&category=paid-search"
{"row_count": 87, "columns": [{"name": "revenue", "type": "numeric",
 "min": 0.0, "max": 806.47, "mean": 195.56, "filled": 87}, ...]}
```

## Why it's built this way

**One JSONB column instead of a table per dataset.** Uploaded CSVs have no
schema in common, so the alternatives were dynamic `CREATE TABLE` (a migration
and permissions problem) or a tall entity-attribute-value table (slow and
miserable to query). A `data` JSONB column with a GIN index keeps one migration,
one model, and still lets Postgres do the aggregating.

**Aggregates run in the database.** `datasets/query.py` builds ORM expressions —
`Cast(KeyTextTransform(col, "data"), FloatField())` and friends — so the
dashboard never loads rows into memory to add them up. Rendering the whole
dashboard for a 1,800-row dataset takes 11 queries, and that number doesn't grow
with the row count. Min/max/mean for every numeric column are collected in a
single `aggregate()` call rather than one query per column.

**Timestamps are stored as full ISO-8601 strings.** That makes the day and month
buckets a `substr(..., 1, 10)` / `substr(..., 1, 7)` on indexed text — no
timezone conversion in the query path, and range filters stay correct because
ISO-8601 sorts lexicographically.

**Types are inferred with a threshold, not all-or-nothing.** A column counts as
numeric if 90% of its non-empty values parse as numbers, so one stray `N/A`
doesn't demote a revenue column to text. The cells that don't parse become
`null`, which the aggregates skip.

**Ingestion never leaves a dataset stuck.** The task catches its own failures and
writes the reason onto `Dataset.error_message`, so the polling UI can show the
user what was wrong with their file.

**HTMX over a SPA.** The filter bar swaps one server-rendered partial into the
page. The chart data rides along in a `json_script` block, and a small listener
rebuilds the Chart.js instances after the swap. No build step, no API client, no
duplicated formatting logic.

## Not included

Multi-user collaboration, streaming sources, a custom chart builder, and OAuth
are all deliberately out of scope.
