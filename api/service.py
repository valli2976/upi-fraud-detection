"""Score, explain and store one transaction. Shared by the API and the worker."""
import time

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from api.db import Alert, Session, Transaction
from api.schemas import Txn
from fraud.explain import explain
from fraud.model import FraudModel


class Conflict(Exception):
    """The same txn_id arrived with different details."""


def as_dict(row: Transaction) -> dict:
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def _existing(session, data: dict) -> Transaction | None:
    row = session.scalar(select(Transaction).where(Transaction.txn_id == data["txn_id"]))
    if row and any(getattr(row, k) != v for k, v in data.items()):
        raise Conflict(data["txn_id"])
    return row


def process(model: FraudModel, txn: Txn) -> tuple[dict, bool]:
    """Return (record, created). Redelivered messages are not stored twice."""
    data = txn.model_dump()
    with Session() as session:
        if row := _existing(session, data):
            return as_dict(row), False
    start = time.perf_counter()
    score = model.score(data)
    risk = model.risk(score)
    text = source = contributions = None
    if risk != "Low":
        contributions = model.contributions(data)
        text, source = explain(data, score, contributions)
    row = Transaction(**data, score=round(score, 4), risk=risk, explanation=text,
                      explanation_source=source, contributions=contributions,
                      latency_ms=(time.perf_counter() - start) * 1000)
    with Session() as session:
        session.add(row)
        if risk == "High":
            session.add(Alert(txn_id=data["txn_id"], amount=data["amount"],
                              score=round(score, 4), explanation=text or ""))
        try:
            session.commit()
        except IntegrityError:  # another worker stored it first
            session.rollback()
            return as_dict(_existing(session, data)), False
        return as_dict(row), True
