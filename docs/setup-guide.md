# Setup guide

## Backend

Python 3.11+ is supported. Install dependencies from `backend/requirements.txt`, set a high-entropy `JWT_SECRET`, and run `python -m app` from `backend/`. SQLite is the local default. For PostgreSQL use `DATABASE_URL=postgresql+psycopg://user:password@host:5432/database`; provision the database first. SQLAlchemy creates missing tables at startup. `database/schema.sql` is the equivalent PostgreSQL schema.

The service listens on port 8000. `GET /health` checks readiness. Do not expose the development SQLite database or use the development JWT fallback in production. Put the service behind HTTPS and configure secrets in the deployment environment.

## Android

Open `android/` in Android Studio (JDK 17; Android SDK 35). Set `API_BASE_URL` in `android/local.properties`, e.g. `API_BASE_URL=https://api.example.invalid`. For the emulator, `http://10.0.2.2:8000` reaches the host computer. Install the debug variant from Android Studio.

Register or sign in from Settings. Then import screenshot candidates or add fixture details manually, confirm the date/time including its UTC offset, save, and request a prediction from Upcoming. Gallery text recognition runs on-device; camera capture is also supported. Store a production API URL with HTTPS.

## Authorized provider feed

Only configure a documented feed for which you have access rights. Set `AUTHORIZED_FEED_URL` and, if required, `AUTHORIZED_FEED_TOKEN`; the adapter uses one bounded HTTP GET per synchronization, sends bearer auth only when configured, does not follow redirects, and times out after 20 seconds. Provider limits and terms take precedence. No SportyBet access or data is bundled.

## GitHub APK signing

Create a dedicated Android release keystore outside the repository. Base64-encode its keystore file and add it as `ANDROID_KEYSTORE_BASE64`; add the keystore password, key alias, and key password as the other `ANDROID_*` Actions secrets. Never commit keystores or credentials. Push a version tag such as `v1.0.0` to trigger signed APK publication. Without these secrets, CI still emits debug and unsigned release build artifacts but does not publish an installable release asset.

Deploy the backend over HTTPS and configure the GitHub Actions repository variable `PRODUCTION_API_URL` to its base URL (for example `https://api.example.com`). Tagged release builds fail closed if this variable is missing or not HTTPS. Keep fixture-source credentials on the backend, not in the Android app.

## Render test deployment

The root `render.yaml` is a no-cost test blueprint for the API and PostgreSQL. Connect the repository to Render and deploy the blueprint, then confirm the service health check at `/health`. Free instances can sleep, have limited resources, and the free database is temporary; this setup is not production-grade and can lose data when the free database expires. Do not put real user data into it. For production, select paid persistent database/service plans, back up the database, set `PRODUCTION_API_URL` to the resulting HTTPS URL, and set authorized feed credentials only if you have a provider agreement.

## Import confirmed fixtures

Use the header-only `docs/fixtures-template.csv`, fill it with confirmed source data, and select it from the app's Upload screen after signing in. The import validates the entire file before writing, rejects invalid rows atomically, and records the source as `confirmed_csv_import`. Do not fill the template with guessed fixtures or results.
