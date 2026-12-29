"""Streaming pipeline: Pub/Sub -> validate -> BigQuery (runs on Dataflow)."""
import argparse
import json

import apache_beam as beam
from apache_beam.options.pipeline_options import PipelineOptions

INTS = ("hour", "new_device", "new_payee", "txns_last_hour")
FLOATS = ("amount", "user_avg_amount")
SCHEMA = ",".join(
    ["txn_id:STRING", "user_id:STRING"]
    + [f"{f}:FLOAT" for f in FLOATS]
    + [f"{f}:INTEGER" for f in INTS]
)


def parse(message: bytes):
    """Yield a clean row; drop malformed messages."""
    try:
        raw = json.loads(message)
        row = {"txn_id": str(raw["txn_id"]), "user_id": str(raw["user_id"])}
        row.update({f: float(raw[f]) for f in FLOATS})
        row.update({f: int(raw[f]) for f in INTS})
    except (ValueError, KeyError, TypeError):
        return
    if row["amount"] > 0 and 0 <= row["hour"] <= 23:
        yield row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--subscription", required=True, help="projects/P/subscriptions/S")
    ap.add_argument("--table", required=True, help="P:dataset.table")
    args, rest = ap.parse_known_args()
    with beam.Pipeline(options=PipelineOptions(rest, streaming=True)) as p:
        (p
         | "Read" >> beam.io.ReadFromPubSub(subscription=args.subscription)
         | "Parse" >> beam.FlatMap(parse)
         | "Write" >> beam.io.WriteToBigQuery(
             args.table, schema=SCHEMA,
             create_disposition=beam.io.BigQueryDisposition.CREATE_IF_NEEDED,
             write_disposition=beam.io.BigQueryDisposition.WRITE_APPEND))


if __name__ == "__main__":
    main()
