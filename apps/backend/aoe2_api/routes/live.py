"""Live matches, open lobbies, player profiles, replays, and weekly meta routes."""
from __future__ import annotations

import hmac
import os

from flask import Blueprint, jsonify, redirect, request

from ..services.live import LiveService


def create_blueprint(live_service: LiveService) -> Blueprint:
    bp = Blueprint("live", __name__)

    @bp.get("/api/live/overview")
    def api_live_overview():
        try:
            return jsonify(live_service.get_overview())
        except Exception as exc:
            return jsonify(error="Unable to fetch live overview right now.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/matches")
    def api_live_matches():
        leaderboard = request.args.get("leaderboard", "all")
        query = request.args.get("q", "")
        verified_only = request.args.get("verified", "").lower() in {"1", "true", "yes"}
        sort = request.args.get("sort", "elo")
        force = request.args.get("refresh", "").lower() in {"1", "true"}
        try:
            limit = int(request.args.get("limit", "200"))
        except ValueError:
            limit = 200
        try:
            return jsonify(
                live_service.get_ongoing_matches(
                    leaderboard=leaderboard,
                    query=query,
                    verified_only=verified_only,
                    sort=sort,
                    limit=limit,
                    force_refresh=force,
                )
            )
        except Exception as exc:
            return jsonify(error="Unable to fetch ongoing matches.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/lobbies")
    def api_live_lobbies():
        query = request.args.get("q", "")
        open_only = request.args.get("open_only", "1").lower() not in {"0", "false", "no"}
        no_password = request.args.get("no_password", "").lower() in {"1", "true", "yes"}
        server = request.args.get("server", "")
        force = request.args.get("refresh", "").lower() in {"1", "true"}
        try:
            limit = int(request.args.get("limit", "200"))
        except ValueError:
            limit = 200
        try:
            return jsonify(
                live_service.get_open_lobbies(
                    query=query,
                    open_only=open_only,
                    no_password=no_password,
                    server=server,
                    limit=limit,
                    force_refresh=force,
                )
            )
        except Exception as exc:
            return jsonify(error="Unable to fetch open lobbies.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/players/search")
    def api_live_players_search():
        query = request.args.get("q", "")
        try:
            return jsonify(live_service.search_players(query))
        except Exception as exc:
            return jsonify(error="Unable to search players.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/players/<int:profile_id>")
    def api_live_player(profile_id: int):
        if profile_id <= 0:
            return jsonify(error="Invalid profile ID."), 400
        try:
            days = int(request.args.get("days", "90"))
        except ValueError:
            days = 90
        try:
            return jsonify(live_service.get_player_bundle(profile_id, days=days))
        except Exception as exc:
            return jsonify(error=f"Unable to load player profile {profile_id}.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/meta")
    def api_live_meta():
        force = request.args.get("refresh", "").lower() in {"1", "true"}
        try:
            return jsonify(live_service.get_weekly_meta(force_refresh=force))
        except Exception as exc:
            return jsonify(error="Unable to load weekly meta report.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/custom-scenarios")
    def api_live_custom_scenarios():
        kind = request.args.get("kind", "all")
        vs_ai = request.args.get("vs_ai", "all")
        no_password = request.args.get("no_password", "1").lower() not in {"0", "false", "no"}
        open_only = request.args.get("open_only", "").lower() in {"1", "true", "yes"}
        query = request.args.get("q", "")
        force = request.args.get("refresh", "").lower() in {"1", "true"}
        try:
            limit = int(request.args.get("limit", "200"))
        except ValueError:
            limit = 200
        try:
            return jsonify(
                live_service.get_custom_scenarios_hub(
                    kind=kind,
                    vs_ai=vs_ai,
                    no_password=no_password,
                    open_only=open_only,
                    query=query,
                    limit=limit,
                    force_refresh=force,
                )
            )
        except Exception as exc:
            return jsonify(error="Unable to load custom scenarios hub.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/replay-check/<int:match_id>/<int:profile_id>")
    def api_live_replay_check(match_id: int, profile_id: int):
        if match_id <= 0 or profile_id <= 0:
            return jsonify(error="Invalid match or profile ID."), 400
        try:
            return jsonify(live_service.check_replay_status(match_id, profile_id))
        except Exception as exc:
            return jsonify(error="Replay availability check failed.", detail=str(exc)[:200]), 502

    @bp.get("/api/live/replay/<int:match_id>/<int:profile_id>")
    def api_live_replay_download(match_id: int, profile_id: int):
        if match_id <= 0 or profile_id <= 0:
            return jsonify(error="Invalid match or profile ID."), 400
        status = live_service.check_replay_status(match_id, profile_id)
        if status.get("available") and status.get("downloadUrl"):
            return redirect(status["downloadUrl"], code=302)
        return jsonify(
            available=False,
            matchId=match_id,
            profileId=profile_id,
            error=status.get("message") or "Replay unavailable.",
        ), 404

    @bp.route("/api/live/cron/refresh", methods=["GET", "POST"])
    def api_live_cron_refresh():
        secret = os.environ.get("CRON_SECRET", "").strip()
        auth = request.headers.get("Authorization", "")
        expected = f"Bearer {secret}"
        if not secret or not hmac.compare_digest(auth, expected):
            return jsonify(error="Unauthorized"), 401
        mode = request.args.get("mode", "lobbies")
        if mode not in {"lobbies", "catalog", "all"}:
            return jsonify(error="Invalid mode. Use lobbies, catalog, or all."), 400
        try:
            return jsonify(live_service.refresh_shared_snapshots(mode=mode))
        except Exception as exc:
            return jsonify(error="Snapshot refresh failed.", detail=str(exc)[:200]), 502

    return bp
