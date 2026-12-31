# Testing

Backend unit tests:

```sh
cd backend
pip install -r requirements.txt
python -m pytest -q
```

The tests cover Poisson normalization, complementary markets, ensemble calculations, and score-metric input validation. GitHub Actions runs backend tests on pushes and pull requests.

For an API smoke test, start the backend with a temporary SQLite `DATABASE_URL`, register a user, post a timezone-aware fixture, generate its prediction, and inspect its Lagos kickoff and history. Android debug APK compilation runs in the Android workflow. Physical-device checks should cover network reachability, gallery/camera OCR, authentication, offline errors, and APK installation; CI cannot assert camera hardware behavior.

Never use synthetic generated fixtures or results when checking provider quality: only manually confirmed or legitimately feed-sourced data should enter production.
