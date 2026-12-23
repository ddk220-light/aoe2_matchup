"""Zero-dependency shared snapshot store for production scaling on Vercel.

Supports three graceful tiers with zero always-on RAM:
1. Shared Vercel Blob JSON snapshots when `BLOB_READ_WRITE_TOKEN` is configured.
2. Fast local SQLite TTL cache (warmed inside `/tmp` on serverless or `data/local/` locally).
3. Bundled baseline seed JSON (`apps/backend/aoe2_api/data/live_catalog_seed.json`)
   so cold starts respond in <2s instead of blocking on a 30-day upstream scrape.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BLOB_API_BASE = "https://blob.vercel-storage.com"
BLOB_API_VERSION = "7"
SEED_CATALOG_PATH = Path(__file__).resolve().parent.parent / "data" / "live_catalog_seed.json"
USER_AGENT = "aoe2matchup-live/1.0 (+https://aoe2matchup.com)"


def blob_enabled() -> bool:
    return bool(os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip())


def _parse_iso_ts(value: str | None) -> float | None:
    if not value:
        return None
    try:
        if value.endswith("Z"):
            return datetime.fromisoformat(value[:-1] + "+00:00").timestamp()
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def read_blob_json(
    pathname: str,
    *,
    max_age_sec: int | None = None,
    timeout: float = 6.0,
) -> tuple[Any | None, dict[str, Any]]:
    """Read a pre-computed JSON snapshot from Vercel Blob; returns (None, {}) on miss/error."""
    token = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
    if not token:
        return None, {}

    clean_path = pathname.lstrip("/")
    list_url = f"{BLOB_API_BASE}?{urllib.parse.urlencode({'prefix': clean_path, 'limit': 1})}"
    req = urllib.request.Request(
        list_url,
        headers={
            "Authorization": f"Bearer {token}",
            "x-api-version": BLOB_API_VERSION,
            "User-Agent": USER_AGENT,
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            listing = json.loads(resp.read().decode("utf-8"))
        blobs = listing.get("blobs") or []
        match = next((b for b in blobs if b.get("pathname") == clean_path), None)
        if not match or not match.get("url"):
            return None, {}

        uploaded_ts = _parse_iso_ts(match.get("uploadedAt"))
        age_sec = max(0, int(datetime.now(timezone.utc).timestamp() - uploaded_ts)) if uploaded_ts else None
        if max_age_sec is not None and age_sec is not None and age_sec > max_age_sec:
            return None, {"source": "vercel_blob", "expired": True, "ageSec": age_sec}

        data_req = urllib.request.Request(match["url"], headers={"User-Agent": USER_AGENT}, method="GET")
        with urllib.request.urlopen(data_req, timeout=timeout) as data_resp:
            payload = json.loads(data_resp.read().decode("utf-8"))
        return payload, {"source": "vercel_blob", "ageSec": age_sec, "url": match["url"]}
    except Exception:
        return None, {}


def write_blob_json(
    pathname: str,
    payload: Any,
    *,
    cache_control_max_age: int = 30,
    timeout: float = 10.0,
) -> dict[str, Any] | None:
    """Write a compact JSON snapshot to Vercel Blob (overwrite in place)."""
    token = os.environ.get("BLOB_READ_WRITE_TOKEN", "").strip()
    if not token:
        return None

    clean_path = pathname.lstrip("/")
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        f"{BLOB_API_BASE}/{clean_path}",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "x-api-version": BLOB_API_VERSION,
            "x-content-type": "application/json",
            "x-add-random-suffix": "0",
            "x-allow-overwrite": "1",
            "x-cache-control-max-age": str(int(cache_control_max_age)),
            "User-Agent": USER_AGENT,
        },
        method="PUT",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def load_seed_catalog(seed_path: Path | None = None) -> dict[str, Any] | None:
    """Load the bundled baseline 30-day catalog JSON for instant cold starts."""
    path = seed_path or SEED_CATALOG_PATH
    try:
        if not path.exists():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("itemsBySlug"), dict):
            return data
    except Exception:
        return None
    return None
