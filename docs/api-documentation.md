# API documentation

Base URL defaults to `http://localhost:8000`. Interactive OpenAPI docs are served at `/docs`.

## Authentication

`POST /api/auth/register` and `POST /api/auth/login` accept JSON `{ "email": "...", "password": "at-least-10-characters" }` and return a one-day bearer token. Use `Authorization: Bearer <access_token>` for protected operations. Configure `JWT_SECRET` before deployment.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| GET | `/api/fixtures`, `/api/matches/upcoming` | Upcoming fixtures; includes original source, UTC kickoff, Lagos kickoff, and update time |
| GET | `/api/leagues` | Known leagues |
| POST | `/api/fixtures` | Authenticated manual/confirmed import; requires ID, league, teams, timezone-aware kickoff |
| POST | `/api/screenshot/upload` | Authenticated JPEG/PNG/WebP upload, max 10 MB; stores digest and metadata |
| POST | `/api/ocr/extract` | Parse editable text produced by client OCR into untrusted candidate lines |
| POST | `/api/predictions/generate?fixture_id=...` | Authenticated Poisson/Dixon–Coles ensemble result; stores prediction |
| GET | `/api/predictions/history` | Authenticated prediction history and settled results |
| GET | `/api/predictions/performance` | Authenticated Brier score and log loss for settled home-win probabilities |
| GET | `/api/model/metrics` | Available historical result count |
| GET | `/api/data/sync-status` | Provider configuration and latest synchronization timestamps |
| POST | `/api/data/synchronize` | One authorized feed synchronization |

## Authorized feed contract

The configured endpoint must be authorized and return JSON shaped like:

```json
{
  "fixtures": [{
    "id": "provider-unique-id",
    "league": "Competition name",
    "home_team": "Home",
    "away_team": "Away",
    "kickoff": "2026-04-15T19:30:00Z",
    "home_goals": null,
    "away_goals": null
  }]
}
```

Kickoff timestamps must include an explicit offset. Stable provider IDs prevent duplicate fixtures. Results are optional non-negative scores. The adapter never assumes this is SportyBet's schema and no endpoint is preconfigured.

## Prediction interpretation

Scoreline probabilities are normalized over a 0–10 goal grid. The model calculates expected goals from same-league observed results with shrinkage toward that competition's averages; without results it uses clearly generic initialization values, not purported team performance. The Dixon–Coles low-score correction and ensemble weights are transparent implementation defaults, not fitted calibration parameters. Do not use the output as a guaranteed outcome.
