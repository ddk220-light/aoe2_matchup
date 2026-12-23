"""Live AoE2:DE matches, open lobbies, player profiles, replays, and weekly meta.

Uses Python stdlib only (no extra dependencies) backed by a local SQLite WAL TTL
cache so repeat requests return in milliseconds and never hammer upstream APIs.
"""
from __future__ import annotations

import base64
import json
import os
import socket
import sqlite3
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

A2C_API = "https://data.aoe2companion.com/api"
A2C_WS_HOST = "socket.aoe2companion.com"
WE_API = "https://aoe-api.worldsedgelink.com/community"
REPLAY_SHORT = "https://aoe.ms/replay/"
USER_AGENT = "aoe2matchup-live/1.0 (+https://aoe2matchup.com)"

# Cache TTLs (seconds)
TTL_ONGOING = 30
TTL_LOBBIES = 30
TTL_LEADERBOARD = 600
TTL_SEARCH = 300
TTL_PROFILE = 300
TTL_MATCHES = 300
TTL_META = 21600  # 6 hours
TTL_REPLAY_CHECK = 3600  # 1 hour
STALE_MAX_LIVE = 600
STALE_MAX_SLOW = 86400

LEADERBOARD_LABELS = {
    "rm_1v1": "RM 1v1",
    "rm_team": "RM Team",
    "ew_1v1": "EW 1v1",
    "ew_team": "EW Team",
    "rm_1v1_console": "RM 1v1 (Console)",
    "rm_team_console": "RM Team (Console)",
    "ew_1v1_console": "EW 1v1 (Console)",
    "ew_team_console": "EW Team (Console)",
    "qp_rm_1v1": "Quick Play 1v1",
    "qp_rm_team": "Quick Play Team",
    "unranked": "Unranked",
}
RANKED_LADDERS = {"rm_1v1", "rm_team", "ew_1v1", "ew_team", "rm_1v1_console", "rm_team_console"}

SERVER_LABELS = {
    "ukwest": "UK West",
    "westeurope": "West Europe",
    "northeurope": "North Europe",
    "eastus": "US East",
    "eastus2": "US East 2",
    "westus": "US West",
    "westus2": "US West 2",
    "westus3": "US West 3",
    "brazilsouth": "Brazil",
    "southeastasia": "SE Asia",
    "eastasia": "East Asia",
    "koreacentral": "Korea",
    "japaneast": "Japan",
    "india": "India",
    "centralindia": "India",
    "australiasoutheast": "Australia",
    "southafricanorth": "South Africa",
}

SERVER_REGIONS = {
    "ukwest": "Europe",
    "westeurope": "Europe",
    "northeurope": "Europe",
    "eastus": "Americas",
    "eastus2": "Americas",
    "westus": "Americas",
    "westus2": "Americas",
    "westus3": "Americas",
    "brazilsouth": "Americas",
    "southeastasia": "Asia",
    "eastasia": "Asia",
    "koreacentral": "Asia",
    "japaneast": "Asia",
    "india": "Asia",
    "centralindia": "Asia",
    "australiasoutheast": "Oceania",
    "southafricanorth": "Africa",
}

# Featured pros for quick lookup on the Players tab
FEATURED_PLAYERS = [
    {"profileId": 196240, "name": "TheViper", "country": "no"},
    {"profileId": 199325, "name": "Hera", "country": "ca"},
    {"profileId": 212721, "name": "TAG_Sitaux", "country": "fr"},
    {"profileId": 197964, "name": "Yo", "country": "cn"},
    {"profileId": 459658, "name": "Liereyy", "country": "at"},
    {"profileId": 208962, "name": "DauT", "country": "rs"},
]

_CACHE_LOCK = threading.Lock()


def _cache_db_path() -> Path:
    """Resolve SQLite cache path outside sealed runtime/ so rebuilds keep warm cache."""
    override = os.environ.get("AOE2_LIVE_CACHE_DB")
    if override:
        path = Path(override)
    elif os.environ.get("VERCEL"):
        path = Path("/tmp/aoe2_live_cache.db")
    else:
        here = Path(__file__).resolve()
        # If running from apps/backend/runtime/apps/backend/aoe2_api/services/live.py,
        # place cache at <workspace>/data/local/live_cache.db.
        parts = here.parts
        workspace: Path | None = None
        if "runtime" in parts:
            idx = parts.index("runtime")
            if idx >= 2 and parts[idx - 1] == "backend" and parts[idx - 2] == "apps":
                workspace = Path(*parts[: idx - 2])
        if workspace is None:
            # Source checkout: apps/backend/aoe2_api/services/live.py -> parents[4] is repo root
            workspace = here.parents[4]
        path = workspace / "data" / "local" / "live_cache.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _open_cache_db(path: Path | None = None) -> sqlite3.Connection:
    db_path = path or _cache_db_path()
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS http_cache (
            cache_key TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            fetched_at REAL NOT NULL,
            expires_at REAL NOT NULL
        )
        """
    )
    return conn


def _cached_fetch(
    key: str,
    ttl_seconds: float,
    stale_max_seconds: float,
    loader_fn: Callable[[], Any],
    *,
    force_refresh: bool = False,
    db_path: Path | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Read/write JSON payload in SQLite with TTL and stale-on-error fallback."""
    now = time.time()
    cached_row = None
    with _CACHE_LOCK:
        conn = _open_cache_db(db_path)
        try:
            cached_row = conn.execute(
                "SELECT payload_json, fetched_at, expires_at FROM http_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
        finally:
            conn.close()

    if cached_row and not force_refresh:
        raw_json, fetched_at, expires_at = cached_row
        if now < expires_at:
            return json.loads(raw_json), {
                "cached": True,
                "stale": False,
                "fetchedAt": _iso_from_ts(fetched_at),
                "ageSec": max(0, int(now - fetched_at)),
            }

    try:
        data = loader_fn()
    except Exception as exc:
        if cached_row:
            raw_json, fetched_at, _ = cached_row
            if (now - fetched_at) <= stale_max_seconds:
                return json.loads(raw_json), {
                    "cached": True,
                    "stale": True,
                    "fetchedAt": _iso_from_ts(fetched_at),
                    "ageSec": max(0, int(now - fetched_at)),
                    "warning": str(exc)[:200],
                }
        raise

    fetched_ts = time.time()
    encoded = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    with _CACHE_LOCK:
        conn = _open_cache_db(db_path)
        try:
            conn.execute(
                """
                INSERT INTO http_cache (cache_key, payload_json, fetched_at, expires_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    payload_json = excluded.payload_json,
                    fetched_at = excluded.fetched_at,
                    expires_at = excluded.expires_at
                """,
                (key, encoded, fetched_ts, fetched_ts + ttl_seconds),
            )
            conn.commit()
        finally:
            conn.close()
    return data, {
        "cached": False,
        "stale": False,
        "fetchedAt": _iso_from_ts(fetched_ts),
        "ageSec": 0,
    }


def _iso_from_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        if value.endswith("Z"):
            return datetime.fromisoformat(value[:-1] + "+00:00")
        dt = datetime.fromisoformat(value)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _http_get_json(url: str, timeout: float = 15.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _ws_send_frame(sock: ssl.SSLSocket, opcode: int, payload: bytes) -> None:
    """Send a masked RFC 6455 client frame."""
    mask = os.urandom(4)
    header = bytearray([0x80 | (opcode & 0x0F)])
    n = len(payload)
    if n < 126:
        header.append(0x80 | n)
    elif n < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack("!Q", n))
    header.extend(mask)
    masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
    sock.sendall(bytes(header) + masked)


def fetch_ws_snapshot(handler: str, timeout: float = 12.0) -> list[dict[str, Any]]:
    """Connect to AoE2Companion WS, read initial JSON snapshot frame(s), and close."""
    ctx = ssl.create_default_context()
    raw = socket.create_connection((A2C_WS_HOST, 443), timeout=timeout)
    sock = ctx.wrap_socket(raw, server_hostname=A2C_WS_HOST)
    try:
        sock.settimeout(timeout)
        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET /listen?handler={urllib.parse.quote(handler)} HTTP/1.1\r\n"
            f"Host: {A2C_WS_HOST}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"User-Agent: {USER_AGENT}\r\n\r\n"
        )
        sock.sendall(handshake.encode("ascii"))

        buf = bytearray()
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError(f"WebSocket closed before handshake for {handler}")
            buf.extend(chunk)
        header_end = buf.index(b"\r\n\r\n")
        status_line = bytes(buf[:header_end]).splitlines()[0].decode("ascii", errors="replace")
        if " 101 " not in status_line:
            raise RuntimeError(f"Unexpected WebSocket status for {handler}: {status_line}")
        del buf[: header_end + 4]

        def _recv_exact(need: int) -> None:
            while len(buf) < need:
                chunk = sock.recv(65536)
                if not chunk:
                    raise RuntimeError(f"WebSocket stream truncated for {handler}")
                buf.extend(chunk)

        def _read_message() -> str | None:
            msg = bytearray()
            while True:
                _recv_exact(2)
                b0, b1 = buf[0], buf[1]
                fin = (b0 & 0x80) != 0
                opcode = b0 & 0x0F
                masked = (b1 & 0x80) != 0
                length = b1 & 0x7F
                idx = 2
                if length == 126:
                    _recv_exact(4)
                    length = struct.unpack("!H", bytes(buf[2:4]))[0]
                    idx = 4
                elif length == 127:
                    _recv_exact(10)
                    length = struct.unpack("!Q", bytes(buf[2:10]))[0]
                    idx = 10
                mask_key = b""
                if masked:
                    _recv_exact(idx + 4)
                    mask_key = bytes(buf[idx : idx + 4])
                    idx += 4
                _recv_exact(idx + length)
                payload = bytes(buf[idx : idx + length])
                del buf[: idx + length]
                if masked:
                    payload = bytes(b ^ mask_key[i & 3] for i, b in enumerate(payload))

                if opcode == 0x9:  # Ping
                    _ws_send_frame(sock, 0xA, payload)
                    continue
                if opcode == 0xA:  # Pong
                    continue
                if opcode == 0x8:  # Close
                    return None
                if opcode in (0x1, 0x2, 0x0):
                    msg.extend(payload)
                    if fin:
                        return msg.decode("utf-8", errors="replace")

        events: list[dict[str, Any]] = []
        first = _read_message()
        if first:
            parsed = json.loads(first)
            if isinstance(parsed, list):
                events.extend(parsed)
        # For lobbies, the first burst sometimes streams remaining rooms right after.
        if handler == "lobbies":
            sock.settimeout(1.2)
            for _ in range(3):
                try:
                    nxt = _read_message()
                    if not nxt:
                        break
                    parsed = json.loads(nxt)
                    if isinstance(parsed, list):
                        events.extend(parsed)
                except (socket.timeout, TimeoutError, json.JSONDecodeError):
                    break
        try:
            _ws_send_frame(sock, 0x8, b"")
        except OSError:
            pass
        return events
    finally:
        try:
            sock.close()
        except OSError:
            pass


def decode_we_blob(blob: str | None) -> str:
    """Decode World's Edge base64+zlib fields (slotinfo / options)."""
    if not blob:
        return ""
    try:
        return zlib.decompress(base64.b64decode(blob)).decode("utf-8", errors="replace")
    except Exception:
        return ""


def rank_tier_for(rank: int | None, rating: int | None = None) -> dict[str, str] | None:
    """Bucket a global leaderboard rank (or Elo fallback) into a glanceable tier pill."""
    if isinstance(rank, (int, float)) and rank > 0:
        r = int(rank)
        if r <= 100:
            return {"key": "top100", "label": "Top 100"}
        if r <= 500:
            return {"key": "top500", "label": "Top 500"}
        if r <= 1000:
            return {"key": "top1k", "label": "Top 1K"}
        if r <= 5000:
            return {"key": "top5k", "label": "Top 5K"}
        if r <= 10000:
            return {"key": "top10k", "label": "Top 10K"}
        if r <= 25000:
            return {"key": "top25k", "label": "Top 25K"}
        return {"key": "casual", "label": "Casual"}
    if isinstance(rating, (int, float)) and rating > 0:
        elo = int(rating)
        if elo >= 1800:
            return {"key": "top1k", "label": "High Elo"}
        if elo >= 1400:
            return {"key": "top10k", "label": "Mid-High"}
        if elo <= 1120:
            return {"key": "beginner", "label": "Beginner"}
        return {"key": "casual", "label": "Casual"}
    return None


def merge_lobby_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Combine AoE2Companion `lobbyAdded`, `slotAdded`, and partial `slotUpdated` events."""
    lobbies_by_id: dict[int, dict[str, Any]] = {}
    slots_by_match: dict[int, dict[int, dict[str, Any]]] = defaultdict(dict)
    ai_slots_by_match: dict[int, set[int]] = defaultdict(set)
    closed_slots_by_match: dict[int, set[int]] = defaultdict(set)

    for ev in events:
        if not isinstance(ev, dict):
            continue
        ev_type = ev.get("type")
        data = ev.get("data")
        if not isinstance(data, dict):
            continue
        mid = data.get("matchId")
        if mid is None:
            continue
        try:
            match_id = int(mid)
        except (TypeError, ValueError):
            continue

        if ev_type == "lobbyAdded":
            lobbies_by_id[match_id] = dict(data)
        elif ev_type == "lobbyUpdated" and match_id in lobbies_by_id:
            lobbies_by_id[match_id].update(data)
        elif ev_type == "lobbyRemoved":
            lobbies_by_id.pop(match_id, None)
            slots_by_match.pop(match_id, None)
            ai_slots_by_match.pop(match_id, None)
            closed_slots_by_match.pop(match_id, None)
        elif ev_type in {"slotAdded", "slotUpdated"}:
            slot_num = int(data.get("slot") if data.get("slot") is not None else len(slots_by_match[match_id]))
            status = str(data.get("status") or "").lower()
            pid = data.get("profileId")
            try:
                pid_int = int(pid) if pid is not None else -1
            except (TypeError, ValueError):
                pid_int = -1
            pname = (data.get("name") or "").strip()

            # Preserve existing player on partial slotUpdated events (color/team/civ only)
            if ev_type == "slotUpdated" and pid_int <= 0 and status not in {"closed", "ai"}:
                existing = slots_by_match.get(match_id, {}).get(slot_num)
                if existing is not None:
                    for key in ("color", "colorHex", "team", "teamName", "civ", "civName", "civImageUrl"):
                        if key in data and data.get(key) is not None:
                            existing[key] = data[key]
                    continue
                continue

            # Reset prior slot classification on full adds/replacements
            slots_by_match.get(match_id, {}).pop(slot_num, None)
            ai_slots_by_match.get(match_id, set()).discard(slot_num)
            closed_slots_by_match.get(match_id, set()).discard(slot_num)

            if status == "closed" or pname.lower() == "closed":
                closed_slots_by_match[match_id].add(slot_num)
                continue
            if status == "ai" or pname.lower() == "ai":
                ai_slots_by_match[match_id].add(slot_num)
                continue
            if pid_int <= 0:
                continue
            slots_by_match[match_id][slot_num] = {
                "profileId": pid_int,
                "name": pname or f"Player {pid_int}",
                "civ": data.get("civ"),
                "civName": data.get("civName"),
                "civImageUrl": data.get("civImageUrl"),
                "color": data.get("color"),
                "colorHex": data.get("colorHex") or "#8E95A6",
                "slot": slot_num,
                "team": data.get("team"),
                "teamName": data.get("teamName"),
                "country": (data.get("country") or "").lower(),
                "rating": data.get("rating"),
                "rank": data.get("rank"),
                "maxRating": data.get("maxRating"),
                "games": data.get("games"),
                "wins": data.get("wins"),
                "losses": data.get("losses"),
                "verified": bool(data.get("verified")),
                "status": data.get("status"),
                "avatarSmallUrl": data.get("avatarSmallUrl"),
            }
        elif ev_type == "slotRemoved":
            slot_num = data.get("slot")
            if slot_num is not None:
                snum = int(slot_num)
                slots_by_match.get(match_id, {}).pop(snum, None)
                ai_slots_by_match.get(match_id, set()).discard(snum)
                closed_slots_by_match.get(match_id, set()).discard(snum)

    merged: list[dict[str, Any]] = []
    for match_id, lobby in lobbies_by_id.items():
        lb_id = lobby.get("leaderboardId") or "unranked"
        rating_source = "Unranked" if lb_id == "unranked" else LEADERBOARD_LABELS.get(lb_id, lobby.get("leaderboardName") or "Ranked")
        players = [slots_by_match[match_id][k] for k in sorted(slots_by_match.get(match_id, {}))]
        for idx, p in enumerate(players):
            p["isHost"] = idx == 0
            p["rankTier"] = rank_tier_for(p.get("rank"), p.get("rating"))
            p["ratingSource"] = rating_source

        ai_count = len(ai_slots_by_match.get(match_id, set()))
        closed_count = max(int(lobby.get("blockedSlotCount") or 0), len(closed_slots_by_match.get(match_id, set())))
        total_slots = int(lobby.get("totalSlotCount") or 0)
        usable_slots = max(len(players) + ai_count, total_slots - closed_count) if total_slots else max(len(players) + ai_count, 2)
        filled_slots = len(players) + ai_count
        open_slots = max(0, usable_slots - filled_slots)
        fill_ratio = round(filled_slots / max(1, usable_slots), 3)

        ratings = [int(p["rating"]) for p in players if isinstance(p.get("rating"), (int, float)) and p["rating"] > 0]
        avg_rating = lobby.get("averageRating")
        if not avg_rating and ratings:
            avg_rating = round(sum(ratings) / len(ratings))

        ranks = [int(p["rank"]) for p in players if isinstance(p.get("rank"), (int, float)) and p["rank"] > 0]
        best_rank = min(ranks) if ranks else None
        avg_rank = round(sum(ranks) / len(ranks)) if ranks else None

        host = players[0] if players else None
        host_rating = int(host["rating"]) if (host and isinstance(host.get("rating"), (int, float)) and host["rating"] > 0) else None
        host_rank = int(host["rank"]) if (host and isinstance(host.get("rank"), (int, float)) and host["rank"] > 0) else None
        host_tier = host.get("rankTier") if host else None
        lobby_tier = rank_tier_for(avg_rank or host_rank or best_rank, int(avg_rating) if avg_rating else None)

        server = (lobby.get("server") or "").lower()
        merged.append({
            "matchId": match_id,
            "name": (lobby.get("name") or "Custom Lobby").strip(),
            "map": lobby.get("map") or "unknown",
            "mapName": lobby.get("mapName") or "Custom Map",
            "mapImageUrl": lobby.get("mapImageUrl"),
            "mapSizeName": lobby.get("mapSizeName") or "",
            "scenario": lobby.get("scenario"),
            "modDataset": lobby.get("modDataset"),
            "leaderboardId": lb_id,
            "leaderboardName": LEADERBOARD_LABELS.get(lb_id, lobby.get("leaderboardName") or "Unranked"),
            "ratingSource": rating_source,
            "gameModeName": lobby.get("gameModeName") or "Random Map",
            "startingAgeName": lobby.get("startingAgeName") or "Standard",
            "server": server,
            "serverLabel": SERVER_LABELS.get(server, server.upper() if server else "Unknown"),
            "serverRegion": SERVER_REGIONS.get(server, "Other"),
            "population": lobby.get("population") or 200,
            "password": bool(lobby.get("password")),
            "mod": bool(lobby.get("mod")),
            "speedName": lobby.get("speedName") or "Normal",
            "updated": lobby.get("updated"),
            "totalSlots": usable_slots,
            "filledSlots": filled_slots,
            "humanCount": len(players),
            "aiCount": ai_count,
            "openSlots": open_slots,
            "fillRatio": fill_ratio,
            "averageRating": int(avg_rating) if avg_rating else None,
            "bestRank": best_rank,
            "avgRank": avg_rank,
            "lobbyRankTier": lobby_tier,
            "hostName": host.get("name") if host else None,
            "hostProfileId": host.get("profileId") if host else None,
            "hostRating": host_rating,
            "hostRank": host_rank,
            "hostRankTier": host_tier,
            "players": players,
            "joinUrl": f"aoe2de://0/{match_id}",
        })
    # Sort open public lobbies almost-full first (1 slot left, highest fillRatio, filledSlots, Elo)
    merged.sort(
        key=lambda x: (
            x["openSlots"] > 0,
            not x["password"],
            x["openSlots"] == 1 if x["openSlots"] > 0 else False,
            x["fillRatio"],
            x["filledSlots"],
            x["averageRating"] or 0,
        ),
        reverse=True,
    )
    return merged


def parse_we_advertisements(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Fallback parser for World's Edge `findAdvertisements`."""
    avatars = {int(a["profile_id"]): a for a in payload.get("avatars", []) if a.get("profile_id") is not None}
    lobbies: list[dict[str, Any]] = []
    for ad in payload.get("matches", []):
        match_id = int(ad.get("id") or 0)
        if not match_id:
            continue
        players: list[dict[str, Any]] = []
        for idx, member in enumerate(ad.get("matchmembers", [])):
            pid = member.get("profile_id")
            if not pid or int(pid) < 0:
                continue
            av = avatars.get(int(pid), {})
            players.append({
                "profileId": int(pid),
                "name": av.get("alias") or f"Player {pid}",
                "civ": None,
                "civName": None,
                "civImageUrl": None,
                "colorHex": "#8E95A6",
                "slot": idx,
                "team": member.get("teamid"),
                "country": (av.get("country") or "").lower(),
                "rating": member.get("ranking") if (member.get("ranking") or -1) > 0 else None,
                "verified": False,
            })
        max_players = int(ad.get("maxplayers") or 8)
        region = (ad.get("relayserver_region") or "").lower()
        lobbies.append({
            "matchId": match_id,
            "name": (ad.get("description") or "Custom Lobby").strip(),
            "map": (ad.get("mapname") or "unknown").lower().replace(" ", "_"),
            "mapName": ad.get("mapname") or "Custom Map",
            "mapImageUrl": None,
            "mapSizeName": "",
            "leaderboardId": "unranked",
            "leaderboardName": "Unranked",
            "gameModeName": "Custom",
            "startingAgeName": "Standard",
            "server": region,
            "serverLabel": SERVER_LABELS.get(region, region.upper() if region else "Unknown"),
            "serverRegion": SERVER_REGIONS.get(region, "Other"),
            "population": 200,
            "password": bool(ad.get("passwordprotected")),
            "mod": False,
            "speedName": "Normal",
            "updated": None,
            "totalSlots": max_players,
            "filledSlots": len(players),
            "openSlots": max(0, max_players - len(players)),
            "averageRating": None,
            "players": players,
            "joinUrl": f"aoe2de://0/{match_id}",
        })
    lobbies.sort(key=lambda x: (x["filledSlots"] > 0, x["filledSlots"]), reverse=True)
    return lobbies


def _normalize_match_teams(raw_players: list[dict[str, Any]], civ_lookup: dict[str, str]) -> list[list[dict[str, Any]]]:
    """Group ongoing match flat player list into team arrays."""
    teams_map: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for p in raw_players:
        tid = p.get("team")
        key = int(tid) if tid is not None else -1
        civ_name = p.get("civName") or ""
        teams_map[key].append({
            "profileId": p.get("profileId"),
            "name": p.get("name") or "Player",
            "civ": p.get("civ"),
            "civName": civ_name or "Random",
            "civSlug": civ_lookup.get(civ_name.lower()),
            "civImageUrl": p.get("civImageUrl"),
            "colorHex": p.get("colorHex") or "#8E95A6",
            "team": key,
            "teamName": p.get("teamName") or (f"Team {key}" if key > 0 else "FFA"),
            "country": (p.get("country") or "").lower(),
            "rating": p.get("rating"),
            "rank": p.get("rank"),
            "maxRating": p.get("maxRating"),
            "games": p.get("games"),
            "wins": p.get("wins"),
            "losses": p.get("losses"),
            "verified": bool(p.get("verified")),
            "avatarSmallUrl": p.get("avatarSmallUrl"),
            "socialTwitchChannelUrl": p.get("socialTwitchChannelUrl"),
        })
    ordered = []
    for key in sorted(teams_map):
        members = sorted(teams_map[key], key=lambda x: (x.get("rating") or 0), reverse=True)
        ordered.append(members)
    return ordered


def _build_civ_lookup(canonical_civs: list[str] | None = None) -> dict[str, str]:
    """Map lowercased civ display name -> canonical /civilizations/<slug> slug."""
    if not canonical_civs:
        return {}
    lookup = {name.lower(): name.lower() for name in canonical_civs}
    # AoE2Companion uses singular display names for Maya and Inca.
    if "mayans" in lookup:
        lookup["maya"] = "mayans"
    if "incas" in lookup:
        lookup["inca"] = "incas"
    return lookup


def _advisor_pair_url(teams: list[list[dict[str, Any]]], civ_lookup: dict[str, str]) -> str | None:
    if len(teams) != 2 or not teams[0] or not teams[1]:
        return None
    if len(teams[0]) != 1 or len(teams[1]) != 1:
        return None
    c1 = (teams[0][0].get("civName") or "").lower()
    c2 = (teams[1][0].get("civName") or "").lower()
    if c1 in civ_lookup and c2 in civ_lookup:
        name1 = c1.capitalize()
        name2 = c2.capitalize()
        return f"/matchup-advisor?left={urllib.parse.quote(name1)}&right={urllib.parse.quote(name2)}"
    return None


def _summarize_live_matches(matches: list[dict[str, Any]]) -> dict[str, Any]:
    ladder_counts = Counter()
    region_counts = Counter()
    civ_counts = Counter()
    map_counts = Counter()
    total_players = 0
    for m in matches:
        ladder_counts[m["leaderboardId"]] += 1
        region_counts[m["serverRegion"]] += 1
        map_counts[m["mapName"]] += 1
        for team in m["teams"]:
            for p in team:
                total_players += 1
                cn = p.get("civName")
                if cn and cn.lower() not in {"random", "unknown"}:
                    civ_counts[cn] += 1
    return {
        "totalMatches": len(matches),
        "totalPlayers": total_players,
        "byLadder": [
            {"id": k, "label": LEADERBOARD_LABELS.get(k, k), "count": v}
            for k, v in ladder_counts.most_common()
        ],
        "byRegion": [{"region": k, "count": v} for k, v in region_counts.most_common()],
        "topLiveMaps": [{"mapName": k, "count": v} for k, v in map_counts.most_common(10)],
        "civLiveCounts": dict(civ_counts),
        "distinctLiveCivs": len(civ_counts),
    }


def _bracket_for_rating(rating: int | float | None) -> str:
    if not isinstance(rating, (int, float)) or rating <= 0:
        return "unrated"
    if rating >= 1600:
        return "1600+"
    if rating >= 1200:
        return "1200_1600"
    return "under_1200"


def aggregate_player_matches(
    matches: list[dict[str, Any]],
    profile_id: int,
    *,
    days: int = 90,
    now_dt: datetime | None = None,
    civ_lookup: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Filter player matches to `days` window and compute stats, form, civs, maps, peers."""
    now = now_dt or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    lookup = civ_lookup or {}

    parsed_items: list[tuple[datetime | None, dict[str, Any]]] = []
    for m in matches:
        started_dt = _parse_iso(m.get("started"))
        parsed_items.append((started_dt, m))

    parsed_items.sort(key=lambda pair: pair[0] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)

    window_items = [(dt, m) for dt, m in parsed_items if dt is not None and dt >= cutoff]
    older_fallback = False
    if not window_items and parsed_items:
        window_items = parsed_items[:25]
        older_fallback = True

    civ_stats: dict[str, dict[str, Any]] = {}
    map_stats: dict[str, dict[str, Any]] = {}
    allies: dict[int, dict[str, Any]] = {}
    opponents: dict[int, dict[str, Any]] = {}
    form: list[str] = []
    weekly_buckets: list[dict[str, Any]] = []

    num_weeks = max(1, (days + 6) // 7)
    week_counts = [{"wins": 0, "losses": 0, "games": 0} for _ in range(num_weeks)]
    wins_total = 0
    losses_total = 0
    normalized_matches: list[dict[str, Any]] = []

    for started_dt, m in window_items:
        finished_dt = _parse_iso(m.get("finished"))
        duration_sec = None
        if started_dt and finished_dt and finished_dt > started_dt:
            duration_sec = int((finished_dt - started_dt).total_seconds())

        teams_raw = m.get("teams") or []
        norm_teams: list[list[dict[str, Any]]] = []
        my_player: dict[str, Any] | None = None
        my_team_idx: int | None = None

        for t_idx, team_obj in enumerate(teams_raw):
            plist = team_obj.get("players", []) if isinstance(team_obj, dict) else team_obj
            norm_list: list[dict[str, Any]] = []
            for p in plist:
                cname = p.get("civName") or "Unknown"
                np = {
                    "profileId": p.get("profileId"),
                    "name": p.get("name") or "Player",
                    "civ": p.get("civ"),
                    "civName": cname,
                    "civSlug": lookup.get(cname.lower()),
                    "civImageUrl": p.get("civImageUrl"),
                    "colorHex": p.get("colorHex") or "#8E95A6",
                    "country": (p.get("country") or "").lower(),
                    "rating": p.get("rating"),
                    "ratingDiff": p.get("ratingDiff"),
                    "won": p.get("won"),
                    "replay": bool(p.get("replay")),
                    "verified": bool(p.get("verified")),
                }
                norm_list.append(np)
                if p.get("profileId") == profile_id:
                    my_player = np
                    my_team_idx = t_idx
            norm_teams.append(norm_list)

        won = my_player.get("won") if my_player else None
        if won is True:
            wins_total += 1
            if len(form) < 15:
                form.append("W")
        elif won is False:
            losses_total += 1
            if len(form) < 15:
                form.append("L")

        # Weekly activity bucket (0 = oldest week, num_weeks-1 = current week)
        if started_dt and not older_fallback:
            age_days = max(0, (now - started_dt).days)
            w_idx = num_weeks - 1 - min(num_weeks - 1, age_days // 7)
            week_counts[w_idx]["games"] += 1
            if won is True:
                week_counts[w_idx]["wins"] += 1
            elif won is False:
                week_counts[w_idx]["losses"] += 1

        # Civ & map aggregates
        if my_player:
            cname = my_player.get("civName") or "Unknown"
            ckey = my_player.get("civ") or cname.lower()
            c_ent = civ_stats.setdefault(
                ckey,
                {
                    "civ": ckey,
                    "civName": cname,
                    "civSlug": lookup.get(cname.lower()),
                    "civImageUrl": my_player.get("civImageUrl"),
                    "games": 0,
                    "wins": 0,
                    "losses": 0,
                },
            )
            c_ent["games"] += 1
            if won is True:
                c_ent["wins"] += 1
            elif won is False:
                c_ent["losses"] += 1

        mname = m.get("mapName") or "Unknown Map"
        mkey = m.get("map") or mname.lower()
        m_ent = map_stats.setdefault(
            mkey,
            {
                "map": mkey,
                "mapName": mname,
                "mapImageUrl": m.get("mapImageUrl"),
                "games": 0,
                "wins": 0,
                "losses": 0,
            },
        )
        m_ent["games"] += 1
        if won is True:
            m_ent["wins"] += 1
        elif won is False:
            m_ent["losses"] += 1

        # Frequent allies / opponents
        if my_team_idx is not None:
            for t_idx, team in enumerate(norm_teams):
                for p in team:
                    pid = p.get("profileId")
                    if not pid or pid == profile_id:
                        continue
                    bucket = allies if t_idx == my_team_idx else opponents
                    peer = bucket.setdefault(
                        int(pid),
                        {
                            "profileId": int(pid),
                            "name": p.get("name") or "Player",
                            "country": p.get("country") or "",
                            "games": 0,
                            "wins": 0,
                            "losses": 0,
                        },
                    )
                    peer["games"] += 1
                    if won is True:
                        peer["wins"] += 1
                    elif won is False:
                        peer["losses"] += 1

        match_id = int(m.get("matchId") or 0)
        normalized_matches.append({
            "matchId": match_id,
            "started": m.get("started"),
            "finished": m.get("finished"),
            "durationSec": duration_sec,
            "leaderboardId": m.get("leaderboardId") or "unranked",
            "leaderboardName": LEADERBOARD_LABELS.get(m.get("leaderboardId") or "unranked", m.get("leaderboardName") or "Unranked"),
            "map": mkey,
            "mapName": mname,
            "mapImageUrl": m.get("mapImageUrl"),
            "gameModeName": m.get("gameModeName") or "Random Map",
            "server": (m.get("server") or "").lower(),
            "patch": m.get("patch"),
            "won": won,
            "myCivName": my_player.get("civName") if my_player else None,
            "myCivImageUrl": my_player.get("civImageUrl") if my_player else None,
            "myRating": my_player.get("rating") if my_player else None,
            "myRatingDiff": my_player.get("ratingDiff") if my_player else None,
            "teams": norm_teams,
            "replayAvailableHint": bool(my_player.get("replay")) if my_player else False,
            "replayCheckUrl": f"/api/live/replay-check/{match_id}/{profile_id}" if match_id else None,
            "replayDownloadUrl": f"/api/live/replay/{match_id}/{profile_id}" if match_id else None,
            "advisorUrl": _advisor_pair_url(norm_teams, lookup),
        })

    games_total = len(window_items)
    decided = wins_total + losses_total

    def _finalize_bucket(items: dict[Any, dict[str, Any]], share_denom: int = 0) -> list[dict[str, Any]]:
        out = []
        for entry in items.values():
            dec = entry["wins"] + entry["losses"]
            row = dict(entry)
            row["winRate"] = round(100.0 * entry["wins"] / dec, 1) if dec else None
            if share_denom:
                row["playShare"] = round(100.0 * entry["games"] / share_denom, 1)
            out.append(row)
        out.sort(key=lambda r: (r["games"], r["wins"]), reverse=True)
        return out

    for idx, counts in enumerate(week_counts):
        week_start = (now - timedelta(days=(num_weeks - idx) * 7)).strftime("%Y-%m-%d")
        weekly_buckets.append({"weekStart": week_start, **counts})

    return {
        "windowDays": days,
        "olderFallback": older_fallback,
        "summary": {
            "games": games_total,
            "wins": wins_total,
            "losses": losses_total,
            "winRate": round(100.0 * wins_total / decided, 1) if decided else None,
            "form": form,
            "distinctCivs": len(civ_stats),
            "distinctMaps": len(map_stats),
            "weeklyActivity": weekly_buckets,
        },
        "favoriteCivs": _finalize_bucket(civ_stats, share_denom=games_total)[:20],
        "favoriteMaps": _finalize_bucket(map_stats, share_denom=games_total)[:15],
        "topAllies": _finalize_bucket(allies)[:10],
        "topOpponents": _finalize_bucket(opponents)[:10],
        "matches": normalized_matches,
    }


def aggregate_weekly_meta(
    matches: list[dict[str, Any]],
    *,
    days: int = 7,
    now_dt: datetime | None = None,
    civ_lookup: dict[str, str] | None = None,
    roster_size: int = 56,
) -> dict[str, Any]:
    """Deduplicate matches and aggregate 7-day civ/map popularity by Elo bracket."""
    now = now_dt or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    lookup = civ_lookup or {}

    dedup: dict[int, dict[str, Any]] = {}
    for m in matches:
        mid = m.get("matchId")
        if not mid:
            continue
        lb = m.get("leaderboardId") or ""
        if lb not in RANKED_LADDERS:
            continue
        dt = _parse_iso(m.get("started"))
        if dt is None or dt < cutoff:
            continue
        dedup[int(mid)] = m

    brackets: dict[str, dict[str, Any]] = {
        k: {"matches": 0, "picks": 0, "civs": {}, "maps": {}}
        for k in ("all", "1600+", "1200_1600", "under_1200")
    }
    global_map_civs: dict[str, Counter[str]] = defaultdict(Counter)
    global_map_durations: dict[str, list[int]] = defaultdict(list)

    for m in dedup.values():
        ratings: list[int] = []
        players_flat: list[dict[str, Any]] = []
        for team_obj in m.get("teams") or []:
            plist = team_obj.get("players", []) if isinstance(team_obj, dict) else team_obj
            for p in plist:
                players_flat.append(p)
                if isinstance(p.get("rating"), (int, float)) and p["rating"] > 0:
                    ratings.append(int(p["rating"]))

        avg_elo = round(sum(ratings) / len(ratings)) if ratings else None
        bracket = _bracket_for_rating(avg_elo)
        target_keys = ["all"]
        if bracket in brackets:
            target_keys.append(bracket)

        started_dt = _parse_iso(m.get("started"))
        finished_dt = _parse_iso(m.get("finished"))
        dur_sec = None
        if started_dt and finished_dt and finished_dt > started_dt:
            dur_sec = int((finished_dt - started_dt).total_seconds())
            if 60 <= dur_sec <= 18000:
                global_map_durations[m.get("mapName") or "Unknown"].append(dur_sec)

        mname = m.get("mapName") or "Unknown Map"
        mkey = m.get("map") or mname.lower()

        for bk in target_keys:
            b = brackets[bk]
            b["matches"] += 1
            ment = b["maps"].setdefault(
                mkey,
                {
                    "map": mkey,
                    "mapName": mname,
                    "mapImageUrl": m.get("mapImageUrl"),
                    "matches": 0,
                },
            )
            ment["matches"] += 1

        for p in players_flat:
            cname = p.get("civName") or ""
            if not cname or cname.lower() in {"unknown", "random"}:
                continue
            ckey = p.get("civ") or cname.lower()
            won = p.get("won")
            global_map_civs[mname][cname] += 1
            for bk in target_keys:
                b = brackets[bk]
                b["picks"] += 1
                cent = b["civs"].setdefault(
                    ckey,
                    {
                        "civ": ckey,
                        "civName": cname,
                        "civSlug": lookup.get(cname.lower()),
                        "civImageUrl": p.get("civImageUrl"),
                        "picks": 0,
                        "wins": 0,
                        "losses": 0,
                    },
                )
                cent["picks"] += 1
                if won is True:
                    cent["wins"] += 1
                elif won is False:
                    cent["losses"] += 1

    output_brackets: dict[str, Any] = {}
    for bk, b in brackets.items():
        picks_total = max(1, b["picks"])
        matches_total = max(1, b["matches"])
        civs_list = []
        for c in b["civs"].values():
            dec = c["wins"] + c["losses"]
            civs_list.append({
                **c,
                "pickRate": round(100.0 * c["picks"] / picks_total, 2),
                "winRate": round(100.0 * c["wins"] / dec, 1) if dec else None,
            })
        civs_list.sort(key=lambda r: (r["picks"], r["wins"]), reverse=True)

        maps_list = []
        for mp in b["maps"].values():
            durs = global_map_durations.get(mp["mapName"], [])
            top_civ = global_map_civs.get(mp["mapName"], Counter()).most_common(1)
            maps_list.append({
                **mp,
                "sharePct": round(100.0 * mp["matches"] / matches_total, 1),
                "avgDurationMin": round(sum(durs) / len(durs) / 60.0, 1) if durs else None,
                "topCivName": top_civ[0][0] if top_civ else None,
            })
        maps_list.sort(key=lambda r: r["matches"], reverse=True)

        output_brackets[bk] = {
            "matchesSampled": b["matches"],
            "picksSampled": b["picks"],
            "distinctCivsPlayed": len(civs_list),
            "rosterSize": roster_size,
            "civs": civs_list,
            "maps": maps_list[:20],
        }

    return {
        "windowDays": days,
        "generatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "matchesSampled": len(dedup),
        "distinctCivsPlayed": output_brackets["all"]["distinctCivsPlayed"],
        "rosterSize": roster_size,
        "brackets": output_brackets,
    }


class LiveService:
    """Service layer wrapping upstream AoE2 APIs with local SQLite TTL caching."""

    def __init__(self, get_canonical_civs: Callable[[], list[str]] | None = None, db_path: Path | None = None):
        self._get_canonical_civs = get_canonical_civs
        self._db_path = db_path

    def _civ_lookup(self) -> tuple[dict[str, str], int]:
        civs = self._get_canonical_civs() if self._get_canonical_civs else []
        return _build_civ_lookup(civs), len(civs) or 56

    def _load_ongoing_raw(self) -> list[dict[str, Any]]:
        events = fetch_ws_snapshot("ongoing-matches", timeout=12.0)
        lookup, _ = self._civ_lookup()
        matches: list[dict[str, Any]] = []
        now = datetime.now(timezone.utc)
        for ev in events:
            if not isinstance(ev, dict) or ev.get("type") != "matchAdded":
                continue
            d = ev.get("data")
            if not isinstance(d, dict) or not d.get("matchId"):
                continue
            mid = int(d["matchId"])
            started_dt = _parse_iso(d.get("started"))
            duration_sec = max(0, int((now - started_dt).total_seconds())) if started_dt else 0
            teams = _normalize_match_teams(d.get("players") or [], lookup)
            ratings = [
                p["rating"]
                for t in teams
                for p in t
                if isinstance(p.get("rating"), (int, float)) and p["rating"] > 0
            ]
            avg_rating = d.get("averageRating")
            if not avg_rating and ratings:
                avg_rating = round(sum(ratings) / len(ratings))
            server = (d.get("server") or "").lower()
            lb = d.get("leaderboardId") or "unranked"
            has_verified = any(p.get("verified") for t in teams for p in t)
            matches.append({
                "matchId": mid,
                "name": (d.get("name") or "").strip(),
                "started": d.get("started"),
                "durationSec": duration_sec,
                "leaderboardId": lb,
                "leaderboardName": LEADERBOARD_LABELS.get(lb, d.get("leaderboardName") or lb),
                "map": d.get("map") or "unknown",
                "mapName": d.get("mapName") or "Custom Map",
                "mapImageUrl": d.get("mapImageUrl"),
                "gameModeName": d.get("gameModeName") or "Random Map",
                "startingAgeName": d.get("startingAgeName") or "Standard",
                "server": server,
                "serverLabel": SERVER_LABELS.get(server, server.upper() if server else "Unknown"),
                "serverRegion": SERVER_REGIONS.get(server, "Other"),
                "patch": d.get("patch"),
                "totalSlots": int(d.get("totalSlotCount") or sum(len(t) for t in teams)),
                "averageRating": int(avg_rating) if avg_rating else None,
                "hasVerified": has_verified,
                "teams": teams,
                "spectateUrl": f"aoe2de://1/{mid}",
                "advisorUrl": _advisor_pair_url(teams, lookup),
            })
        matches.sort(key=lambda m: (m["averageRating"] or 0, m["started"] or ""), reverse=True)
        return matches

    def get_ongoing_matches(
        self,
        *,
        leaderboard: str = "all",
        query: str = "",
        verified_only: bool = False,
        sort: str = "elo",
        limit: int = 200,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        matches, meta = _cached_fetch(
            "ongoing_matches",
            TTL_ONGOING,
            STALE_MAX_LIVE,
            self._load_ongoing_raw,
            force_refresh=force_refresh,
            db_path=self._db_path,
        )
        summary = _summarize_live_matches(matches)
        filtered = matches
        lb = (leaderboard or "all").strip().lower()
        if lb and lb != "all":
            if lb == "ew_qp":
                filtered = [m for m in filtered if m["leaderboardId"].startswith(("ew_", "qp_"))]
            elif lb == "rm_1v1":
                filtered = [m for m in filtered if m["leaderboardId"] in {"rm_1v1", "rm_1v1_console"}]
            elif lb == "rm_team":
                filtered = [m for m in filtered if m["leaderboardId"] in {"rm_team", "rm_team_console"}]
            else:
                filtered = [m for m in filtered if m["leaderboardId"] == lb]
        if verified_only:
            filtered = [m for m in filtered if m["hasVerified"] or (m["averageRating"] or 0) >= 2000]
        q = (query or "").strip().lower()
        if q:
            def _matches_q(m: dict[str, Any]) -> bool:
                if q in (m["mapName"] or "").lower() or q in (m["name"] or "").lower() or q in (m["serverLabel"] or "").lower():
                    return True
                for t in m["teams"]:
                    for p in t:
                        if q in (p["name"] or "").lower() or q in (p["civName"] or "").lower():
                            return True
                return False
            filtered = [m for m in filtered if _matches_q(m)]

        if sort == "recent":
            filtered = sorted(filtered, key=lambda m: m["started"] or "", reverse=True)
        elif sort == "duration":
            filtered = sorted(filtered, key=lambda m: m["durationSec"], reverse=True)
        else:
            filtered = sorted(filtered, key=lambda m: (m["averageRating"] or 0, m["started"] or ""), reverse=True)

        # Recompute elapsed duration dynamically when serving from cache
        now = datetime.now(timezone.utc)
        sliced = []
        for m in filtered[: max(1, min(limit, 500))]:
            row = dict(m)
            sdt = _parse_iso(row.get("started"))
            if sdt:
                row["durationSec"] = max(0, int((now - sdt).total_seconds()))
            sliced.append(row)

        return {
            "summary": summary,
            "filteredCount": len(filtered),
            "matches": sliced,
            "cache": meta,
        }

    def _load_lobbies_raw(self) -> list[dict[str, Any]]:
        try:
            events = fetch_ws_snapshot("lobbies", timeout=12.0)
            merged = merge_lobby_events(events)
            if merged:
                return merged
        except Exception:
            pass
        # Fallback to official World's Edge advertisement API
        url = f"{WE_API}/advertisement/findAdvertisements?title=age2&start=0"
        return parse_we_advertisements(_http_get_json(url, timeout=12.0))

    def get_open_lobbies(
        self,
        *,
        query: str = "",
        open_only: bool = True,
        no_password: bool = False,
        server: str = "",
        limit: int = 200,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        lobbies, meta = _cached_fetch(
            "open_lobbies",
            TTL_LOBBIES,
            STALE_MAX_LIVE,
            self._load_lobbies_raw,
            force_refresh=force_refresh,
            db_path=self._db_path,
        )
        total_players = sum(lb.get("humanCount", lb["filledSlots"]) for lb in lobbies)
        open_count = sum(1 for lb in lobbies if lb["openSlots"] > 0)
        servers = sorted({lb["server"] for lb in lobbies if lb["server"]})

        filtered = lobbies
        if open_only:
            filtered = [lb for lb in filtered if lb["openSlots"] > 0]
        if no_password:
            filtered = [lb for lb in filtered if not lb["password"]]
        if server:
            srv = server.strip().lower()
            filtered = [lb for lb in filtered if lb["server"] == srv or lb["serverRegion"].lower() == srv]
        q = (query or "").strip().lower()
        if q:
            def _lobby_q(lb: dict[str, Any]) -> bool:
                if q in lb["name"].lower() or q in lb["mapName"].lower() or q in lb["serverLabel"].lower():
                    return True
                return any(q in (p.get("name") or "").lower() for p in lb["players"])
            filtered = [lb for lb in filtered if _lobby_q(lb)]

        return {
            "summary": {
                "totalLobbies": len(lobbies),
                "openLobbies": open_count,
                "waitingPlayers": total_players,
                "servers": [{"id": s, "label": SERVER_LABELS.get(s, s.upper())} for s in servers],
            },
            "filteredCount": len(filtered),
            "lobbies": filtered[: max(1, min(limit, 500))],
            "cache": meta,
        }

    def get_leaderboard_top(self, *, page: int = 1) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        def _loader() -> list[dict[str, Any]]:
            data = _http_get_json(f"{A2C_API}/leaderboards/rm_1v1?page={int(page)}", timeout=12.0)
            players = data.get("players") or []
            return [
                {
                    "profileId": p.get("profileId"),
                    "name": p.get("name"),
                    "rank": p.get("rank"),
                    "rating": p.get("rating"),
                    "maxRating": p.get("maxRating"),
                    "games": p.get("games"),
                    "wins": p.get("wins"),
                    "losses": p.get("losses"),
                    "streak": p.get("streak"),
                    "country": (p.get("country") or "").lower(),
                    "lastMatchTime": p.get("lastMatchTime"),
                    "verified": bool(p.get("verified")),
                }
                for p in players
            ]

        return _cached_fetch(
            f"leaderboard_rm1v1_p{int(page)}",
            TTL_LEADERBOARD,
            STALE_MAX_SLOW,
            _loader,
            db_path=self._db_path,
        )

    def search_players(self, query: str) -> dict[str, Any]:
        q = (query or "").strip()
        if not q:
            top, meta = self.get_leaderboard_top(page=1)
            return {
                "query": "",
                "featured": FEATURED_PLAYERS,
                "profiles": top[:30],
                "source": "leaderboard_rm_1v1",
                "cache": meta,
            }

        def _loader() -> list[dict[str, Any]]:
            # Direct numeric profile ID shortcut
            if q.isdigit():
                try:
                    prof = _http_get_json(f"{A2C_API}/profiles/{int(q)}", timeout=10.0)
                    if prof and prof.get("profileId"):
                        return [{
                            "profileId": prof["profileId"],
                            "name": prof.get("name"),
                            "clan": prof.get("clan") or "",
                            "country": (prof.get("country") or "").lower(),
                            "games": prof.get("games"),
                            "verified": bool(prof.get("verified")),
                            "platformName": prof.get("platformName") or "Steam",
                        }]
                except Exception:
                    pass
            try:
                encoded = urllib.parse.quote(q)
                data = _http_get_json(f"{A2C_API}/profiles?search={encoded}&page=1", timeout=12.0)
                return [
                    {
                        "profileId": p.get("profileId"),
                        "name": p.get("name"),
                        "clan": p.get("clan") or "",
                        "country": (p.get("country") or "").lower(),
                        "games": p.get("games"),
                        "drops": p.get("drops"),
                        "verified": bool(p.get("verified")),
                        "platformName": p.get("platformName") or "Steam",
                        "avatarhash": p.get("avatarhash"),
                    }
                    for p in (data.get("profiles") or [])
                ]
            except Exception:
                # Official World's Edge fallback
                aliases = urllib.parse.quote(json.dumps([q]))
                data = _http_get_json(f"{WE_API}/leaderboard/GetPersonalStat?title=age2&aliases={aliases}", timeout=12.0)
                out = []
                for sg in data.get("statGroups") or []:
                    for m in sg.get("members") or []:
                        out.append({
                            "profileId": m.get("profile_id"),
                            "name": m.get("alias"),
                            "clan": m.get("clanlist_name") or "",
                            "country": (m.get("country") or "").lower(),
                            "games": None,
                            "verified": False,
                            "platformName": "Steam",
                        })
                return out

        profiles, meta = _cached_fetch(
            f"player_search:{q.lower()}",
            TTL_SEARCH,
            STALE_MAX_SLOW,
            _loader,
            db_path=self._db_path,
        )
        return {
            "query": q,
            "featured": FEATURED_PLAYERS,
            "profiles": profiles,
            "source": "search",
            "cache": meta,
        }

    def get_player_bundle(self, profile_id: int, *, days: int = 90) -> dict[str, Any]:
        days = max(7, min(int(days or 90), 90))
        lookup, _ = self._civ_lookup()

        def _load_profile() -> dict[str, Any]:
            return _http_get_json(f"{A2C_API}/profiles/{int(profile_id)}?extend=stats,profiles", timeout=15.0)

        def _load_matches() -> list[dict[str, Any]]:
            all_matches: list[dict[str, Any]] = []
            cutoff = datetime.now(timezone.utc) - timedelta(days=90)
            for page in range(1, 6):
                url = f"{A2C_API}/matches?profile_ids={int(profile_id)}&page={page}&per_page=100"
                data = _http_get_json(url, timeout=15.0)
                batch = data.get("matches") or []
                if not batch:
                    break
                all_matches.extend(batch)
                oldest_dt = _parse_iso(batch[-1].get("started"))
                if oldest_dt and oldest_dt < cutoff:
                    break
                if len(batch) < 100:
                    break
            return all_matches

        profile, prof_meta = _cached_fetch(
            f"player_profile:{int(profile_id)}",
            TTL_PROFILE,
            STALE_MAX_SLOW,
            _load_profile,
            db_path=self._db_path,
        )
        raw_matches, match_meta = _cached_fetch(
            f"player_matches_90d:{int(profile_id)}",
            TTL_MATCHES,
            STALE_MAX_SLOW,
            _load_matches,
            db_path=self._db_path,
        )

        # Normalize leaderboards, rating series, and career stats
        leaderboards = []
        for lb in profile.get("leaderboards") or []:
            wins = int(lb.get("wins") or 0)
            losses = int(lb.get("losses") or 0)
            dec = wins + losses
            leaderboards.append({
                "leaderboardId": lb.get("leaderboardId"),
                "leaderboardName": LEADERBOARD_LABELS.get(lb.get("leaderboardId"), lb.get("leaderboardName") or lb.get("abbreviation")),
                "abbreviation": lb.get("abbreviation") or lb.get("leaderboardId"),
                "rating": lb.get("rating"),
                "maxRating": lb.get("maxRating"),
                "rank": lb.get("rank"),
                "maxRank": lb.get("maxRank"),
                "rankCountry": lb.get("rankCountry"),
                "wins": wins,
                "losses": losses,
                "games": int(lb.get("games") or dec),
                "winRate": round(100.0 * wins / dec, 1) if dec else None,
                "streak": lb.get("streak"),
                "drops": lb.get("drops"),
                "lastMatchTime": lb.get("lastMatchTime"),
            })

        rating_history = {}
        for rgroup in profile.get("ratings") or []:
            lbid = rgroup.get("leaderboardId")
            pts = rgroup.get("ratings") or []
            if not lbid or not pts:
                continue
            # Keep ascending chronological points capped nicely for fast SVG charting
            asc = list(reversed(pts))
            rating_history[lbid] = {
                "leaderboardId": lbid,
                "leaderboardName": LEADERBOARD_LABELS.get(lbid, rgroup.get("leaderboardName") or lbid),
                "points": [
                    {
                        "date": p.get("date"),
                        "rating": p.get("rating"),
                        "games": p.get("games"),
                        "diff": p.get("ratingDiff"),
                    }
                    for p in asc
                    if isinstance(p.get("rating"), (int, float))
                ],
            }

        career_stats = {}
        for sgroup in profile.get("stats") or []:
            lbid = sgroup.get("leaderboardId")
            if not lbid:
                continue
            civs_out = []
            for c in (sgroup.get("civ") or [])[:25]:
                games = int(c.get("games") or 0)
                wins = int(c.get("wins") or 0)
                losses = int(c.get("losses") or max(0, games - wins))
                cname = c.get("civName") or c.get("civ") or "Unknown"
                civs_out.append({
                    "civ": c.get("civ"),
                    "civName": cname,
                    "civSlug": lookup.get(cname.lower()),
                    "civImageUrl": c.get("civImageUrl"),
                    "games": games,
                    "wins": wins,
                    "losses": losses,
                    "winRate": round(100.0 * wins / (wins + losses), 1) if (wins + losses) else None,
                })
            maps_out = []
            for mp in (sgroup.get("map") or [])[:20]:
                games = int(mp.get("games") or 0)
                wins = int(mp.get("wins") or 0)
                losses = int(mp.get("losses") or max(0, games - wins))
                maps_out.append({
                    "map": mp.get("map"),
                    "mapName": mp.get("mapName") or mp.get("map") or "Unknown",
                    "mapImageUrl": mp.get("mapImageUrl"),
                    "games": games,
                    "wins": wins,
                    "losses": losses,
                    "winRate": round(100.0 * wins / (wins + losses), 1) if (wins + losses) else None,
                })
            career_stats[lbid] = {
                "leaderboardId": lbid,
                "leaderboardName": LEADERBOARD_LABELS.get(lbid, sgroup.get("leaderboardName") or lbid),
                "civ": civs_out,
                "map": maps_out,
            }

        recent = aggregate_player_matches(raw_matches, int(profile_id), days=days, civ_lookup=lookup)
        avatarhash = profile.get("avatarhash")
        avatar_url = (
            f"https://avatars.akamai.steamstatic.com/{avatarhash}_medium.jpg"
            if avatarhash
            else None
        )

        def _opt_int(val: Any) -> int | None:
            try:
                return int(val) if val is not None and str(val).strip() != "" else None
            except (TypeError, ValueError):
                return None

        return {
            "profile": {
                "profileId": int(profile_id),
                "name": profile.get("name") or f"Player {profile_id}",
                "clan": profile.get("clan") or "",
                "country": (profile.get("country") or "").lower(),
                "countryName": profile.get("countryName") or "",
                "platformName": profile.get("platformName") or "Steam",
                "steamId": profile.get("steamId"),
                "games": _opt_int(profile.get("games")),
                "drops": _opt_int(profile.get("drops")),
                "verified": bool(profile.get("verified")),
                "avatarUrl": avatar_url,
                "socialTwitchChannelUrl": profile.get("socialTwitchChannelUrl"),
                "socialYoutubeChannelUrl": profile.get("socialYoutubeChannelUrl"),
                "socialLiquipedia": profile.get("socialLiquipedia"),
            },
            "leaderboards": leaderboards,
            "ratingHistory": rating_history,
            "careerStats": career_stats,
            "recent90d": recent,
            "cache": {
                "profile": prof_meta,
                "matches": match_meta,
            },
        }

    def _load_weekly_meta_raw(self) -> dict[str, Any]:
        """Sample 60 active ranked players across 4 Elo tiers (only 7 fast HTTP calls)."""
        lookup, roster_size = self._civ_lookup()
        pages = [1, 15, 75, 200]
        sampled_ids: list[int] = []
        seen: set[int] = set()
        for pg in pages:
            try:
                rows, _ = self.get_leaderboard_top(page=pg)
                for row in rows[:15]:
                    pid = row.get("profileId")
                    if pid and int(pid) not in seen:
                        seen.add(int(pid))
                        sampled_ids.append(int(pid))
            except Exception:
                continue

        all_matches: list[dict[str, Any]] = []
        for i in range(0, len(sampled_ids), 20):
            batch = ",".join(str(x) for x in sampled_ids[i : i + 20])
            if not batch:
                continue
            for page in (1, 2):
                try:
                    data = _http_get_json(f"{A2C_API}/matches?profile_ids={batch}&page={page}&per_page=100", timeout=18.0)
                    rows = data.get("matches") or []
                    all_matches.extend(rows)
                    if len(rows) < 100:
                        break
                except Exception:
                    break

        report = aggregate_weekly_meta(all_matches, days=7, civ_lookup=lookup, roster_size=roster_size)
        report["sampledPlayers"] = len(sampled_ids)
        return report

    def get_weekly_meta(self, *, force_refresh: bool = False) -> dict[str, Any]:
        report, meta = _cached_fetch(
            "weekly_meta_7d",
            TTL_META,
            STALE_MAX_SLOW,
            self._load_weekly_meta_raw,
            force_refresh=force_refresh,
            db_path=self._db_path,
        )
        # Overlay live right-now counts without bloating meta cache
        try:
            live = self.get_ongoing_matches(limit=1)
            live_sum = live["summary"]
        except Exception:
            live_sum = {"totalMatches": 0, "totalPlayers": 0, "byLadder": [], "byRegion": [], "topLiveMaps": [], "civLiveCounts": {}, "distinctLiveCivs": 0}

        live_civs = live_sum.get("civLiveCounts") or {}
        live_maps = {m["mapName"]: m["count"] for m in (live_sum.get("topLiveMaps") or [])}

        enriched = json.loads(json.dumps(report))
        for bracket in enriched.get("brackets", {}).values():
            for c in bracket.get("civs", []):
                c["liveNow"] = int(live_civs.get(c["civName"], 0))
            for mp in bracket.get("maps", []):
                mp["liveNow"] = int(live_maps.get(mp["mapName"], 0))
        enriched["liveSummary"] = {
            "totalMatches": live_sum.get("totalMatches", 0),
            "totalPlayers": live_sum.get("totalPlayers", 0),
            "distinctLiveCivs": live_sum.get("distinctLiveCivs", 0),
            "byLadder": live_sum.get("byLadder", []),
            "byRegion": live_sum.get("byRegion", []),
        }
        enriched["cache"] = meta
        return enriched

    def get_overview(self) -> dict[str, Any]:
        live = self.get_ongoing_matches(limit=150)
        lobbies = self.get_open_lobbies(limit=1)
        try:
            meta = self.get_weekly_meta()
            all_b = meta["brackets"]["all"]
            top_civs = all_b["civs"][:6]
            top_maps = all_b["maps"][:6]
            distinct_civs = meta["distinctCivsPlayed"]
            roster_size = meta["rosterSize"]
            sampled_matches = meta["matchesSampled"]
        except Exception:
            top_civs, top_maps, distinct_civs, roster_size, sampled_matches = [], [], 0, 56, 0

        return {
            "kpis": {
                "liveMatches": live["summary"]["totalMatches"],
                "playersInGame": live["summary"]["totalPlayers"],
                "openLobbies": lobbies["summary"]["openLobbies"],
                "waitingPlayers": lobbies["summary"]["waitingPlayers"],
                "distinctCivs7d": distinct_civs,
                "rosterSize": roster_size,
                "sampledMatches7d": sampled_matches,
                "customCategoriesCount": 20,
            },
            "matchesSummary": live["summary"],
            "matches": live["matches"],
            "topCivs7d": top_civs,
            "topMaps7d": top_maps,
            "cache": live["cache"],
        }

    def _load_custom_unranked_30d_raw(self) -> dict[str, Any]:
        """Sample representative players across open lobbies & live unranked games (30 days)."""
        from .custom_scenarios import build_monthly_custom_snapshot

        rep_pids: list[int] = []
        seen: set[int] = set()
        try:
            lobbies_data = self.get_open_lobbies(open_only=False, limit=500)
            for lb in lobbies_data.get("lobbies") or []:
                for p in (lb.get("players") or [])[:1]:
                    pid = p.get("profileId")
                    if isinstance(pid, int) and pid > 0 and pid not in seen:
                        seen.add(pid)
                        rep_pids.append(pid)
        except Exception:
            pass
        try:
            live_data = self.get_ongoing_matches(leaderboard="unranked", limit=500)
            for m in live_data.get("matches") or []:
                for t in (m.get("teams") or [])[:1]:
                    for p in t[:1]:
                        pid = p.get("profileId")
                        if isinstance(pid, int) and pid > 0 and pid not in seen:
                            seen.add(pid)
                            rep_pids.append(pid)
        except Exception:
            pass

        matches: list[dict[str, Any]] = []
        for i in range(0, min(len(rep_pids), 200), 20):
            batch = ",".join(str(x) for x in rep_pids[i : i + 20])
            if not batch:
                continue
            for page in (1, 2):
                try:
                    data = _http_get_json(
                        f"{A2C_API}/matches?profile_ids={batch}&page={page}&per_page=100",
                        timeout=18.0,
                    )
                    rows = data.get("matches") or []
                    matches.extend(rows)
                    if len(rows) < 50:
                        break
                except Exception:
                    break

        return build_monthly_custom_snapshot(matches, days=30)

    def get_custom_scenarios_hub(
        self,
        *,
        kind: str = "all",
        vs_ai: str = "all",
        no_password: bool = True,
        open_only: bool = False,
        query: str = "",
        limit: int = 200,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        from .custom_scenarios import TTL_CUSTOM_UNRANKED_30D, merge_open_lobby_hub
        from .snapshot_store import blob_enabled, load_seed_catalog, read_blob_json

        lookup, _ = self._civ_lookup()

        def _fast_catalog_loader() -> dict[str, Any]:
            # 1. Try shared Vercel Blob snapshot first (zero scrape on serverless cold start)
            if blob_enabled():
                blob_data, _ = read_blob_json("live/custom-30d.json", max_age_sec=TTL_CUSTOM_UNRANKED_30D)
                if isinstance(blob_data, dict) and isinstance(blob_data.get("itemsBySlug"), dict):
                    return blob_data
            # 2. Fall back immediately to bundled baseline seed so user requests never wait 50s
            seed = load_seed_catalog()
            if seed is not None:
                return seed
            # 3. Last resort only if no Blob and no seed exist
            return self._load_custom_unranked_30d_raw()

        catalog_loader = self._load_custom_unranked_30d_raw if force_refresh else _fast_catalog_loader
        snapshot, meta = _cached_fetch(
            "custom_unranked_30d_v3",
            TTL_CUSTOM_UNRANKED_30D,
            STALE_MAX_SLOW * 30,
            catalog_loader,
            force_refresh=force_refresh,
            db_path=self._db_path,
        )
        try:
            lobbies_all = self.get_open_lobbies(open_only=True, limit=500)["lobbies"]
        except Exception:
            lobbies_all, _ = read_blob_json("live/open-lobbies.json", max_age_sec=600)
            if not isinstance(lobbies_all, list):
                lobbies_all = []

        safe_limit = max(1, min(int(limit or 200), 300))
        hub = merge_open_lobby_hub(
            snapshot,
            lobbies_all,
            civ_lookup=lookup,
            no_password=no_password,
            limit=safe_limit,
        )

        # Apply optional server-side filters for API consumers
        cats = hub["categories"]
        kf = (kind or "all").strip().lower()
        if kf in {"scenario", "scenarios"}:
            cats = [c for c in cats if c["kind"] == "scenario"]
        elif kf in {"custom_map", "custom_maps"}:
            cats = [c for c in cats if c["kind"] == "custom_map"]
        elif kf in {"standard", "unranked_hub", "hubs"}:
            cats = [c for c in cats if c["kind"] == "standard"]
        elif kf == "noob":
            cats = [c for c in cats if any(lb.get("isNoobFriendly") for lb in c["openLobbies"])]

        vf = (vs_ai or "all").strip().lower()
        noob_lobbies = hub["noobLobbies"]
        if vf == "only":
            noob_lobbies = [lb for lb in noob_lobbies if lb.get("isVsAi")]
        elif vf == "exclude":
            noob_lobbies = [lb for lb in noob_lobbies if not lb.get("isVsAi")]

        if open_only:
            cats = [c for c in cats if c["openLobbyCount"] > 0]

        q = (query or "").strip().lower()
        if q:
            cats = [
                c for c in cats
                if q in c["title"].lower()
                or q in c["slug"].lower()
                or any(q in (lb.get("name") or "").lower() or q in (lb.get("hostName") or "").lower() for lb in c["openLobbies"])
            ]
            noob_lobbies = [
                lb for lb in noob_lobbies
                if q in (lb.get("name") or "").lower()
                or q in (lb.get("mapTitle") or "").lower()
                or q in (lb.get("hostName") or "").lower()
            ]

        hub["categories"] = cats
        hub["noobLobbies"] = noob_lobbies
        hub["cache"] = meta
        return hub

    def refresh_shared_snapshots(self, *, mode: str = "lobbies") -> dict[str, Any]:
        """Refresh pre-computed snapshots and write to Vercel Blob when configured."""
        from .custom_scenarios import TTL_CUSTOM_UNRANKED_30D, merge_open_lobby_hub
        from .snapshot_store import blob_enabled, load_seed_catalog, write_blob_json

        m = (mode or "lobbies").strip().lower()
        blob_written: list[str] = []
        sampled_30d = 0
        open_count = 0

        if m in {"catalog", "all"}:
            snap, _ = _cached_fetch(
                "custom_unranked_30d_v3",
                TTL_CUSTOM_UNRANKED_30D,
                STALE_MAX_SLOW * 30,
                self._load_custom_unranked_30d_raw,
                force_refresh=True,
                db_path=self._db_path,
            )
            sampled_30d = int(snap.get("sampledUnrankedMatches30d") or 0)
            if blob_enabled() and write_blob_json("live/custom-30d.json", snap, cache_control_max_age=3600):
                blob_written.append("live/custom-30d.json")
        else:
            snap = load_seed_catalog() or {"itemsBySlug": {}, "sampledUnrankedMatches30d": 0, "windowDays": 30}

        if m in {"lobbies", "all"}:
            lobbies_res = self.get_open_lobbies(open_only=True, limit=500, force_refresh=True)
            lobbies_all = lobbies_res.get("lobbies") or []
            open_count = len(lobbies_all)
            if blob_enabled() and write_blob_json("live/open-lobbies.json", lobbies_all, cache_control_max_age=30):
                blob_written.append("live/open-lobbies.json")
            lookup, _ = self._civ_lookup()
            hub = merge_open_lobby_hub(snap, lobbies_all, civ_lookup=lookup, no_password=True, limit=250)
            if blob_enabled() and write_blob_json("live/custom-hub.json", hub, cache_control_max_age=30):
                blob_written.append("live/custom-hub.json")

        return {
            "ok": True,
            "mode": m,
            "openLobbies": open_count,
            "sampled30d": sampled_30d,
            "blobEnabled": blob_enabled(),
            "blobWritten": blob_written,
        }

    def check_replay_status(self, match_id: int, profile_id: int) -> dict[str, Any]:
        def _probe() -> dict[str, Any]:
            short_url = f"{REPLAY_SHORT}?gameId={int(match_id)}&profileId={int(profile_id)}"
            req = urllib.request.Request(
                short_url,
                headers={"User-Agent": USER_AGENT, "Range": "bytes=0-15"},
            )
            try:
                with urllib.request.urlopen(req, timeout=12.0) as resp:
                    head = resp.read(8)
                    final_url = resp.geturl()
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    is_zip = head.startswith(b"PK\x03\x04") or "zip" in ctype
                    if is_zip:
                        return {
                            "available": True,
                            "matchId": int(match_id),
                            "profileId": int(profile_id),
                            "downloadUrl": final_url,
                            "message": "Replay ZIP ready from official Age of Empires archive.",
                        }
                    return {
                        "available": False,
                        "matchId": int(match_id),
                        "profileId": int(profile_id),
                        "downloadUrl": None,
                        "message": "Replay file is no longer retained by the official server (older matches expire after patches / ~30 days).",
                    }
            except urllib.error.HTTPError as exc:
                return {
                    "available": False,
                    "matchId": int(match_id),
                    "profileId": int(profile_id),
                    "downloadUrl": None,
                    "message": f"Official replay unavailable (HTTP {exc.code}).",
                }
            except Exception as exc:
                return {
                    "available": False,
                    "matchId": int(match_id),
                    "profileId": int(profile_id),
                    "downloadUrl": None,
                    "message": f"Could not reach replay server: {str(exc)[:120]}",
                }

        data, meta = _cached_fetch(
            f"replay_check:{int(match_id)}:{int(profile_id)}",
            TTL_REPLAY_CHECK,
            STALE_MAX_SLOW,
            _probe,
            db_path=self._db_path,
        )
        return {**data, "cache": meta}
