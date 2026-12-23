#!/usr/bin/env python3
"""Publish queued Instagram Reels one at a time via Meta's Resumable Upload API.

Reads credentials from ~/.config/aoe2matchup/instagram-api.json and publishes
the next pending Reel in queue.json using Instagram Graph API resumable upload
(no third-party public video hosting required).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = Path.home() / ".config" / "aoe2matchup" / "instagram-api.json"
DEFAULT_QUEUE = Path(
    "/Users/deepak/.gemini/antigravity/brain/"
    "9196b0fc-099f-4331-9146-7d562506c54b/ig_queue/queue.json"
)
GRAPH_BASE = "https://graph.facebook.com/v21.0"


def _http_json(
    url: str,
    *,
    method: str = "GET",
    form_data: dict[str, Any] | None = None,
    raw_body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 120,
) -> dict[str, Any]:
    req_headers = dict(headers or {})
    data: bytes | None = raw_body
    if form_data is not None:
        data = urllib.parse.urlencode(form_data).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} on {method} {url.split('?')[0]}: {err_body}") from exc


def load_credentials(config_path: Path) -> tuple[str, str]:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    if token and ig_user_id:
        return token, ig_user_id
    if not config_path.exists():
        raise FileNotFoundError(
            f"Missing IG_ACCESS_TOKEN/IG_USER_ID env vars and Instagram API config: {config_path}"
        )
    data = json.loads(config_path.read_text(encoding="utf-8"))
    token = token or data.get("access_token")
    ig_user_id = ig_user_id or str(data.get("ig_user_id") or "")
    if not token or not ig_user_id:
        raise ValueError("instagram-api.json must contain access_token and ig_user_id")
    return token, ig_user_id


def load_queue(queue_path: Path) -> dict[str, Any]:
    if not queue_path.exists():
        raise FileNotFoundError(f"Missing queue manifest: {queue_path}")
    return json.loads(queue_path.read_text(encoding="utf-8"))


def save_queue(queue_path: Path, payload: dict[str, Any]) -> None:
    tmp_path = queue_path.with_suffix(".json.tmp")
    tmp_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_path, queue_path)


def publish_reel(
    token: str,
    ig_user_id: str,
    item: dict[str, Any],
    *,
    video_dir: Path | None = None,
    poll_interval: int = 5,
    max_wait: int = 300,
) -> dict[str, Any]:
    video_path = Path(item["video_path"])
    if video_dir is not None and not video_path.exists():
        video_path = video_dir / video_path.name
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    file_size = video_path.stat().st_size

    # Step 1: Create resumable Reel container
    create_payload: dict[str, Any] = {
        "media_type": "REELS",
        "upload_type": "resumable",
        "caption": item["caption"],
        "share_to_feed": "true",
        "access_token": token,
    }
    thumb_offset = item.get("thumb_offset_ms")
    if thumb_offset is not None:
        create_payload["thumb_offset"] = str(int(thumb_offset))

    print(f"[1/4] Creating resumable Reel container for {item['id']} ({item['matchup']})...")
    created = _http_json(
        f"{GRAPH_BASE}/{ig_user_id}/media",
        method="POST",
        form_data=create_payload,
    )
    container_id = created.get("id")
    upload_uri = created.get("uri")
    if not container_id or not upload_uri:
        raise RuntimeError(f"Unexpected container response: {created}")
    print(f"      container_id={container_id} ({file_size / (1024 * 1024):.2f} MB)")

    # Step 2: Upload MP4 bytes directly to rupload.facebook.com via curl --http1.1
    # (urllib can hit BrokenPipeError when Meta responds with HTTP/1.1 100 Continue).
    print("[2/4] Uploading MP4 bytes to Meta rupload...")
    curl_proc = subprocess.run(
        [
            "curl",
            "--http1.1",
            "-sS",
            "-X",
            "POST",
            "-H",
            f"Authorization: OAuth {token}",
            "-H",
            "offset: 0",
            "-H",
            f"file_size: {file_size}",
            "-H",
            "Content-Type: application/octet-stream",
            "--data-binary",
            f"@{video_path}",
            upload_uri,
        ],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if curl_proc.returncode != 0:
        raise RuntimeError(f"curl rupload failed (rc={curl_proc.returncode}): {curl_proc.stderr.strip()}")
    try:
        upload_resp = json.loads(curl_proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Unexpected rupload response: {curl_proc.stdout[:500]}") from exc
    if not upload_resp.get("success", False):
        print(f"      rupload warning: {upload_resp}; checking container status...")
    else:
        print("      upload complete.")

    # Step 3: Poll container processing status until FINISHED
    print("[3/4] Waiting for Instagram video processing...")
    deadline = time.time() + max_wait
    status_code = ""
    while time.time() < deadline:
        qs = urllib.parse.urlencode({"fields": "status_code,status", "access_token": token})
        status_resp = _http_json(f"{GRAPH_BASE}/{container_id}?{qs}")
        status_code = str(status_resp.get("status_code") or "")
        if status_code == "FINISHED":
            print("      status=FINISHED")
            break
        if status_code in {"ERROR", "EXPIRED"}:
            raise RuntimeError(f"Instagram processing failed: {status_resp}")
        print(f"      status={status_code or 'IN_PROGRESS'}...")
        time.sleep(poll_interval)
    else:
        raise TimeoutError(f"Timed out waiting for container {container_id} (last={status_code})")

    # Step 4: Publish the Reel and fetch its live permalink
    print("[4/4] Publishing Reel to @aoe2matchup...")
    published = _http_json(
        f"{GRAPH_BASE}/{ig_user_id}/media_publish",
        method="POST",
        form_data={
            "creation_id": container_id,
            "access_token": token,
        },
    )
    media_id = str(published.get("id") or "")
    if not media_id:
        raise RuntimeError(f"Unexpected publish response: {published}")

    qs = urllib.parse.urlencode({"fields": "id,permalink,timestamp", "access_token": token})
    meta = _http_json(f"{GRAPH_BASE}/{media_id}?{qs}")
    return {
        "ig_media_id": media_id,
        "permalink": meta.get("permalink"),
        "published_at": meta.get("timestamp") or datetime.now(timezone.utc).isoformat(),
    }


def print_status(reels: list[dict[str, Any]]) -> None:
    pending = sum(1 for r in reels if r.get("status") == "pending")
    published = sum(1 for r in reels if r.get("status") == "published")
    print(f"Instagram Reel Drip Queue: {published} published, {pending} pending, {len(reels)} total\n")
    for r in reels:
        status = r.get("status", "unknown")
        extra = r.get("permalink") or f"{r.get('yt_views', 0):,} YT views"
        print(f"  #{r['index']:02d} [{status:9s}] {r['id']}  {r['matchup']:38s}  {extra}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Publish queued AoE2 Matchup Instagram Reels.")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--queue", type=Path, default=DEFAULT_QUEUE)
    parser.add_argument("--video-dir", type=Path, default=None, help="Fallback directory containing queued MP4s (for remote runs).")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--status", action="store_true", help="Print current queue status.")
    mode.add_argument("--dry-run", action="store_true", help="Preview the next pending Reel.")
    mode.add_argument("--publish-next", action="store_true", help="Publish the next pending Reel.")
    args = parser.parse_args()

    payload = load_queue(args.queue)
    reels: list[dict[str, Any]] = payload.get("reels", [])

    if args.status:
        print_status(reels)
        return 0

    next_item = next((r for r in reels if r.get("status") == "pending"), None)
    if next_item is None:
        print("All queued Reels have already been published!")
        return 0

    if args.dry_run:
        size_mb = Path(next_item["video_path"]).stat().st_size / (1024 * 1024)
        print(f"Next pending Reel: #{next_item['index']} {next_item['id']} — {next_item['matchup']}")
        print(f"Video: {next_item['video_path']} ({size_mb:.2f} MB)")
        print(f"Cover frame offset: {next_item.get('thumb_offset_ms')} ms")
        print("\n--- Caption ---\n" + next_item["caption"] + "\n---------------")
        return 0

    token, ig_user_id = load_credentials(args.config)
    result = publish_reel(token, ig_user_id, next_item, video_dir=args.video_dir)
    next_item["status"] = "published"
    next_item["ig_media_id"] = result["ig_media_id"]
    next_item["permalink"] = result["permalink"]
    next_item["published_at"] = result["published_at"]
    save_queue(args.queue, payload)

    print(f"\nPublished #{next_item['index']} ({next_item['matchup']})!")
    print(f"  Media ID:  {result['ig_media_id']}")
    print(f"  Permalink: {result['permalink']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
