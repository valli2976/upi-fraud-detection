"""Pub/Sub -> score -> database; High risk also goes to the alerts topic."""
import json
import logging
import os

from pydantic import ValidationError

from api.db import Base, engine
from api.schemas import Txn
from api.service import Conflict, process
from fraud.model import FraudModel

PROJECT = os.getenv("PUBSUB_PROJECT", "local-project")
TOPIC, SUB, ALERTS = "upi-txns", "upi-txns-scorer", "fraud-alerts"


def handle(model, data: bytes, send_alert) -> str:
    """Process one message. Returns 'ack' or 'nack'."""
    try:
        txn = Txn.model_validate_json(data)
        record, _ = process(model, txn)
        if record["risk"] == "High":
            # may repeat on redelivery; the alert consumer should use txn_id
            send_alert(json.dumps({k: record[k] for k in
                                   ("txn_id", "amount", "score", "explanation")}).encode())
    except (ValidationError, Conflict):
        logging.warning("Dropped an invalid message")  # retrying cannot fix it
    except Exception:
        logging.exception("Processing failed; message will be redelivered")
        return "nack"
    return "ack"


def ensure(create, **kwargs):
    from google.api_core.exceptions import AlreadyExists
    try:
        create(request=kwargs)
    except AlreadyExists:
        pass


def main():
    from google.cloud import pubsub_v1
    logging.basicConfig(level=logging.INFO)
    Base.metadata.create_all(engine)
    model = FraudModel()
    publisher, subscriber = pubsub_v1.PublisherClient(), pubsub_v1.SubscriberClient()
    topic = publisher.topic_path(PROJECT, TOPIC)
    alerts = publisher.topic_path(PROJECT, ALERTS)
    subscription = subscriber.subscription_path(PROJECT, SUB)
    ensure(publisher.create_topic, name=topic)
    ensure(publisher.create_topic, name=alerts)
    ensure(subscriber.create_subscription, name=subscription, topic=topic)
    ensure(subscriber.create_subscription,
           name=subscriber.subscription_path(PROJECT, "fraud-alerts-service"), topic=alerts)

    def callback(message):
        outcome = handle(model, message.data,
                         lambda body: publisher.publish(alerts, body).result(timeout=10))
        getattr(message, outcome)()

    logging.info("Listening on %s", subscription)
    subscriber.subscribe(subscription, callback=callback,
                         flow_control=pubsub_v1.types.FlowControl(max_messages=20)).result()


if __name__ == "__main__":
    main()
