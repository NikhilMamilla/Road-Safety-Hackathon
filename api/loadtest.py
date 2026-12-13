"""Minimal load test: concurrent GETs against a running API; prints throughput and latency percentiles.

    python -m api.loadtest --url http://127.0.0.1:8000 --seconds 20 --concurrency 16

Stdlib + httpx only (no locust needed). Measures the read endpoints the dashboard would call.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time

import httpx

PATHS = [
    "/health",
    "/sites",
    "/sites/{site}",
    "/sites/{site}/hotspots",
    "/sites/{site}/conflicts?limit=100",
    "/sites/{site}/conflicts?severity=serious&two_wheeler_only=true&sort=ttc_min_s&limit=50",
    "/sites/{site}/tracks?t0=0&t1=30",
    "/sites/{site}/closepass",
]


async def worker(client: httpx.AsyncClient, paths: list[str], stop: float, lat: dict, errors: list) -> None:
    i = 0
    while time.perf_counter() < stop:
        p = paths[i % len(paths)]
        i += 1
        t0 = time.perf_counter()
        try:
            r = await client.get(p)
            ok = r.status_code == 200
        except httpx.HTTPError as exc:
            ok = False
            errors.append(str(exc))
        lat.setdefault(p.split("?")[0], []).append((time.perf_counter() - t0) * 1000)
        if not ok:
            errors.append(p)


async def run(url: str, seconds: float, concurrency: int) -> dict:
    async with httpx.AsyncClient(base_url=url, timeout=30) as client:
        site = (await client.get("/sites")).json()["sites"][0]["site"]
        paths = [p.format(site=site) for p in PATHS]
        lat: dict[str, list[float]] = {}
        errors: list[str] = []
        stop = time.perf_counter() + seconds
        t0 = time.perf_counter()
        await asyncio.gather(*(worker(client, paths, stop, lat, errors) for _ in range(concurrency)))
        elapsed = time.perf_counter() - t0
    allv = [v for vs in lat.values() for v in vs]
    q = statistics.quantiles(allv, n=100)
    return {
        "url": url,
        "site": site,
        "seconds": round(elapsed, 1),
        "concurrency": concurrency,
        "requests": len(allv),
        "errors": len(errors),
        "req_per_s": round(len(allv) / elapsed, 1),
        "latency_ms": {"p50": round(q[49], 1), "p95": round(q[94], 1), "p99": round(q[98], 1)},
        "p95_by_endpoint_ms": {
            k: round(statistics.quantiles(v, n=100)[94], 1) if len(v) > 2 else None for k, v in sorted(lat.items())
        },
    }


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--seconds", type=float, default=20)
    ap.add_argument("--concurrency", type=int, default=16)
    args = ap.parse_args(argv)
    print(json.dumps(asyncio.run(run(args.url, args.seconds, args.concurrency)), indent=1))


if __name__ == "__main__":
    main()
