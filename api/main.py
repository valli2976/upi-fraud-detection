"""REST API."""
import math
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select, text

from api.db import Alert, Audit, Base, Session, Transaction, User, engine
from api.schemas import Label, Txn
from api.security import (audit, check_password, require, secret, seed_users,
                          token_for)
from api.service import Conflict, as_dict, process
from fraud.model import FraudModel

state: dict = {}
login_attempts: dict[str, list[float]] = {}


@asynccontextmanager
async def lifespan(_: FastAPI):
    secret()  # fail fast if not configured
    Base.metadata.create_all(engine)
    seed_users()
    state["model"] = FraudModel()
    yield


app = FastAPI(title="UPI Fraud Detection", lifespan=lifespan)
viewer = require("admin", "analyst")
admin = require("admin")


@app.exception_handler(RequestValidationError)
async def invalid(_, error: RequestValidationError):
    # do not echo submitted values back: they might be sensitive
    return JSONResponse(status_code=422, content={"detail": [
        {"field": ".".join(map(str, e["loc"])), "message": e["msg"]} for e in error.errors()]})


@app.get("/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "model": state["model"].report["model"]}


@app.post("/auth/token")
def login(form: OAuth2PasswordRequestForm = Depends()):
    # Lightweight per-process throttling for this local demo. Use a shared store
    # (e.g. Redis) before running multiple API replicas.
    key = form.username[:64]
    now_ts = time.monotonic()
    attempts = [t for t in login_attempts.get(key, []) if now_ts - t < 60]
    if len(attempts) >= 5:
        raise HTTPException(429, "Too many login attempts. Try again in one minute.")
    with Session() as session:
        user = session.get(User, form.username)
    if user is None or not check_password(form.password, user.password_hash):
        attempts.append(now_ts)
        login_attempts[key] = attempts
        audit(key, "login_failed")
        raise HTTPException(401, "Wrong username or password")
    login_attempts.pop(key, None)
    audit(user.username, "login")
    return {"access_token": token_for(user), "token_type": "bearer", "role": user.role}


@app.post("/score")
def score(txn: Txn, user: User = Depends(admin)):
    try:
        record, _ = process(state["model"], txn)
    except Conflict:
        raise HTTPException(409, "txn_id already used with different details")
    return record


@app.get("/transactions")
def search(
    q: str | None = Query(None, max_length=64),
    user_id: str | None = Query(None, max_length=64),
    risk: Literal["Low", "Medium", "High"] | None = None,
    min_amount: float | None = Query(None, ge=0),
    limit: int = Query(25, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(viewer),
):
    filters = []
    if q:
        filters.append(Transaction.txn_id.contains(q, autoescape=True))
    if user_id:
        filters.append(Transaction.user_id == user_id)
    if risk:
        filters.append(Transaction.risk == risk)
    if min_amount is not None:
        filters.append(Transaction.amount >= min_amount)
    with Session() as session:
        total = session.scalar(select(func.count(Transaction.id)).where(*filters))
        rows = session.scalars(select(Transaction).where(*filters)
                               .order_by(Transaction.id.desc()).limit(limit).offset(offset))
        items = [as_dict(r) for r in rows]
    audit(user.username, "search", f"q={q} user_id={user_id} risk={risk} min={min_amount}")
    return {"total": total, "items": items}


@app.patch("/transactions/{txn_id}/label")
def label(txn_id: str, body: Label, user: User = Depends(viewer)):
    with Session() as session:
        row = session.scalar(select(Transaction).where(Transaction.txn_id == txn_id))
        if row is None:
            raise HTTPException(404, "Not found")
        row.confirmed_fraud = body.confirmed_fraud
        session.commit()
    audit(user.username, "label", f"{txn_id} fraud={body.confirmed_fraud}")
    return {"ok": True}


@app.get("/stats")
def stats(user: User = Depends(viewer)):
    with Session() as session:
        counts = dict(session.execute(
            select(Transaction.risk, func.count()).group_by(Transaction.risk)).all())
    total = sum(counts.values())
    flagged = counts.get("High", 0)
    return {"total": total, "flagged": flagged, "not_flagged": total - flagged,
            "flag_rate": flagged / total if total else 0,
            "risk": {k: counts.get(k, 0) for k in ("Low", "Medium", "High")}}


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return round(ordered[min(int(q * len(ordered)), len(ordered) - 1)], 1)


@app.get("/monitoring")
def monitoring(user: User = Depends(admin)):
    """Latency, drift and accuracy on analyst-reviewed transactions."""
    with Session() as session:
        recent = session.execute(select(
            Transaction.latency_ms, Transaction.amount, Transaction.user_avg_amount)
            .order_by(Transaction.id.desc()).limit(1000)).all()
        reviewed = session.execute(select(Transaction.risk, Transaction.confirmed_fraud)
                                   .where(Transaction.confirmed_fraud.is_not(None))).all()
    tp = sum(r == "High" and y for r, y in reviewed)
    fp = sum(r == "High" and not y for r, y in reviewed)
    fn = sum(r != "High" and y for r, y in reviewed)

    psi = None
    base = state["model"].report["drift_baseline"]
    if len(recent) >= 200:
        counts = [0] * len(base["share"])
        for r in recent:
            counts[sum(r.amount / r.user_avg_amount >= e for e in base["edges"])] += 1
        psi = round(sum(
            (max(c / len(recent), 1e-4) - max(b, 1e-4))
            * math.log(max(c / len(recent), 1e-4) / max(b, 1e-4))
            for c, b in zip(counts, base["share"])), 4)
    latencies = [r.latency_ms for r in recent]
    return {"latency_ms_p50": percentile(latencies, 0.5),
            "latency_ms_p95": percentile(latencies, 0.95),
            "reviewed": len(reviewed),
            "reviewed_precision": round(tp / (tp + fp), 3) if tp + fp else None,
            "reviewed_recall": round(tp / (tp + fn), 3) if tp + fn else None,
            "amount_drift_psi": psi}


@app.get("/alerts")
def alerts_log(limit: int = Query(50, ge=1, le=200), user: User = Depends(admin)):
    with Session() as session:
        rows = session.scalars(select(Alert).order_by(Alert.id.desc()).limit(limit))
        return [{"txn_id": r.txn_id, "amount": r.amount, "score": r.score,
                 "explanation": r.explanation, "status": r.status, "at": r.created_at}
                for r in rows]


@app.patch("/alerts/{txn_id}/status")
def update_alert(txn_id: str, status: Literal["OPEN", "REVIEWED", "FALSE_POSITIVE"],
                 user: User = Depends(admin)):
    with Session() as session:
        row = session.scalar(select(Alert).where(Alert.txn_id == txn_id))
        if row is None:
            raise HTTPException(404, "Alert not found")
        row.status = status
        session.commit()
    audit(user.username, "alert_status", f"{txn_id} status={status}")
    return {"ok": True, "status": status}


@app.get("/audit")
def audit_log(limit: int = Query(100, ge=1, le=200), user: User = Depends(admin)):
    with Session() as session:
        rows = session.scalars(select(Audit).order_by(Audit.id.desc()).limit(limit))
        return [{"user": r.username, "action": r.action, "detail": r.detail,
                 "at": r.created_at} for r in rows]
