"""Conservative structure checks for declared synthetic rehearsal content."""

import csv
import re
from collections.abc import Iterator
from typing import Literal

Screening = Literal["eligible", "ambiguous", "patient_rows"]
ROW_ID = re.compile(
    r"(?:(?:patient|participant|subject|case|study|person|individual|record)"
    r"(?: (?:id|identifier|number|code|key))?|mrn|medical record(?: number)?|"
    r"dob|date of birth|nhs number|ssn)"
)
DICTIONARY_FIELDS = {
    "field",
    "field name",
    "variable",
    "variable name",
    "column",
    "column name",
    "description",
    "definition",
    "data type",
    "type",
    "units",
    "allowed values",
    "coding",
    "format",
    "missing values",
    "label",
    "values",
}
AGGREGATE_FIELDS = {
    "group",
    "subgroup",
    "cohort",
    "arm",
    "category",
    "outcome",
    "metric",
    "statistic",
    "measure",
    "timepoint",
    "period",
    "count",
    "n",
    "total",
    "sample size",
    "mean",
    "median",
    "sd",
    "standard deviation",
    "se",
    "standard error",
    "iqr",
    "min",
    "max",
    "min max",
    "percent",
    "percentage",
    "rate",
    "estimate",
    "ci",
    "confidence interval",
    "lower ci",
    "upper ci",
    "p value",
    "value",
}
AGGREGATE_MEASURES = {
    "count",
    "total",
    "sample size",
    "n",
    "mean",
    "median",
    "sd",
    "iqr",
    "percent",
    "percentage",
    "rate",
    "estimate",
    "value",
}
PATIENT_KEY_VALUE = re.compile(
    r"(?im)\b(?:patient|participant|subject|case|record|study)[ _-]*"
    r"(?:id|identifier|number|code)\s*[:=]\s*['\"]?[a-z]*[-_]?\d+\b"
)
INLINE_ROWS = re.compile(
    r"\b(?:data[.]frame|data[.]table|tibble|tribble|read[.]table)"
    r"\s*\([^\n]*\bc\s*\(",
    re.IGNORECASE,
)


def normalized(column: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", column.lower()).strip()


def cells(line: str) -> tuple[str, list[str]] | None:
    line = line.strip()
    if len(line) > 64_000:
        return None
    if "|" in line:
        parts = line.strip("|").split("|")
        separator = "|"
    elif "\t" in line:
        parts = line.split("\t")
        separator = "\t"
    elif "," in line or ";" in line:
        separator = "," if "," in line else ";"
        parts = next(csv.reader([line], delimiter=separator))
    else:
        separator = "layout"
        parts = re.split(r" {2,}", line)
    if len(parts) < 2:
        return None
    return separator, [part.strip() for part in parts]


def tables(text: str) -> Iterator[list[list[str]]]:
    table: list[list[str]] = []
    last_shape: tuple[str, int] | None = None
    for line in text.splitlines():
        row = cells(line)
        shape = (row[0], len(row[1])) if row else None
        if shape != last_shape and table:
            yield table
            table = []
        if row is not None:
            _, parts = row
            if not all(re.fullmatch(r":?-{2,}:?", part) for part in parts):
                table.append(parts)
        last_shape = shape
    if table:
        yield table


def screen_material_text(text: str, kind: str) -> Screening:
    if PATIENT_KEY_VALUE.search(text):
        return "patient_rows"
    ambiguous = any(len(line) > 64_000 for line in text.splitlines())
    ambiguous |= kind == "code" and bool(INLINE_ROWS.search(text))
    for table in tables(text):
        header = {normalized(item) for item in table[0]}
        if len(table) > 1 and any(ROW_ID.fullmatch(item) for item in header):
            return "patient_rows"
        if len(table) == 1:
            # A prose sentence or an R expression may contain punctuation.
            continue
        dictionary = kind == "dictionary" and header <= DICTIONARY_FIELDS
        aggregate = (
            kind == "aggregate"
            and header <= AGGREGATE_FIELDS
            and not header.isdisjoint(AGGREGATE_MEASURES)
        )
        ambiguous |= not (dictionary or aggregate)
    return "ambiguous" if ambiguous else "eligible"
