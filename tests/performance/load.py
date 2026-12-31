"""Short load check against a running stack with demonstration data and rate limits off.

    python tests/performance/load.py http://localhost:8000 --users 20 --seconds 20
"""

import argparse
import random
import sys
import threading
import time
import uuid
from collections import defaultdict

import httpx

BUDGET_MS = {"GET /auth/me": 150, "GET /dashboard": 300, "POST /vehicles/search": 600, "GET /vehicles/{id}": 400, "GET /negotiations": 300, "POST /finance/compare": 300}


def client(base: str) -> tuple[httpx.Client, str]:
    c = httpx.Client(base_url=f"{base}/api", headers={"Origin": ORIGIN}, timeout=30)
    who = {"email": f"load-{uuid.uuid4().hex[:12]}@example.com", "password": "maple-anchor-violet-93"}
    c.post("/auth/register", json=who).raise_for_status()
    c.headers["X-CSRF-Token"] = c.post("/auth/login", json=who).raise_for_status().json()["csrf_token"]
    return c, c.post("/vehicles/search", json=SEARCH).raise_for_status().json()["listings"][0]["id"]


SEARCH = {"make": "Honda", "zip_code": "60601", "radius": 500}
LOAN = {"scenarios": [{"kind": "loan", "label": "A", "lender_type": "bank", "purchase_total": "30000", "apr": "6.9", "term_months": 60}]}


def buyer(c: httpx.Client, car: str, stop: float, times: dict[str, list[float]], bad: list[str]) -> None:
    searches = 0
    while time.monotonic() < stop:
        name = random.choice([n for n in BUDGET_MS if n != "POST /vehicles/search" or searches < 20])  # noqa: S311 - the free plan allows 25
        method, path = name.split(" ")
        searches += path == "/vehicles/search"
        body = {"/vehicles/search": SEARCH, "/finance/compare": LOAN}.get(path)
        t = time.perf_counter()
        r = c.request(method, path.replace("{id}", car), json=body)
        times[name].append((time.perf_counter() - t) * 1000)
        if r.status_code >= 400:
            bad.append(f"{name}: {r.status_code}")
        time.sleep(random.uniform(0.05, 0.25))  # noqa: S311 - a fast human


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--origin", default="http://localhost:3000")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=20)
    a = ap.parse_args()
    ORIGIN = a.origin
    ready = [client(a.base) for _ in range(a.users)]
    times: dict[str, list[float]] = defaultdict(list)
    bad: list[str] = []
    stop = time.monotonic() + a.seconds
    threads = [threading.Thread(target=buyer, args=(c, car, stop, times, bad)) for c, car in ready]
    [t.start() for t in threads]
    [t.join() for t in threads]
    slow = False
    total = sum(map(len, times.values()))
    print(f"{total} requests, {total / a.seconds:.0f} a second, {len(bad)} failed")
    for name, limit in BUDGET_MS.items():
        v = sorted(times[name])
        p95 = v[int(len(v) * 0.95)] if v else 0
        slow |= p95 > limit
        print(f"{name:24} median {v[len(v) // 2] if v else 0:6.0f} ms   95% {p95:6.0f} ms   budget {limit} ms{'   OVER' if p95 > limit else ''}")
    sys.exit(1 if bad or slow else 0)
