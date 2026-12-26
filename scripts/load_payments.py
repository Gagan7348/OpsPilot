"""Load generator for Payment Service (normal and failing traffic)."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import httpx


def send_payment(
    client: httpx.Client, base_url: str, idx: int
) -> tuple[int, float]:
    start = time.perf_counter()
    try:
        resp = client.post(
            f"{base_url}/payments",
            json={"order_id": f"ORD-{idx}", "amount": 19.99, "currency": "USD"},
        )
        return resp.status_code, time.perf_counter() - start
    except Exception:
        return 0, time.perf_counter() - start


def main() -> None:
    parser = argparse.ArgumentParser(description="Send concurrent payment requests.")
    parser.add_argument("--url", default="http://127.0.0.1:8001", help="Payment Service URL")
    parser.add_argument("--requests", type=int, default=10, help="Total requests")
    parser.add_argument("--concurrency", type=int, default=4, help="Concurrent workers")
    parser.add_argument("--timeout", type=float, default=5.0, help="HTTP timeout in seconds")
    args = parser.parse_args()

    results: dict[int, int] = {}
    latencies: list[float] = []

    limits = httpx.Limits(
        max_connections=args.concurrency,
        max_keepalive_connections=args.concurrency,
    )
    with httpx.Client(timeout=args.timeout, limits=limits) as client:
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            futures = [
                pool.submit(send_payment, client, args.url, i)
                for i in range(args.requests)
            ]
            for fut in as_completed(futures):
                code, elapsed = fut.result()
                results[code] = results.get(code, 0) + 1
                latencies.append(elapsed)

    avg_ms = (sum(latencies) / len(latencies) * 1000) if latencies else 0.0
    print(f"Total={args.requests} StatusCounts={results} AvgLatencyMs={avg_ms:.1f}")


if __name__ == "__main__":
    main()
