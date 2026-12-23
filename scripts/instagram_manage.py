#!/usr/bin/env python3
"""Manage @aoe2matchup Instagram Reels, Insights, and Comments via Meta Graph API.

Reads credentials from environment variables (`IG_ACCESS_TOKEN`, `IG_USER_ID`)
with fallback to `~/.config/aoe2matchup/instagram-api.json`. Zero browser usage.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = Path.home() / ".config" / "aoe2matchup" / "instagram-api.json"
GRAPH_BASE = "https://graph.facebook.com/v21.0"


def load_credentials(config_path: Path = DEFAULT_CONFIG) -> tuple[str, str]:
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    if token and ig_user_id:
        return token, ig_user_id
    if not config_path.exists():
        raise FileNotFoundError(
            f"Missing IG_ACCESS_TOKEN/IG_USER_ID env vars and config file {config_path}"
        )
    data = json.loads(config_path.read_text(encoding="utf-8"))
    token = token or str(data.get("access_token") or "").strip()
    ig_user_id = ig_user_id or str(data.get("ig_user_id") or "").strip()
    if not token or not ig_user_id:
        raise ValueError("Instagram credentials require access_token and ig_user_id")
    return token, ig_user_id


def _graph(
    path: str,
    token: str,
    *,
    method: str = "GET",
    params: dict[str, Any] | None = None,
    form: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = f"{GRAPH_BASE}/{path.lstrip('/')}"
    if method == "GET":
        q = dict(params or {})
        q["access_token"] = token
        url = f"{url}?{urllib.parse.urlencode(q)}"
        req = urllib.request.Request(url, method="GET")
    else:
        body_dict = dict(form or {})
        body_dict["access_token"] = token
        data = urllib.parse.urlencode(body_dict).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method=method,
        )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            parsed = json.loads(raw) if raw else {}
            if isinstance(parsed, dict) and isinstance(parsed.get("paging"), dict):
                parsed["paging"].pop("next", None)
                parsed["paging"].pop("previous", None)
            return parsed
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        hint = ""
        if '"code":190' in body or '"code": 190' in body:
            hint = " (Token invalidated — regenerate in Meta Business Settings.)"
        raise RuntimeError(f"HTTP {exc.code} on {method} {path}: {body}{hint}") from exc


def build_tracked_url(url: str, campaign: str, medium: str = "reel") -> str:
    """Attach clean UTM parameters for GA4 attribution."""
    parsed = urllib.parse.urlparse(url)
    q = urllib.parse.parse_qs(parsed.query, keep_blank_values=True)
    q["utm_source"] = ["instagram"]
    q["utm_medium"] = [medium]
    q["utm_campaign"] = [campaign]
    return urllib.parse.urlunparse(parsed._replace(query=urllib.parse.urlencode(q, doseq=True)))


def main() -> int:
    parser = argparse.ArgumentParser(description="Instagram Graph API manager for @aoe2matchup")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("profile", help="Show account profile & follower count.")

    p_posts = sub.add_parser("posts", help="List recent posts/Reels.")
    p_posts.add_argument("--limit", type=int, default=15)

    p_ins = sub.add_parser("insights", help="Read per-post Insights (views/reach/likes/comments/shares/saved).")
    p_ins.add_argument("media_id")

    p_com = sub.add_parser("comments", help="List comments on a post/Reel.")
    p_com.add_argument("media_id")
    p_com.add_argument("--limit", type=int, default=25)

    p_rep = sub.add_parser("reply", help="Reply to an Instagram comment.")
    p_rep.add_argument("comment_id")
    p_rep.add_argument("message")

    p_hide = sub.add_parser("hide", help="Hide or unhide a comment.")
    p_hide.add_argument("comment_id")
    p_hide.add_argument("--unhide", action="store_true")

    p_toggle = sub.add_parser("set-comments", help="Enable or disable comments on a post/Reel.")
    p_toggle.add_argument("media_id")
    p_toggle.add_argument("enabled", choices=["true", "false"])

    p_utm = sub.add_parser("track-url", help="Print a UTM-tracked aoe2matchup.com URL for captions/bio.")
    p_utm.add_argument("url")
    p_utm.add_argument("--campaign", required=True)

    args = parser.parse_args()
    if args.cmd == "track-url":
        print(build_tracked_url(args.url, args.campaign))
        return 0

    token, ig_id = load_credentials(args.config)

    if args.cmd == "profile":
        data = _graph(ig_id, token, params={"fields": "id,username,name,followers_count,media_count,website"})
        print(json.dumps(data, indent=2))
    elif args.cmd == "posts":
        data = _graph(
            f"{ig_id}/media",
            token,
            params={
                "fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
                "limit": args.limit,
            },
        )
        print(json.dumps(data, indent=2))
    elif args.cmd == "insights":
        # v21+ unified metrics; fallback gracefully if a post type doesn't support one metric
        for metric_set in (
            "views,reach,likes,comments,shares,saved,total_interactions",
            "reach,likes,comments,shares,saved,total_interactions",
        ):
            try:
                data = _graph(f"{args.media_id}/insights", token, params={"metric": metric_set})
                print(json.dumps(data, indent=2))
                return 0
            except RuntimeError as exc:
                last_err = exc
        raise last_err
    elif args.cmd == "comments":
        data = _graph(
            f"{args.media_id}/comments",
            token,
            params={
                "fields": "id,text,username,timestamp,like_count,hidden,replies{id,text,username,timestamp}",
                "limit": args.limit,
            },
        )
        print(json.dumps(data, indent=2))
    elif args.cmd == "reply":
        data = _graph(f"{args.comment_id}/replies", token, method="POST", form={"message": args.message})
        print(json.dumps(data, indent=2))
    elif args.cmd == "hide":
        data = _graph(args.comment_id, token, method="POST", form={"hide": "false" if args.unhide else "true"})
        print(json.dumps(data, indent=2))
    elif args.cmd == "set-comments":
        data = _graph(args.media_id, token, method="POST", form={"comment_enabled": args.enabled})
        print(json.dumps(data, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
