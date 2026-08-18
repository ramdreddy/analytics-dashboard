"""CSV parsing and column type inference.

Everything here works on plain dataframes/dicts so it can be tested without a
database or a Celery worker.
"""

import math
import re

import pandas as pd

NUMERIC = "numeric"
DATETIME = "datetime"
CATEGORICAL = "categorical"
TEXT = "text"

# A column has to be overwhelmingly parseable as a type before we claim it is
# that type — one stray "N/A" shouldn't demote a revenue column to text.
PARSE_THRESHOLD = 0.9
MAX_CATEGORY_CARDINALITY = 50


class IngestError(Exception):
    pass


def read_csv(fileobj, max_rows):
    """Read an uploaded file into a dataframe of strings."""
    try:
        frame = pd.read_csv(
            fileobj,
            dtype=str,
            nrows=max_rows + 1,
            skip_blank_lines=True,
        )
    except pd.errors.EmptyDataError as exc:
        raise IngestError("The file is empty.") from exc
    except UnicodeDecodeError as exc:
        raise IngestError("The file is not valid UTF-8 text.") from exc
    except pd.errors.ParserError as exc:
        raise IngestError(f"Could not parse the CSV: {exc}") from exc

    if len(frame) > max_rows:
        raise IngestError(f"Too many rows — the limit is {max_rows:,}.")
    if frame.empty:
        raise IngestError("The file has a header but no data rows.")

    frame.columns = _clean_headers(frame.columns)
    return frame


def _clean_headers(columns):
    seen = {}
    cleaned = []
    for position, raw in enumerate(columns):
        name = re.sub(r"\s+", " ", str(raw)).strip()
        if not name or name.lower().startswith("unnamed:"):
            name = f"column_{position + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        cleaned.append(name)
    return cleaned


def _as_numeric(series):
    return pd.to_numeric(series, errors="coerce")


def _as_datetime(series):
    try:
        return pd.to_datetime(series, errors="coerce", format="mixed")
    except ValueError:
        return pd.to_datetime(series, errors="coerce")


def _hit_rate(parsed, filled_count):
    if not filled_count:
        return 0.0
    return int(parsed.notna().sum()) / filled_count


def infer_column_type(series):
    filled = series.dropna()
    filled = filled[filled.str.strip() != ""]
    if filled.empty:
        return TEXT

    if _hit_rate(_as_numeric(filled), len(filled)) >= PARSE_THRESHOLD:
        return NUMERIC

    # Only worth trying dates on columns that aren't already numbers, otherwise
    # things like "20240101" or a plain year get swallowed as timestamps.
    if _hit_rate(_as_datetime(filled), len(filled)) >= PARSE_THRESHOLD:
        return DATETIME

    distinct = filled.nunique()
    if distinct <= MAX_CATEGORY_CARDINALITY and distinct < len(filled):
        return CATEGORICAL
    return TEXT


def build_schema(frame):
    return [
        {"name": name, "type": infer_column_type(frame[name])}
        for name in frame.columns
    ]


def normalize(frame, schema):
    """Convert every column to the JSON representation we store in the DB.

    Numeric columns become JSON numbers, datetimes become full ISO-8601
    strings, everything else becomes a string. Unparseable cells become null.
    """
    out = pd.DataFrame(index=frame.index)
    for column in schema:
        name, column_type = column["name"], column["type"]
        if column_type == NUMERIC:
            out[name] = _as_numeric(frame[name])
        elif column_type == DATETIME:
            out[name] = _as_datetime(frame[name]).dt.strftime("%Y-%m-%dT%H:%M:%S")
        else:
            out[name] = [
                None if pd.isna(v) else (str(v).strip() or None)
                for v in frame[name]
            ]
    return out


def to_records(normalized):
    """Yield JSON-safe dicts, one per row."""
    for record in normalized.to_dict(orient="records"):
        yield {key: _json_safe(value) for key, value in record.items()}


def _json_safe(value):
    if value is None or value is pd.NaT:
        return None
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return int(value) if value.is_integer() else value
    if isinstance(value, str):
        return value or None
    if pd.isna(value):
        return None
    return value


def parse(fileobj, max_rows):
    """Full pipeline: raw file in, (schema, row dicts) out."""
    frame = read_csv(fileobj, max_rows)
    schema = build_schema(frame)
    return schema, list(to_records(normalize(frame, schema)))
