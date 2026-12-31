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
| POST | `/api/fixtures/import` | Authenticated atomic CSV import; accepts up to 5 MB / 5,000 rows |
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

## Confirmed fixture CSV import

Use the header-only [`fixtures-template.csv`](fixtures-template.csv). Required columns are `fixture_id`, `league`, `home_team`, `away_team`, and `kickoff`; optional `home_goals` and `away_goals` must either both be blank or both contain non-negative scores. Kickoffs must include a timezone offset (for example `2030-04-15T20:30:00+01:00`). Every row is validated before any write; an invalid row rejects the entire file. IDs are the data provider's stable IDs when available, otherwise use unique IDs from the confirmed source. Re-importing an ID updates that fixture rather than creating a duplicate. Imported rows are labeled `confirmed_csv_import`, not SportyBet.

## Prediction interpretation

Scoreline probabilities are normalized over a 0–10 goal grid. The model calculates expected goals from same-league observed results with shrinkage toward that competition's averages; without results it uses clearly generic initialization values, not purported team performance. The Dixon–Coles low-score correction and ensemble weights are transparent implementation defaults, not fitted calibration parameters. Do not use the output as a guaranteed outcome.
