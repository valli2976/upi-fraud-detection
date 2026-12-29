"""Send synthetic transactions to the API and report latency."""
import argparse
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

from fraud.data import generate


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    with httpx.Client(base_url=args.url, timeout=60) as client:
        token = client.post("/auth/token", data={
            "username": "admin", "password": os.environ["ADMIN_PASSWORD"]})
        token.raise_for_status()
        client.headers["Authorization"] = f"Bearer {token.json()['access_token']}"
        run = uuid.uuid4().hex[:6]

        def send(row):
            row.pop("is_fraud")
            row["txn_id"] = f"{run}-{row['txn_id']}"
            start = time.perf_counter()
            response = client.post("/score", json=row)
            response.raise_for_status()
            return (time.perf_counter() - start) * 1000, response.json()["risk"]

        start = time.perf_counter()
        with ThreadPoolExecutor(args.workers) as pool:
            results = list(pool.map(send, generate(args.n, seed=99)))
        total = time.perf_counter() - start

    times = sorted(r[0] for r in results)
    print(f"requests={args.n} high={sum(r[1] == 'High' for r in results)} "
          f"rps={args.n / total:.1f} p50={times[len(times) // 2]:.1f}ms "
          f"p95={times[int(len(times) * 0.95)]:.1f}ms")


if __name__ == "__main__":
    main()
