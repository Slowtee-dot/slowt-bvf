from __future__ import annotations

import hashlib
import json
import logging
import os
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
import httpx
from pydantic import BaseModel, EmailStr, Field, ValidationError, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import create_token, hash_password, require_user, verify_password
from .database import (DataSource, Fixture, HistoricalResult, League, ModelPerformance,
                       Prediction, PredictionMarket, SessionLocal, SyncLog, Team, Upload,
                       User, get_db, init_db)
from .integrations import AuthorizedFeed
from .fixture_import import parse_fixture_csv
from .ocr import extract_fixture_candidates
from .predictions import brier_score, ensemble_probabilities, expected_goals, log_loss, market_probabilities

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("slowt_bvf")
feed = AuthorizedFeed()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    task = asyncio.create_task(_scheduled_sync())
    yield
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


async def _scheduled_sync() -> None:
    interval = max(900, int(os.getenv("SYNC_INTERVAL_SECONDS", "900")))
    while True:
        await asyncio.sleep(interval)
        db = SessionLocal()
        try:
            await synchronize(db)
        except Exception:
            logger.exception("Scheduled synchronization failed")
        finally:
            db.close()


app = FastAPI(title="SLOWT-BVF API", version="0.1.0", lifespan=lifespan)


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class FixtureInput(BaseModel):
    id: str = Field(min_length=1, max_length=160)
    league: str = Field(min_length=1, max_length=160)
    home_team: str = Field(min_length=1, max_length=160)
    away_team: str = Field(min_length=1, max_length=160)
    kickoff: datetime
    source: str = Field(default="manual", min_length=1, max_length=100)
    home_goals: int | None = Field(default=None, ge=0, le=50)
    away_goals: int | None = Field(default=None, ge=0, le=50)

    @field_validator("kickoff")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("kickoff must include a timezone")
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def require_complete_result(self):
        if (self.home_goals is None) != (self.away_goals is None):
            raise ValueError("home_goals and away_goals must both be provided or both be empty")
        return self


class ExtractText(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


def _fixture_dict(fixture: Fixture, league: str) -> dict[str, object]:
    kickoff = fixture.kickoff
    if kickoff.tzinfo is None:
        kickoff = kickoff.replace(tzinfo=timezone.utc)
    updated = fixture.source_updated_at
    if updated.tzinfo is None:
        updated = updated.replace(tzinfo=timezone.utc)
    return {
        "id": fixture.id, "league": league, "home_team": fixture.home_team,
        "away_team": fixture.away_team, "kickoff": kickoff.astimezone(timezone.utc).isoformat(),
        "kickoff_lagos": kickoff.astimezone(ZoneInfo("Africa/Lagos")).isoformat(),
        "source": fixture.source, "source_updated_at": updated.isoformat(),
        "result": None if fixture.home_goals is None else {
            "home": fixture.home_goals, "away": fixture.away_goals,
        },
    }


def _store_fixture(db: Session, item: dict[str, object]) -> bool:
    league = db.scalar(select(League).where(League.name == item["league"]))
    if not league:
        league = League(name=str(item["league"]), source=str(item["source"]))
        db.add(league)
        db.flush()
    for team_name in (str(item["home_team"]), str(item["away_team"])):
        if not db.scalar(select(Team).where(Team.name == team_name)):
            db.add(Team(name=team_name, source=str(item["source"])))
    source = db.scalar(select(DataSource).where(DataSource.name == str(item["source"])))
    if source is None:
        source = DataSource(name=str(item["source"]))
        db.add(source)
        db.flush()
    source.status = "active"
    source.last_synced_at = datetime.now(timezone.utc)
    existing = db.get(Fixture, str(item["id"]))
    is_new = existing is None
    if existing is None:
        existing = Fixture(id=str(item["id"]), league_id=league.id,
                           home_team=str(item["home_team"]), away_team=str(item["away_team"]),
                           kickoff=item["kickoff"], source=str(item["source"]))
        db.add(existing)
    else:
        existing.league_id = league.id
        existing.home_team = str(item["home_team"])
        existing.away_team = str(item["away_team"])
        existing.kickoff = item["kickoff"]
        existing.source = str(item["source"])
        existing.source_updated_at = datetime.now(timezone.utc)
    hg, ag = item.get("home_goals"), item.get("away_goals")
    if hg is not None and ag is not None:
        existing.home_goals, existing.away_goals = int(hg), int(ag)
        result = db.scalar(select(HistoricalResult).where(HistoricalResult.fixture_id == existing.id))
        if result is None:
            db.add(HistoricalResult(fixture_id=existing.id, home_team=existing.home_team,
                                    away_team=existing.away_team, home_goals=int(hg),
                                    away_goals=int(ag), played_at=existing.kickoff))
        else:
            result.home_goals, result.away_goals = int(hg), int(ag)
        for prediction in db.scalars(select(Prediction).where(Prediction.fixture_id == existing.id)):
            prediction.actual_home, prediction.actual_away = int(hg), int(ag)
    return is_new


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/register", status_code=201)
def register(body: Credentials, db: Session = Depends(get_db)):
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    db.commit()
    return {"access_token": create_token(user.id), "token_type": "bearer"}


@app.post("/api/auth/login")
def login(body: Credentials, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    return {"access_token": create_token(user.id), "token_type": "bearer"}


@app.get("/api/fixtures")
@app.get("/api/matches/upcoming")
def fixtures(db: Session = Depends(get_db)):
    rows = db.execute(select(Fixture, League.name).join(League).where(
        Fixture.kickoff >= datetime.now(timezone.utc)
    ).order_by(Fixture.kickoff)).all()
    return [_fixture_dict(f, league) for f, league in rows]


@app.get("/api/leagues")
def leagues(db: Session = Depends(get_db)):
    return [{"id": league.id, "name": league.name, "source": league.source}
            for league in db.scalars(select(League).order_by(League.name))]


@app.post("/api/fixtures", status_code=201)
def add_fixture(body: FixtureInput, db: Session = Depends(get_db),
                user_id: int = Depends(require_user)):
    item = body.model_dump()
    added = _store_fixture(db, item)
    db.commit()
    return {"id": body.id, "created": added}


@app.post("/api/fixtures/import")
async def import_fixtures(file: UploadFile = File(...), db: Session = Depends(get_db),
                         user_id: int = Depends(require_user)):
    try:
        content = await file.read(5_000_001)
        rows = parse_fixture_csv(content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    validated = []
    errors = []
    seen_ids = set()
    for line, row in rows:
        try:
            fixture = FixtureInput.model_validate(row)
            if fixture.id in seen_ids:
                errors.append({"line": line, "error": f"duplicate fixture_id in file: {fixture.id}"})
            else:
                seen_ids.add(fixture.id)
                validated.append(fixture.model_dump())
        except ValidationError as exc:
            errors.append({"line": line, "errors": [
                {"field": ".".join(str(part) for part in item["loc"]), "message": item["msg"]}
                for item in exc.errors(include_url=False)
            ]})
    if errors:
        raise HTTPException(status_code=422, detail={"invalid_rows": errors})

    created = updated = 0
    try:
        for item in validated:
            if _store_fixture(db, item):
                created += 1
            else:
                updated += 1
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.exception("Fixture CSV import failed")
        raise HTTPException(status_code=409, detail="Fixture import was rolled back") from exc
    return {"rows_imported": len(validated), "fixtures_created": created,
            "fixtures_updated": updated, "source": "confirmed_csv_import"}


@app.post("/api/predictions/generate")
def generate_prediction(fixture_id: str, db: Session = Depends(get_db),
                        user_id: int = Depends(require_user)):
    fixture = db.get(Fixture, fixture_id)
    if not fixture:
        raise HTTPException(status_code=404, detail="Fixture not found")
    history = db.scalars(select(HistoricalResult).join(
        Fixture, HistoricalResult.fixture_id == Fixture.id
    ).where(
        Fixture.league_id == fixture.league_id,
        (HistoricalResult.home_team == fixture.home_team)
        | (HistoricalResult.away_team == fixture.away_team)
    ).order_by(HistoricalResult.played_at.desc()).limit(100)).all()
    historical = [{
        "home_team": r.home_team, "away_team": r.away_team,
        "home_goals": r.home_goals, "away_goals": r.away_goals,
    } for r in history]
    home_lam, away_lam = expected_goals(fixture.home_team, fixture.away_team, historical)
    poisson = market_probabilities(home_lam, away_lam, rho=0.0)
    dc = market_probabilities(home_lam, away_lam, rho=-0.05)
    probabilities = ensemble_probabilities(poisson, dc)
    prediction = Prediction(user_id=user_id, fixture_id=fixture.id, expected_home=home_lam,
                            expected_away=away_lam, probabilities=json.dumps(probabilities))
    db.add(prediction)
    db.commit()
    for market, probability in probabilities.items():
        if isinstance(probability, (int, float)):
            db.add(PredictionMarket(prediction_id=prediction.id, market=market,
                                    probability=float(probability)))
    db.commit()
    return {"prediction_id": prediction.id, "fixture_id": fixture.id,
            "expected_goals": {"home": home_lam, "away": away_lam},
            "probabilities": probabilities, "model": "poisson+dixon_coles_ensemble",
            "history_matches": len(historical), "data_source": fixture.source,
            "note": "Statistical estimates only; no outcome is guaranteed."}


@app.get("/api/predictions/history")
def prediction_history(db: Session = Depends(get_db), user_id: int = Depends(require_user)):
    rows = db.execute(select(Prediction, Fixture, League.name)
                      .join(Fixture, Prediction.fixture_id == Fixture.id)
                      .join(League, Fixture.league_id == League.id)
                      .where(Prediction.user_id == user_id)
                      .order_by(Prediction.created_at.desc())).all()
    return [{
        "id": p.id, "fixture_id": f.id, "league": league, "home_team": f.home_team,
        "away_team": f.away_team, "kickoff": f.kickoff.isoformat(),
        "predicted_at": p.created_at.isoformat(), "expected_goals": [p.expected_home, p.expected_away],
        "probabilities": json.loads(p.probabilities),
        "actual_result": None if p.actual_home is None else [p.actual_home, p.actual_away],
    } for p, f, league in rows]


@app.get("/api/predictions/performance")
def performance(db: Session = Depends(get_db), user_id: int = Depends(require_user)):
    rows = db.scalars(select(Prediction).where(Prediction.user_id == user_id,
                                               Prediction.actual_home.is_not(None))).all()
    if not rows:
        return {"evaluated_predictions": 0, "brier_score": None, "log_loss": None}
    preds, actuals = [], []
    for row in rows:
        outcome = json.loads(row.probabilities)
        actual = 1 if row.actual_home > row.actual_away else 0
        preds.append(float(outcome["home_win"]))
        actuals.append(actual)
    brier, entropy = brier_score(preds, actuals), log_loss(preds, actuals)
    db.add(ModelPerformance(model="poisson+dixon_coles_ensemble", sample_count=len(rows),
                            brier=brier, cross_entropy=entropy))
    db.commit()
    return {"evaluated_predictions": len(rows), "home_win_brier_score": brier,
            "home_win_log_loss": entropy}


@app.post("/api/screenshot/upload", status_code=201)
async def screenshot_upload(file: UploadFile = File(...), db: Session = Depends(get_db),
                            user_id: int = Depends(require_user)):
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="Upload a JPEG, PNG, or WebP image")
    content = await file.read(10_000_001)
    if len(content) > 10_000_000:
        raise HTTPException(status_code=413, detail="Image exceeds 10 MB")
    if not content:
        raise HTTPException(status_code=400, detail="Image is empty")
    digest = hashlib.sha256(content).hexdigest()
    old = db.scalar(select(Upload).where(Upload.sha256 == digest))
    if old:
        return {"upload_id": old.id, "duplicate": True, "message": "Image was already uploaded"}
    record = Upload(filename=Path(file.filename or "upload").name[:255],
                    content_type=file.content_type, sha256=digest)
    db.add(record)
    db.commit()
    return {"upload_id": record.id, "duplicate": False,
            "message": "Image stored; use on-device OCR and confirm every extracted field."}


@app.post("/api/ocr/extract")
def ocr_extract(body: ExtractText):
    return {"candidates": extract_fixture_candidates(body.text),
            "requires_user_confirmation": True,
            "source": "user_uploaded_image_ocr"}


@app.get("/api/data/sync-status")
def sync_status(db: Session = Depends(get_db)):
    latest = db.scalar(select(SyncLog).order_by(SyncLog.id.desc()))
    success = db.scalar(select(SyncLog).where(SyncLog.status == "success").order_by(SyncLog.id.desc()))
    return {"provider_configured": feed.configured,
            "last_successful_sync": success.finished_at.isoformat() if success else None,
            "last_attempt": None if latest is None else latest.finished_at.isoformat(),
            "status": "configured" if feed.configured else "not_configured",
            "message": "Only explicitly authorized feed URLs are contacted."}


@app.post("/api/data/synchronize")
async def synchronize(db: Session = Depends(get_db)):
    started = datetime.now(timezone.utc)
    interval = max(900, int(os.getenv("SYNC_INTERVAL_SECONDS", "900")))
    previous = db.scalar(select(SyncLog).order_by(SyncLog.id.desc()))
    if previous:
        previous_time = previous.started_at
        if previous_time.tzinfo is None:
            previous_time = previous_time.replace(tzinfo=timezone.utc)
        elapsed = (started - previous_time).total_seconds()
        if elapsed < interval:
            return {"status": "throttled", "retry_after_seconds": int(interval - elapsed)}
    if not feed.configured:
        log = SyncLog(source="authorized_feed", started_at=started, status="unavailable",
                      message="No authorized feed URL configured; no external request made.")
        db.add(log)
        db.commit()
        return {"status": "unavailable", "fixtures_added": 0, "message": log.message}
    try:
        items = await feed.fixtures()
        added = sum(_store_fixture(db, item) for item in items)
        db.add(SyncLog(source="authorized_feed", started_at=started, status="success",
                       message=f"Processed {len(items)} fixture(s); added {added}."))
        db.commit()
        return {"status": "success", "fixtures_seen": len(items), "fixtures_added": added}
    except (OSError, ValueError, httpx.HTTPError) as exc:
        db.rollback()
        logger.exception("Authorized feed synchronization failed")
        db.add(SyncLog(source="authorized_feed", started_at=started, status="failed",
                       message=str(exc)[:1000]))
        db.commit()
        raise HTTPException(status_code=502, detail="Authorized data provider synchronization failed") from exc


@app.get("/api/model/metrics")
def model_metrics(db: Session = Depends(get_db)):
    results = db.scalars(select(HistoricalResult)).all()
    return {"historical_results": len(results), "metrics_available": False if len(results) < 10 else True,
            "note": "Prediction-specific calibration is reported only after enough settled outcomes."}
