"""Publish synthetic transactions to a Pub/Sub topic (real or emulator)."""
import argparse
import json
import time

from google.cloud import pubsub_v1

from fraud.data import generate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default="local-project")
    ap.add_argument("--topic", default="upi-txns")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--rate", type=float, default=20, help="messages per second")
    args = ap.parse_args()

    publisher = pubsub_v1.PublisherClient()
    path = publisher.topic_path(args.project, args.topic)
    for row in generate(args.n, seed=int(time.time())):
        row.pop("is_fraud")  # the true label is not known in real life
        publisher.publish(path, json.dumps(row).encode()).result()
        time.sleep(1 / args.rate)


if __name__ == "__main__":
    main()
