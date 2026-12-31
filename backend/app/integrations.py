"""Opt-in adapter for an explicitly authorized fixture feed."""

from __future__ import annotations

import os
from datetime import datetime, timezone

import httpx


class AuthorizedFeed:
    def __init__(self) -> None:
        self.url = os.getenv("AUTHORIZED_FEED_URL", "").strip()
        self.token = os.getenv("AUTHORIZED_FEED_TOKEN", "").strip()

    @property
    def configured(self) -> bool:
        return bool(self.url)

    async def fixtures(self) -> list[dict[str, object]]:
        if not self.configured:
            return []
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else {}
        async with httpx.AsyncClient(timeout=20, follow_redirects=False) as client:
            response = await client.get(self.url, headers=headers)
            response.raise_for_status()
            payload = response.json()
        items = payload.get("fixtures") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            raise ValueError("authorized feed must return an object with a fixtures array")
        clean = []
        for item in items:
            if not isinstance(item, dict):
                continue
            required = ("id", "league", "home_team", "away_team", "kickoff")
            if not all(item.get(key) for key in required):
                continue
            kickoff = datetime.fromisoformat(str(item["kickoff"]).replace("Z", "+00:00"))
            if kickoff.tzinfo is None:
                raise ValueError(f"kickoff must include timezone: {item['id']}")
            clean.append({
                "id": str(item["id"]),
                "league": str(item["league"]),
                "home_team": str(item["home_team"]),
                "away_team": str(item["away_team"]),
                "kickoff": kickoff.astimezone(timezone.utc),
                "source": "authorized_feed",
                "home_goals": item.get("home_goals"),
                "away_goals": item.get("away_goals"),
            })
        return clean
