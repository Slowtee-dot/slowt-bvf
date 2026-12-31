CREATE TABLE users (
  id BIGSERIAL PRIMARY KEY,
  email VARCHAR(254) NOT NULL UNIQUE,
  password_hash VARCHAR(256) NOT NULL
);
CREATE TABLE leagues (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(160) NOT NULL UNIQUE,
  source VARCHAR(100) NOT NULL DEFAULT 'manual'
);
CREATE TABLE teams (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(160) NOT NULL UNIQUE,
  source VARCHAR(100) NOT NULL DEFAULT 'manual'
);
CREATE TABLE data_sources (
  id BIGSERIAL PRIMARY KEY,
  name VARCHAR(100) NOT NULL UNIQUE,
  last_synced_at TIMESTAMPTZ,
  status VARCHAR(40) NOT NULL DEFAULT 'not_configured',
  details TEXT NOT NULL DEFAULT ''
);
CREATE TABLE fixtures (
  id VARCHAR(160) PRIMARY KEY,
  league_id BIGINT NOT NULL REFERENCES leagues(id),
  home_team VARCHAR(160) NOT NULL,
  away_team VARCHAR(160) NOT NULL,
  kickoff TIMESTAMPTZ NOT NULL,
  source VARCHAR(100) NOT NULL,
  source_updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  home_goals INTEGER,
  away_goals INTEGER
);
CREATE INDEX fixtures_kickoff_idx ON fixtures(kickoff);
CREATE INDEX fixtures_league_idx ON fixtures(league_id);
CREATE TABLE historical_results (
  id BIGSERIAL PRIMARY KEY,
  fixture_id VARCHAR(160) NOT NULL UNIQUE REFERENCES fixtures(id),
  home_team VARCHAR(160) NOT NULL,
  away_team VARCHAR(160) NOT NULL,
  home_goals INTEGER NOT NULL,
  away_goals INTEGER NOT NULL,
  played_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX historical_results_played_at_idx ON historical_results(played_at);
CREATE TABLE predictions (
  id BIGSERIAL PRIMARY KEY,
  user_id BIGINT REFERENCES users(id),
  fixture_id VARCHAR(160) NOT NULL REFERENCES fixtures(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  expected_home DOUBLE PRECISION NOT NULL,
  expected_away DOUBLE PRECISION NOT NULL,
  probabilities TEXT NOT NULL,
  actual_home INTEGER,
  actual_away INTEGER
);
CREATE INDEX predictions_user_idx ON predictions(user_id);
CREATE INDEX predictions_fixture_idx ON predictions(fixture_id);
CREATE TABLE prediction_markets (
  id BIGSERIAL PRIMARY KEY,
  prediction_id BIGINT NOT NULL REFERENCES predictions(id),
  market VARCHAR(80) NOT NULL,
  probability DOUBLE PRECISION NOT NULL,
  UNIQUE (prediction_id, market)
);
CREATE TABLE ocr_uploads (
  id BIGSERIAL PRIMARY KEY,
  filename VARCHAR(255) NOT NULL,
  content_type VARCHAR(100) NOT NULL,
  uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  sha256 VARCHAR(64) NOT NULL,
  extracted_text TEXT
);
CREATE INDEX ocr_uploads_sha_idx ON ocr_uploads(sha256);
CREATE TABLE sync_logs (
  id BIGSERIAL PRIMARY KEY,
  source VARCHAR(100) NOT NULL,
  started_at TIMESTAMPTZ NOT NULL,
  finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  status VARCHAR(40) NOT NULL,
  message TEXT NOT NULL
);
CREATE TABLE model_performance (
  id BIGSERIAL PRIMARY KEY,
  model VARCHAR(100) NOT NULL,
  evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  sample_count INTEGER NOT NULL,
  brier DOUBLE PRECISION NOT NULL,
  cross_entropy DOUBLE PRECISION NOT NULL
);
