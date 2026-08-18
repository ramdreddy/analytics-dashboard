import io

import pytest

from datasets import ingest


def parse(text, max_rows=100):
    return ingest.parse(io.StringIO(text), max_rows)


def test_infers_the_four_column_types():
    schema, _ = parse(
        "when,category,amount,memo\n"
        "2024-01-01,a,1.5,note one\n"
        "2024-01-02,b,2.5,note two\n"
        "2024-01-03,a,3.5,note three\n"
        "2024-01-04,b,4.5,note four\n"
    )
    assert {c["name"]: c["type"] for c in schema} == {
        "when": ingest.DATETIME,
        "category": ingest.CATEGORICAL,
        "amount": ingest.NUMERIC,
        "memo": ingest.TEXT,
    }


def test_a_few_bad_cells_do_not_change_the_column_type():
    rows = "\n".join(f"{n}" for n in range(20))
    schema, records = parse(f"amount\n{rows}\nnot-a-number\n")
    assert schema[0]["type"] == ingest.NUMERIC
    assert records[-1]["amount"] is None


def test_mostly_garbage_column_falls_back_to_text():
    schema, _ = parse("amount\n1\nx\ny\nz\n")
    assert schema[0]["type"] == ingest.TEXT


def test_numeric_values_land_as_json_numbers():
    _, records = parse("amount,label\n3,a\n4.5,b\n,c\n")
    assert [r["amount"] for r in records] == [3, 4.5, None]


def test_datetimes_are_normalised_to_full_iso():
    _, records = parse("when\n2024-03-05\n2024-03-06 14:30:00\n")
    assert [r["when"] for r in records] == [
        "2024-03-05T00:00:00",
        "2024-03-06T14:30:00",
    ]


def test_blank_and_duplicate_headers_get_usable_names():
    schema, records = parse("a,,b\n1,2,3\n")
    names = [c["name"] for c in schema]
    assert names[1] == "column_2"
    assert len(set(names)) == 3
    assert set(records[0]) == set(names)


def test_empty_file_is_rejected():
    with pytest.raises(ingest.IngestError):
        parse("")


def test_header_without_rows_is_rejected():
    with pytest.raises(ingest.IngestError, match="no data rows"):
        parse("a,b\n")


def test_row_limit_is_enforced():
    body = "amount\n" + "\n".join(str(n) for n in range(10)) + "\n"
    with pytest.raises(ingest.IngestError, match="Too many rows"):
        parse(body, max_rows=5)
