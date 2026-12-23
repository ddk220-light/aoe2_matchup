#!/usr/bin/env python3
"""Upload, schedule, edit, and manage YouTube videos/Shorts & comments via API.

Supports both local credential files (`~/.config/aoe2matchup/`) and environment
variables (`GOOGLE_OAUTH_CLIENT_JSON`, `YOUTUBE_OAUTH_TOKEN_JSON`) so it runs
headlessly on Remote Antigravity agents with zero browser required after the
one-time OAuth consent.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

CONFIG_DIR = Path.home() / ".config" / "aoe2matchup"
CLIENT_FILE = CONFIG_DIR / "google-oauth-client.json"
TOKEN_FILE = CONFIG_DIR / "youtube-oauth-token.json"

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def _load_client_config() -> dict[str, Any]:
    raw_env = os.environ.get("GOOGLE_OAUTH_CLIENT_JSON", "").strip()
    if raw_env:
        return json.loads(raw_env)
    if not CLIENT_FILE.exists():
        raise FileNotFoundError(f"Missing OAuth client file: {CLIENT_FILE} (or GOOGLE_OAUTH_CLIENT_JSON env var)")
    return json.loads(CLIENT_FILE.read_text(encoding="utf-8"))


def get_credentials(*, interactive: bool = False) -> Credentials:
    raw_tok = os.environ.get("YOUTUBE_OAUTH_TOKEN_JSON", "").strip()
    creds: Credentials | None = None
    if raw_tok:
        info = json.loads(raw_tok)
        creds = Credentials.from_authorized_user_info(info, YOUTUBE_SCOPES)
    elif TOKEN_FILE.exists():
        info = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
        saved_scopes = set(info.get("scopes") or [])
        if set(YOUTUBE_SCOPES).issubset(saved_scopes) or not interactive:
            creds = Credentials.from_authorized_user_info(info, info.get("scopes") or YOUTUBE_SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        if not raw_tok:
            TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
            TOKEN_FILE.chmod(0o600)
        return creds

    if creds and creds.valid and set(YOUTUBE_SCOPES).issubset(set(creds.scopes or [])):
        return creds

    if not interactive:
        missing = sorted(set(YOUTUBE_SCOPES) - set((creds.scopes if creds else None) or []))
        raise RuntimeError(
            f"YouTube token missing required scopes {missing}. Run `youtube_manage.py auth` once to authorize."
        )

    client_cfg = _load_client_config()
    flow = InstalledAppFlow.from_client_config(client_cfg, YOUTUBE_SCOPES)
    creds = flow.run_local_server(port=0, open_browser=False, prompt="consent", access_type="offline")
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    TOKEN_FILE.chmod(0o600)
    return creds


def build_tracked_url(url: str, campaign: str, medium: str = "short") -> str:
    """Attach clean UTM parameters for GA4 attribution."""
    parsed = urllib.parse.urlparse(url)
    q = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    q["utm_source"] = ["youtube"]
    q["utm_medium"] = [medium]
    q["utm_campaign"] = [campaign]
    return urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(q, doseq=True)))


def main() -> int:
    parser = argparse.ArgumentParser(description="YouTube Data API manager for aoe2matchup")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("auth", help="Print one-time OAuth URL to grant upload + edit + comment scopes.")
    sub.add_parser("channel", help="Show authenticated YouTube channel stats.")

    p_list = sub.add_parser("videos", help="List recent uploaded videos/Shorts.")
    p_list.add_argument("--limit", type=int, default=20)

    p_up = sub.add_parser("upload", help="Upload a video or Short (defaults to private).")
    p_up.add_argument("video_path", type=Path)
    p_up.add_argument("--title", required=True)
    p_up.add_argument("--description", default="")
    p_up.add_argument("--tags", default="", help="Comma-separated tags.")
    p_up.add_argument("--category-id", default="20", help="20 = Gaming")
    p_up.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    p_up.add_argument("--publish-at", default=None, help="RFC3339 UTC timestamp for scheduled publish (requires private).")
    p_up.add_argument("--thumbnail", type=Path, default=None)

    p_upd = sub.add_parser("update", help="Edit video title, description, tags, or thumbnail.")
    p_upd.add_argument("video_id")
    p_upd.add_argument("--title", default=None)
    p_upd.add_argument("--description", default=None)
    p_upd.add_argument("--tags", default=None, help="Comma-separated tags.")
    p_upd.add_argument("--privacy", choices=["private", "unlisted", "public"], default=None)
    p_upd.add_argument("--thumbnail", type=Path, default=None)

    p_com = sub.add_parser("comments", help="List top-level comments on a video.")
    p_com.add_argument("video_id")
    p_com.add_argument("--limit", type=int, default=25)

    p_rep = sub.add_parser("reply", help="Reply to a comment thread.")
    p_rep.add_argument("parent_comment_id")
    p_rep.add_argument("text")

    p_utm = sub.add_parser("track-url", help="Print a UTM-tracked aoe2matchup.com URL for YouTube descriptions.")
    p_utm.add_argument("url")
    p_utm.add_argument("--campaign", required=True)
    p_utm.add_argument("--medium", choices=["short", "video", "pinned"], default="short")

    args = parser.parse_args()
    if args.cmd == "track-url":
        print(build_tracked_url(args.url, args.campaign, args.medium))
        return 0

    if args.cmd == "auth":
        creds = get_credentials(interactive=True)
        print("Authorized scopes:", creds.scopes)
        print("Saved token to:", TOKEN_FILE)
        return 0

    creds = get_credentials(interactive=False)
    yt = build("youtube", "v3", credentials=creds)

    if args.cmd == "channel":
        resp = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()
        print(json.dumps(resp.get("items", []), indent=2))
    elif args.cmd == "videos":
        ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
        uploads_id = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        pl = yt.playlistItems().list(part="snippet,contentDetails", playlistId=uploads_id, maxResults=args.limit).execute()
        ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
        if not ids:
            print("[]")
            return 0
        vids = yt.videos().list(part="snippet,status,statistics,contentDetails", id=",".join(ids)).execute()
        print(json.dumps(vids.get("items", []), indent=2))
    elif args.cmd == "upload":
        if not args.video_path.exists():
            raise FileNotFoundError(args.video_path)
        status: dict[str, Any] = {"privacyStatus": "private" if args.publish_at else args.privacy}
        if args.publish_at:
            status["publishAt"] = args.publish_at
        body = {
            "snippet": {
                "title": args.title[:100],
                "description": args.description,
                "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
                "categoryId": args.category_id,
            },
            "status": status,
        }
        media = MediaFileUpload(str(args.video_path), chunksize=-1, resumable=True)
        req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        vid_id = resp["id"]
        if args.thumbnail and args.thumbnail.exists():
            yt.thumbnails().set(videoId=vid_id, media_body=MediaFileUpload(str(args.thumbnail))).execute()
        print(json.dumps({"id": vid_id, "url": f"https://youtu.be/{vid_id}", "status": resp.get("status")}, indent=2))
    elif args.cmd == "update":
        cur = yt.videos().list(part="snippet,status", id=args.video_id).execute()["items"]
        if not cur:
            raise RuntimeError(f"Video not found: {args.video_id}")
        item = cur[0]
        parts = []
        body: dict[str, Any] = {"id": args.video_id}
        if any(x is not None for x in (args.title, args.description, args.tags)):
            snip = dict(item["snippet"])
            if args.title is not None:
                snip["title"] = args.title[:100]
            if args.description is not None:
                snip["description"] = args.description
            if args.tags is not None:
                snip["tags"] = [t.strip() for t in args.tags.split(",") if t.strip()]
            body["snippet"] = {
                k: snip[k] for k in ("title", "description", "categoryId", "tags") if k in snip
            }
            parts.append("snippet")
        if args.privacy is not None:
            body["status"] = {"privacyStatus": args.privacy}
            parts.append("status")
        if parts:
            yt.videos().update(part=",".join(parts), body=body).execute()
        if args.thumbnail and args.thumbnail.exists():
            yt.thumbnails().set(videoId=args.video_id, media_body=MediaFileUpload(str(args.thumbnail))).execute()
        print(json.dumps({"updated": args.video_id, "parts": parts, "thumbnail": bool(args.thumbnail)}, indent=2))
    elif args.cmd == "comments":
        resp = yt.commentThreads().list(
            part="snippet,replies", videoId=args.video_id, maxResults=args.limit, order="relevance"
        ).execute()
        print(json.dumps(resp.get("items", []), indent=2))
    elif args.cmd == "reply":
        resp = yt.comments().insert(
            part="snippet", body={"snippet": {"parentId": args.parent_comment_id, "textOriginal": args.text}}
        ).execute()
        print(json.dumps(resp, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
