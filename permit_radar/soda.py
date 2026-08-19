"""Minimal Socrata SODA client — stdlib only.

Design constraints this client honors:
- File-based response cache with TTL, so repeated runs during development
  never hammer a public endpoint.
- Courteous pacing between uncached requests.
- Pagination handled transparently up to a hard row ceiling.
- Optional app token via SOCRATA_APP_TOKEN (raises rate limits; never required).
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.parse
import urllib.request

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".cache")
CACHE_TTL_SECONDS = 6 * 60 * 60  # permits data updates daily; 6h is plenty for a dev loop
PAGE_SIZE = 1000
MAX_ROWS = 50_000  # hard ceiling: a misconfigured query should fail loudly, not run forever
PACING_SECONDS = 0.5


class SodaError(RuntimeError):
    pass


def _cache_path(url: str) -> str:
    return os.path.join(CACHE_DIR, hashlib.sha256(url.encode()).hexdigest()[:24] + ".json")


def _cached_get(url: str, timeout: float = 30.0) -> list[dict]:
    os.makedirs(CACHE_DIR, exist_ok=True)
    path = _cache_path(url)
    if os.path.exists(path) and (time.time() - os.path.getmtime(path)) < CACHE_TTL_SECONDS:
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    token = os.environ.get("SOCRATA_APP_TOKEN")
    if token:
        req.add_header("X-App-Token", token)

    time.sleep(PACING_SECONDS)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        raise SodaError(f"SODA request failed ({e.code}): {url}") from e
    except urllib.error.URLError as e:
        raise SodaError(f"SODA request unreachable: {e.reason}") from e

    rows = json.loads(body)
    if not isinstance(rows, list):
        raise SodaError(f"Unexpected SODA response shape: {type(rows).__name__}")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(rows, f)
    return rows


def query(domain: str, dataset_id: str, *, select: str | None = None,
          where: str | None = None, order: str | None = None) -> list[dict]:
    """Run a SoQL query, paging until exhausted or MAX_ROWS."""
    rows: list[dict] = []
    offset = 0
    while True:
        params = {"$limit": PAGE_SIZE, "$offset": offset}
        if select:
            params["$select"] = select
        if where:
            params["$where"] = where
        if order:
            params["$order"] = order
        url = f"https://{domain}/resource/{dataset_id}.json?" + urllib.parse.urlencode(params)
        page = _cached_get(url)
        rows.extend(page)
        if len(page) < PAGE_SIZE:
            return rows
        offset += PAGE_SIZE
        if offset >= MAX_ROWS:
            raise SodaError(
                f"Query exceeded {MAX_ROWS} rows — narrow the WHERE clause instead of raising the ceiling."
            )
