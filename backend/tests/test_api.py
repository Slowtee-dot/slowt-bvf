import os
import tempfile
from datetime import datetime, timedelta, timezone

_database = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = f"sqlite:///{_database.name}/api-test.db"
os.environ["JWT_SECRET"] = "test-secret-not-for-production"

from fastapi.testclient import TestClient

from app.main import app


def test_authenticated_fixture_prediction_history_and_ocr():
    with TestClient(app) as client:
        account = client.post("/api/auth/register", json={
            "email": "test@example.com", "password": "valid-password-123",
        })
        assert account.status_code == 201
        token = account.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        kickoff = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        fixture = client.post("/api/fixtures", headers=headers, json={
            "id": "test-fixture-1", "league": "Virtual Test League",
            "home_team": "Alpha", "away_team": "Beta", "kickoff": kickoff,
            "source": "manual",
        })
        assert fixture.status_code == 201
        assert fixture.json()["created"] is True
        upcoming = client.get("/api/matches/upcoming")
        assert upcoming.status_code == 200
        assert upcoming.json()[0]["kickoff_lagos"].endswith("+01:00")

        prediction = client.post("/api/predictions/generate", headers=headers,
                                 params={"fixture_id": "test-fixture-1"})
        assert prediction.status_code == 200
        markets = prediction.json()["probabilities"]
        assert markets["over_1_5"] + markets["under_1_5"] == 1
        assert len(markets["correct_score"]) == 5
        assert len(client.get("/api/predictions/history", headers=headers).json()) == 1

        extracted = client.post("/api/ocr/extract", json={"text": "Alpha vs Beta 20:30"})
        assert extracted.status_code == 200
        assert extracted.json()["requires_user_confirmation"] is True
        assert extracted.json()["candidates"][0]["home_team"] == "Alpha"


def test_feed_sync_reports_unavailable_without_provider_configuration():
    os.environ["AUTHORIZED_FEED_URL"] = ""
    with TestClient(app) as client:
        result = client.post("/api/data/synchronize")
        assert result.status_code == 200
        assert result.json()["status"] == "unavailable"
