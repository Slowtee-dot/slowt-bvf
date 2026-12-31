from __future__ import annotations

import csv
import io


MAX_IMPORT_ROWS = 5_000
MAX_IMPORT_BYTES = 5_000_000
REQUIRED_COLUMNS = {"fixture_id", "league", "home_team", "away_team", "kickoff"}
OPTIONAL_COLUMNS = {"home_goals", "away_goals"}


def parse_fixture_csv(content: bytes) -> list[tuple[int, dict[str, str | None]]]:
    if not content:
        raise ValueError("CSV file is empty")
    if len(content) > MAX_IMPORT_BYTES:
        raise ValueError("CSV file exceeds 5 MB")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV file must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text, newline=""))
    fieldnames = [header.strip() for header in (reader.fieldnames or []) if header]
    if len(fieldnames) != len(set(fieldnames)):
        raise ValueError("CSV contains duplicate column names")
    headers = set(fieldnames)
    missing = REQUIRED_COLUMNS - headers
    unknown = headers - REQUIRED_COLUMNS - OPTIONAL_COLUMNS
    if missing:
        raise ValueError(f"Missing required columns: {', '.join(sorted(missing))}")
    if unknown:
        raise ValueError(f"Unknown columns: {', '.join(sorted(unknown))}")

    output = []
    for line, raw in enumerate(reader, start=2):
        if line > MAX_IMPORT_ROWS + 1:
            raise ValueError(f"CSV has more than {MAX_IMPORT_ROWS} data rows")
        if None in raw:
            raise ValueError(f"Row {line} has more values than the header")
        if not raw or not any((value or "").strip() for value in raw.values()):
            continue
        row = {(key or "").strip(): (value or "").strip() for key, value in raw.items()}
        output.append((line, {
            "id": row.get("fixture_id", ""),
            "league": row.get("league", ""),
            "home_team": row.get("home_team", ""),
            "away_team": row.get("away_team", ""),
            "kickoff": row.get("kickoff", ""),
            "source": "confirmed_csv_import",
            "home_goals": row.get("home_goals") or None,
            "away_goals": row.get("away_goals") or None,
        }))
    if not output:
        raise ValueError("CSV contains no fixture rows")
    return output
