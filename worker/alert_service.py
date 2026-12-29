"""Persist high-risk Pub/Sub notifications as a deduplicated alert history."""
import json
import logging
import time

from sqlalchemy import select

from api.db import Alert, Base, Session, engine
from worker.consumer import PROJECT


def store_alert(payload: dict) -> bool:
    """Store an alert once per transaction. Returns False for duplicates."""
    required = ("txn_id", "amount", "score")
    if any(key not in payload for key in required):
        raise ValueError("Alert payload is missing required fields")
    with Session() as session:
        if session.scalar(select(Alert).where(Alert.txn_id == str(payload["txn_id"]))):
            return False
        session.add(Alert(txn_id=str(payload["txn_id"]), amount=float(payload["amount"]),
                          score=float(payload["score"]),
                          explanation=str(payload.get("explanation") or "")[:500]))
        session.commit()
        return True


def main():
    from google.api_core.exceptions import NotFound
    from google.cloud import pubsub_v1
    logging.basicConfig(level=logging.INFO)
    Base.metadata.create_all(engine)
    subscriber = pubsub_v1.SubscriberClient()
    path = subscriber.subscription_path(PROJECT, "fraud-alerts-service")

    def notify(message):
        try:
            payload = json.loads(message.data.decode())
            created = store_alert(payload)
            logging.info("Alert %s (%s)", payload.get("txn_id"), "stored" if created else "duplicate")
            message.ack()
        except Exception:
            logging.exception("Could not persist alert; message will be redelivered")
            message.nack()

    while True:
        try:
            subscriber.subscribe(path, callback=notify).result()
        except NotFound:
            time.sleep(3)


if __name__ == "__main__":
    main()
