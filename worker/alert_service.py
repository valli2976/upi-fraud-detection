"""Alert service: receives High-risk alerts. Replace the log with email or chat."""
import logging
import time

from google.api_core.exceptions import NotFound
from google.cloud import pubsub_v1

from worker.consumer import PROJECT


def main():
    logging.basicConfig(level=logging.INFO)
    subscriber = pubsub_v1.SubscriberClient()
    path = subscriber.subscription_path(PROJECT, "fraud-alerts-service")

    def notify(message):
        logging.info("FRAUD ALERT %s", message.data.decode())
        message.ack()

    while True:
        try:
            subscriber.subscribe(path, callback=notify).result()
        except NotFound:  # the scorer has not created it yet
            time.sleep(3)


if __name__ == "__main__":
    main()
