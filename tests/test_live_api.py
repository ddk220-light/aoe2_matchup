"""Unit tests for live matches, lobbies, player profiles, replays, and weekly meta."""
from __future__ import annotations

import base64
import json
import zlib
from datetime import datetime, timedelta, timezone

from flask import Flask

from aoe2_api.routes.live import create_blueprint as live_blueprint
from aoe2_api.services.live import (
    LiveService,
    _cached_fetch,
    aggregate_player_matches,
    aggregate_weekly_meta,
    decode_we_blob,
    merge_lobby_events,
    parse_we_advertisements,
)


def test_decode_we_blob_roundtrip():
    raw = "player_slot=1;civ=Britons"
    encoded = base64.b64encode(zlib.compress(raw.encode("utf-8"))).decode("ascii")
    assert decode_we_blob(encoded) == raw
    assert decode_we_blob("not-valid-base64!!!") == ""
    assert decode_we_blob(None) == ""


def test_merge_lobby_events_joins_slots_and_filters_empty():
    events = [
        {
            "type": "lobbyAdded",
            "data": {
                "matchId": 5001,
                "name": "3v3 Arabia Noobs",
                "map": "rm_arabia",
                "mapName": "Arabia",
                "server": "eastus",
                "totalSlotCount": 6,
                "blockedSlotCount": 2,
                "password": False,
            },
        },
        {
            "type": "slotAdded",
            "data": {"matchId": 5001, "slot": 0, "profileId": 111, "name": "Alice", "rating": 1400, "country": "US"},
        },
        {
            "type": "slotAdded",
            "data": {"matchId": 5001, "slot": 1, "profileId": -1, "name": "Closed", "status": "closed"},
        },
        {
            "type": "slotAdded",
            "data": {"matchId": 5001, "slot": 3, "profileId": -1, "name": "AI", "status": "ai"},
        },
        {
            "type": "slotAdded",
            "data": {"matchId": 5001, "slot": 2, "profileId": 222, "name": "Bob", "rating": 1600, "country": "CA", "status": "player"},
        },
    ]
    merged = merge_lobby_events(events)
    assert len(merged) == 1
    lobby = merged[0]
    assert lobby["matchId"] == 5001
    assert lobby["totalSlots"] == 4
    assert lobby["humanCount"] == 2
    assert lobby["aiCount"] == 1
    assert lobby["filledSlots"] == 3
    assert lobby["openSlots"] == 1
    assert lobby["averageRating"] == 1500
    assert lobby["hostName"] == "Alice"
    assert lobby["hostRating"] == 1400
    assert lobby["fillRatio"] == 0.75
    assert [p["name"] for p in lobby["players"]] == ["Alice", "Bob"]
    assert lobby["players"][0]["isHost"] is True
    assert lobby["joinUrl"] == "aoe2de://0/5001"


def test_merge_lobby_events_partial_slot_update_rank_tiers_and_almost_full_sort():
    events = [
        {"type": "lobbyAdded", "data": {"matchId": 6001, "name": "Mostly Full", "mapName": "Arena", "totalSlotCount": 8}},
        {"type": "slotAdded", "data": {"matchId": 6001, "slot": 0, "profileId": 1, "name": "ProHost", "rating": 2100, "rank": 85}},
        # Partial slotUpdated carrying only color/team must NOT delete player
        {"type": "slotUpdated", "data": {"matchId": 6001, "slot": 0, "color": 2, "colorHex": "#FF0000", "team": 1}},
        *[
            {"type": "slotAdded", "data": {"matchId": 6001, "slot": s, "profileId": s + 10, "name": f"P{s}", "rating": 1900, "rank": 400}}
            for s in range(1, 7)
        ],
        {"type": "lobbyAdded", "data": {"matchId": 6002, "name": "Emptyish", "mapName": "Arena", "totalSlotCount": 8}},
        {"type": "slotAdded", "data": {"matchId": 6002, "slot": 0, "profileId": 99, "name": "NewGuy", "rating": 950, "rank": 120000}},
        {"type": "slotAdded", "data": {"matchId": 6002, "slot": 1, "profileId": 98, "name": "NewGuy2", "rating": 980, "rank": 110000}},
        {"type": "lobbyAdded", "data": {"matchId": 6003, "name": "Friends PW", "mapName": "Arena", "totalSlotCount": 2, "password": True}},
        {"type": "slotAdded", "data": {"matchId": 6003, "slot": 0, "profileId": 77, "name": "HostPW", "rating": 1500, "rank": 6000}},
    ]
    merged = merge_lobby_events(events)
    assert [m["matchId"] for m in merged] == [6001, 6002, 6003]
    hot = merged[0]
    assert hot["openSlots"] == 1
    assert hot["hostName"] == "ProHost"
    assert hot["players"][0]["colorHex"] == "#FF0000"
    assert hot["hostRankTier"]["label"] == "Top 100"
    assert hot["lobbyRankTier"]["label"] == "Top 500"
    assert merged[1]["lobbyRankTier"]["label"] == "Casual"
    assert merged[2]["hostRankTier"]["label"] == "Top 10K"


def test_parse_we_advertisements_joins_avatars():
    payload = {
        "matches": [
            {
                "id": 999,
                "description": "Test Room",
                "mapname": "Arabia",
                "maxplayers": 4,
                "passwordprotected": 1,
                "relayserver_region": "ukwest",
                "matchmembers": [
                    {"profile_id": 42, "ranking": 1500, "teamid": 0},
                    {"profile_id": -1, "ranking": -1, "teamid": -1},
                ],
            }
        ],
        "avatars": [{"profile_id": 42, "alias": "HostGuy", "country": "gb"}],
    }
    res = parse_we_advertisements(payload)
    assert len(res) == 1
    assert res[0]["password"] is True
    assert res[0]["openSlots"] == 3
    assert res[0]["players"][0]["name"] == "HostGuy"


def test_sqlite_cache_hit_and_stale_fallback(tmp_path):
    db_path = tmp_path / "live_cache.db"
    calls = {"n": 0}

    def ok_loader():
        calls["n"] += 1
        return {"value": calls["n"]}

    data1, meta1 = _cached_fetch("k1", 60, 300, ok_loader, db_path=db_path)
    assert data1 == {"value": 1}
    assert meta1["cached"] is False

    data2, meta2 = _cached_fetch("k1", 60, 300, ok_loader, db_path=db_path)
    assert data2 == {"value": 1}
    assert meta2["cached"] is True
    assert calls["n"] == 1

    def fail_loader():
        raise RuntimeError("upstream down")

    data3, meta3 = _cached_fetch("k1", 0, 300, fail_loader, force_refresh=True, db_path=db_path)
    assert data3 == {"value": 1}
    assert meta3["stale"] is True
    assert "upstream down" in meta3["warning"]


def test_aggregate_player_matches_90d_window():
    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    recent_a = (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent_b = (now - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = (now - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%SZ")

    matches = [
        {
            "matchId": 1,
            "started": recent_a,
            "finished": (now - timedelta(days=2) + timedelta(minutes=25)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "leaderboardId": "rm_1v1",
            "map": "rm_arabia",
            "mapName": "Arabia",
            "teams": [
                {"players": [{"profileId": 100, "name": "Me", "civ": "franks", "civName": "Franks", "rating": 1500, "ratingDiff": 15, "won": True}]},
                {"players": [{"profileId": 200, "name": "Foe", "civ": "britons", "civName": "Britons", "rating": 1490, "ratingDiff": -15, "won": False}]},
            ],
        },
        {
            "matchId": 2,
            "started": recent_b,
            "finished": (now - timedelta(days=10) + timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "leaderboardId": "rm_1v1",
            "map": "rm_arena",
            "mapName": "Arena",
            "teams": [
                {"players": [{"profileId": 100, "name": "Me", "civ": "franks", "civName": "Franks", "rating": 1485, "ratingDiff": -12, "won": False}]},
                {"players": [{"profileId": 200, "name": "Foe", "civ": "mayans", "civName": "Mayans", "rating": 1510, "ratingDiff": 12, "won": True}]},
            ],
        },
        {
            "matchId": 3,
            "started": old,
            "finished": None,
            "leaderboardId": "rm_1v1",
            "map": "rm_arabia",
            "mapName": "Arabia",
            "teams": [
                {"players": [{"profileId": 100, "name": "Me", "civ": "turks", "civName": "Turks", "rating": 1400, "won": True}]},
                {"players": [{"profileId": 300, "name": "OldFoe", "civ": "huns", "civName": "Huns", "rating": 1400, "won": False}]},
            ],
        },
    ]

    agg = aggregate_player_matches(matches, 100, days=90, now_dt=now, civ_lookup={"franks": "franks", "britons": "britons"})
    assert agg["olderFallback"] is False
    assert agg["summary"]["games"] == 2
    assert agg["summary"]["wins"] == 1
    assert agg["summary"]["losses"] == 1
    assert agg["summary"]["winRate"] == 50.0
    assert agg["summary"]["form"] == ["W", "L"]
    assert agg["favoriteCivs"][0]["civName"] == "Franks"
    assert agg["favoriteCivs"][0]["civSlug"] == "franks"
    assert agg["topOpponents"][0]["name"] == "Foe"
    assert agg["matches"][0]["advisorUrl"] == "/matchup-advisor?left=Franks&right=Britons"


def test_aggregate_weekly_meta_dedups_and_brackets():
    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    recent = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    match_hi = {
        "matchId": 10,
        "started": recent,
        "finished": (now - timedelta(days=1) + timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "leaderboardId": "rm_1v1",
        "map": "rm_arabia",
        "mapName": "Arabia",
        "teams": [
            {"players": [{"profileId": 1, "civ": "franks", "civName": "Franks", "rating": 1800, "won": True}]},
            {"players": [{"profileId": 2, "civ": "mayans", "civName": "Mayans", "rating": 1820, "won": False}]},
        ],
    }
    match_lo = {
        "matchId": 11,
        "started": recent,
        "finished": (now - timedelta(days=1) + timedelta(minutes=40)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "leaderboardId": "rm_1v1",
        "map": "rm_arena",
        "mapName": "Arena",
        "teams": [
            {"players": [{"profileId": 3, "civ": "turks", "civName": "Turks", "rating": 1000, "won": True}]},
            {"players": [{"profileId": 4, "civ": "goths", "civName": "Goths", "rating": 980, "won": False}]},
        ],
    }
    report = aggregate_weekly_meta([match_hi, match_hi, match_lo], days=7, now_dt=now, civ_lookup={"franks": "franks"}, roster_size=56)
    assert report["matchesSampled"] == 2
    assert report["distinctCivsPlayed"] == 4
    assert report["brackets"]["1600+"]["matchesSampled"] == 1
    assert report["brackets"]["under_1200"]["matchesSampled"] == 1
    assert report["brackets"]["1200_1600"]["matchesSampled"] == 0


def test_build_civ_lookup_aliases_maya_and_inca():
    from aoe2_api.services.live import _build_civ_lookup
    lookup = _build_civ_lookup(["Mayans", "Incas", "Franks"])
    assert lookup["maya"] == "mayans"
    assert lookup["inca"] == "incas"
    assert lookup["franks"] == "franks"


def test_custom_scenario_ungrouped_30d_catalog_and_noob_ai_filters():
    from aoe2_api.services.custom_scenarios import (
        build_mods_url,
        build_monthly_custom_snapshot,
        classify_catalog_entry,
        is_vs_ai_lobby,
        merge_open_lobby_hub,
        noob_friendly_reason,
    )

    # Zero grouping across distinct custom scenarios & custom maps
    s1 = classify_catalog_entry({"mapName": "CBA_=Req=_V329 (Scenario)"})
    s2 = classify_catalog_entry({"mapName": "CBA 6X v2026_2_7 Team (Scenario)"})
    s3 = classify_catalog_entry({"mapName": "CBA Hero 4v4 2026 v3 (Scenario)"})
    assert s1[2] == s2[2] == s3[2] == "scenario"
    assert len({s1[0], s2[0], s3[0]}) == 3

    m1 = classify_catalog_entry({"mapName": "Rage Forest 2026 (Custom)"})
    m2 = classify_catalog_entry({"mapName": "Rage Forest 2026 Christmas (Custom)"})
    assert m1[2] == m2[2] == "custom_map"
    assert m1[0] != m2[0]

    assert classify_catalog_entry({"mapName": "QS Black Forest"}) == ("standard-black-forest", "Black Forest", "standard")
    assert "ageofempires.com/mods/?q=" in build_mods_url("CBA 6X v2026_2_7 Team")
    assert "&game=2" in build_mods_url("Rage Forest 2026")

    # vs AI & Noob Friendly rules (negative exclusions always win)
    assert is_vs_ai_lobby({"name": "Chill 4v4", "aiCount": 2}) is True
    assert is_vs_ai_lobby({"name": "Noobs vs AI 400p", "aiCount": 0}) is True
    assert noob_friendly_reason({"name": "BF 4v4 noobs welcome"}) == "Noob Friendly"
    assert noob_friendly_reason({"name": "CBA 6X NO NOOBS", "averageRating": 900, "aiCount": 2}) is None
    assert noob_friendly_reason({"name": "4v4 Arena", "averageRating": 1020, "avgRank": 95000}) == "Beginner Elo"
    assert noob_friendly_reason({"name": "4v4 Arena", "averageRating": 1500, "avgRank": 5000}) is None

    now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
    recent_20d = (now - timedelta(days=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old_45d = (now - timedelta(days=45)).strftime("%Y-%m-%dT%H:%M:%SZ")
    sample = [
        {"matchId": 1, "started": recent_20d, "leaderboardId": "unranked", "mapName": "Unique Map Alpha (Scenario)"},
        {"matchId": 2, "started": recent_20d, "leaderboardId": "unranked", "mapName": "Unique Map Beta (Custom)"},
        {"matchId": 3, "started": old_45d, "leaderboardId": "unranked", "mapName": "Too Old (Scenario)"},
    ]
    snap = build_monthly_custom_snapshot(sample, now_dt=now, days=30)
    assert snap["sampledUnrankedMatches30d"] == 2
    assert "scenario-unique-map-alpha" in snap["itemsBySlug"]
    assert "custom-unique-map-beta" in snap["itemsBySlug"]
    assert "scenario-too-old" not in snap["itemsBySlug"]

    hub = merge_open_lobby_hub(
        snap,
        open_lobbies=[
            {"matchId": 10, "name": "Noobs vs AI", "mapName": "Arena", "openSlots": 2, "filledSlots": 6, "totalSlots": 8, "fillRatio": 0.75, "aiCount": 4, "password": False, "averageRating": 980},
            {"matchId": 11, "name": "Private PW", "mapName": "Arena", "openSlots": 1, "filledSlots": 7, "totalSlots": 8, "fillRatio": 0.875, "aiCount": 0, "password": True, "averageRating": 1200},
            {"matchId": 12, "name": "CBA 6x 7/8", "mapName": "CBA 6X v2026_2_7 Team (Scenario)", "openSlots": 1, "filledSlots": 7, "totalSlots": 8, "fillRatio": 0.875, "aiCount": 0, "password": False, "averageRating": 1400},
        ],
        no_password=True,
    )
    assert hub["counts"]["hiddenPasswordCount"] == 1
    assert hub["counts"]["totalJoinableOpen"] == 2
    assert hub["counts"]["noobOpen"] == 1
    assert hub["counts"]["noobVsAiOpen"] == 1
    assert hub["noobLobbies"][0]["matchId"] == 10


def test_custom_scenarios_blueprint_route():
    class StubService(LiveService):
        def get_custom_scenarios_hub(self, **kwargs):
            return {"sampledUnrankedMatches30d": 500, "categories": [{"rank": 1, "slug": "cba", "title": "CBA"}]}

    app = Flask(__name__)
    app.register_blueprint(live_blueprint(StubService()))
    client = app.test_client()
    r = client.get("/api/live/custom-scenarios?kind=scenario")
    assert r.status_code == 200
    assert r.get_json()["categories"][0]["slug"] == "cba"


def test_cron_refresh_auth_and_snapshot_seed(monkeypatch):
    from aoe2_api.services.snapshot_store import load_seed_catalog

    seed = load_seed_catalog()
    assert seed is not None
    assert isinstance(seed.get("itemsBySlug"), dict)
    assert len(seed["itemsBySlug"]) > 50

    class StubService(LiveService):
        def refresh_shared_snapshots(self, *, mode="lobbies"):
            return {"ok": True, "mode": mode, "openLobbies": 12, "blobWritten": []}

    app = Flask(__name__)
    app.register_blueprint(live_blueprint(StubService()))
    client = app.test_client()

    monkeypatch.setenv("CRON_SECRET", "super-secret-test-token")
    assert client.post("/api/live/cron/refresh").status_code == 401
    assert client.post("/api/live/cron/refresh", headers={"Authorization": "Bearer wrong"}).status_code == 401
    ok = client.post(
        "/api/live/cron/refresh?mode=lobbies",
        headers={"Authorization": "Bearer super-secret-test-token"},
    )
    assert ok.status_code == 200
    assert ok.get_json()["ok"] is True


def test_sitemap_includes_live_page():
    from scripts.migration.site import sitemap
    xml = sitemap.sitemap_xml()
    assert "<loc>https://aoe2matchup.com/live</loc>" in xml


def test_live_blueprint_routes_with_stub_service():
    class StubService(LiveService):
        def get_overview(self):
            return {"kpis": {"liveMatches": 12}, "matches": [], "topCivs7d": [], "topMaps7d": []}

        def get_ongoing_matches(self, **kwargs):
            return {"summary": {"totalMatches": 1}, "filteredCount": 1, "matches": [{"matchId": 1}], "cache": {}}

        def get_open_lobbies(self, **kwargs):
            return {"summary": {"totalLobbies": 2}, "filteredCount": 2, "lobbies": [], "cache": {}}

        def search_players(self, query):
            return {"query": query, "profiles": [{"profileId": 196240, "name": "TheViper"}]}

        def get_player_bundle(self, profile_id, *, days=90):
            return {"profile": {"profileId": profile_id, "name": "TheViper"}, "recent90d": {"windowDays": days}}

        def get_weekly_meta(self, *, force_refresh=False):
            return {"matchesSampled": 100, "distinctCivsPlayed": 50, "brackets": {"all": {"civs": [], "maps": []}}}

        def check_replay_status(self, match_id, profile_id):
            if match_id == 777:
                return {"available": True, "downloadUrl": "https://example.com/rep.zip"}
            return {"available": False, "downloadUrl": None, "message": "Expired"}

    app = Flask(__name__)
    app.register_blueprint(live_blueprint(StubService()))
    client = app.test_client()

    assert client.get("/api/live/overview").get_json()["kpis"]["liveMatches"] == 12
    assert client.get("/api/live/matches?leaderboard=rm_1v1").status_code == 200
    assert client.get("/api/live/lobbies").status_code == 200
    assert client.get("/api/live/players/search?q=viper").get_json()["profiles"][0]["profileId"] == 196240
    assert client.get("/api/live/players/196240?days=90").get_json()["recent90d"]["windowDays"] == 90
    assert client.get("/api/live/meta").get_json()["distinctCivsPlayed"] == 50
    assert client.get("/api/live/replay-check/777/196240").get_json()["available"] is True
    dl_ok = client.get("/api/live/replay/777/196240")
    assert dl_ok.status_code == 302
    assert dl_ok.headers["Location"] == "https://example.com/rep.zip"
    assert client.get("/api/live/replay/888/196240").status_code == 404
