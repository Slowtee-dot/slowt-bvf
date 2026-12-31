from __future__ import annotations

import re
from datetime import datetime


def extract_fixture_candidates(text: str) -> list[dict[str, str]]:
    """Conservative text parser; OCR text is a candidate, never trusted fixture data."""
    results = []
    for line in (line.strip() for line in text.splitlines()):
        time_match = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", line)
        score_match = re.search(r"\b(\d{1,2})\s*[-:]\s*(\d{1,2})\b", line)
        clean_line = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", " ", line)
        if score_match:
            clean_line = clean_line.replace(score_match.group(0), " ")
        teams = re.split(r"\s+(?:vs?\.?|v)\s+", clean_line, flags=re.IGNORECASE)
        if time_match and len(teams) == 2:
            results.append({
                "raw_line": line,
                "home_team": teams[0].strip(" -:|"),
                "away_team": teams[1].strip(" -:|"),
                "time": time_match.group(0),
                "previous_score": score_match.group(0) if score_match else "",
                "date": datetime.now().date().isoformat(),
                "requires_user_confirmation": "true",
            })
    return results
