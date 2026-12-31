# SLOWT-BVF

Slowt Virtual Betting Football Predictor is an Android client and FastAPI backend for managing virtual-football fixtures and displaying statistical score probabilities. It uses Poisson and Dixon–Coles score distributions with a configurable weighted ensemble. Predictions are estimates, not betting advice or guaranteed outcomes.

**No official SportyBet virtual-football API/feed was verified for this project.** The app does not scrape SportyBet or invent fixtures. An authorized feed can be configured explicitly; without one, fixtures can be entered manually or extracted as editable candidates from user screenshots. Every fixture carries a source and update timestamp.

## Project

- `android/` — Kotlin, Jetpack Compose, ML Kit on-device text recognition, WorkManager.
- `backend/` — FastAPI, PostgreSQL/SQLite persistence, authentication, authorized-feed adapter, prediction engine and OCR candidate parsing.
- `database/schema.sql` — PostgreSQL schema.
- `.github/workflows/` — backend checks and Android APK builds/releases.
- `docs/` — setup, API contract, and test guidance.

## Run locally

See [setup guide](docs/setup-guide.md) and [installation instructions](docs/installation.md). The backend starts with SQLite by default:

```sh
cd backend
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
JWT_SECRET='use-a-long-random-secret' python -m app
```

Android emulator default API address is `http://10.0.2.2:8000`; configure `API_BASE_URL` in `android/local.properties` for another host. Create an account in Settings to save confirmed fixtures, request predictions, and view personal history.

`render.yaml` is an optional **test-only** Render blueprint. Free resources are temporary and not suitable for production data.

## Data sourcing

Set `AUTHORIZED_FEED_URL` only to a data source you are authorized to access, with optional `AUTHORIZED_FEED_TOKEN`. The expected response shape and restrictions are in [API documentation](docs/api-documentation.md). If no feed is configured, synchronization reports `not_configured` and makes no external request. The Android worker and backend scheduler retry only the configured endpoint at a minimum 15-minute interval.

Gallery screenshots are OCR-processed on-device by ML Kit. The upload endpoint stores an authenticated image hash and metadata; extracted text is user-correctable, and fixture candidates require review before manual save. OCR is not treated as authoritative data.

Confirmed fixtures can also be imported from CSV using the header-only [fixture template](docs/fixtures-template.csv); no fixture rows are prefilled or fabricated.

## Releases

The Android workflow builds debug APKs on pushes and pull requests. A signed release is published only on a version tag and only when signing secrets and an HTTPS backend URL are configured. Set `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, and `ANDROID_KEY_PASSWORD` as repository Actions secrets, and `PRODUCTION_API_URL` as a repository variable. See [installation](docs/installation.md).

**Installable test APK:** [Download slowt-bvf-debug.apk](https://github.com/Slowtee-dot/slowt-bvf/releases/download/v0.2.0-debug/slowt-bvf-debug.apk). This is signed with the CI debug key and is not a production release; configure a reachable backend in Settings.

**Production APK:** [Download slowt-bvf-release.apk](https://github.com/Slowtee-dot/slowt-bvf/releases/latest/download/slowt-bvf-release.apk) after configuring signing secrets and publishing a successful signed version tag.

## License

MIT; see [LICENSE](LICENSE).
