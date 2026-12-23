"""Un-grouped 30-day AoE2:DE Custom Scenario, Custom Map & Open Lobby Catalog."""
from __future__ import annotations

import re
import urllib.parse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

TTL_CUSTOM_UNRANKED_30D = 86400  # 24h refresh over a rolling 30-day window

KIND_LABELS = {
    "scenario": "Custom Scenario",
    "custom_map": "Custom Map",
    "standard": "Standard Map",
}

_NEGATIVE_NOOB_RE = re.compile(
    r"\b(no\s*noobs?|no\s*beginners?|kick\s*noobs?|noob\s*=\s*(?:kick|ban)|"
    r"no\s*newbies?|on\s*noob|only\s*pro|pro\s*only|anti\s*noob)\b",
    re.I,
)
_POSITIVE_NOOB_RE = re.compile(
    r"\b(noobs?\s*(?:only|welcome|friendly|allowed|chill)|beginners?\s*(?:only|welcome|friendly)|"
    r"fresh\s*player|new\s*players?\s*welcome|all\s*welcome|"
    r"(?:<\s*|-\s*|\bunder\s*)(?:900|1000|1100|1200|1\.0k|1\.1k|1\.2k)\b|"
    r"\b(?:700|800|900)\s*[-–~]\s*(?:1000|1100|1200)\b|"
    r"4v4\s+noobs?\b|bf\s+(?:4v4\s+)?noobs?\b|noobs?\s+vs\s+ai)\b",
    re.I,
)
_VS_AI_RE = re.compile(
    r"\b(vs\.?\s*ai|super\s*ai|ex\s*ai|exai|extreme\s*ai|hardest\s*ai|co-?op|coop|comp\s*stomp)\b",
    re.I,
)
_TRAILING_TAG_RE = re.compile(r"\s*\((?:scenario|custom|coop|co-op)\)\s*$", re.I)
_SEARCH_NOISE_RE = re.compile(
    r"\[[^\]]+\]|\b(?:v\d+(?:[._\-]\d+)*[a-z]{0,2}|20\d{2}(?:[._\-]\d+)*|\d+\.\d+(?:\.\d+)*)\b",
    re.I,
)

# Optional curated rules guides attached ONLY as an info modal — NEVER used to merge/group distinct maps!
_CURATED_GUIDE_PATTERNS: list[tuple[re.Pattern[str], dict[str, Any]]] = [
    (
        re.compile(r"\bcba\b.*\bhero\b", re.I),
        {
            "whatItIs": "No-economy 4v4 Castle Blood Automatic variant with kill-milestone hero units, upgrades, and forward siege rewards.",
            "rulesAndEtiquette": [
                "No starting Villagers — Castles spawn your unique unit automatically.",
                "Razing enemy Gates/Castles grants Villagers and resources for Siege Workshops.",
                "Check the title for 'pick civ' vs 'random' before readying up.",
            ],
            "howItPlaysOut": {
                "Opening": "Control the center to farm early kill milestones.",
                "Midgame": "Unlock Hero tiers and add forward siege.",
                "Endgame": "Destroy all enemy Castles and production buildings.",
            },
            "typicalSettings": {"players": "4v4 (8p)", "popCap": "200", "mods": "Scenario (auto-download)"},
            "recommendedCivs": [
                {"civ": "Goths", "note": "Relentless Huskarl raze pressure"},
                {"civ": "Spanish", "note": "Conquistadors farm early kills safely"},
                {"civ": "Persians", "note": "War Elephants overwhelm cramped lanes"},
            ],
        },
    ),
    (
        re.compile(r"\bcba\b.*\b6\s*x\b", re.I),
        {
            "whatItIs": "Turbo-charged Castle Blood Automatic variant where techs and unique-unit power scale sharply faster than Classic CBA.",
            "rulesAndEtiquette": [
                "Check the lobby title for Team vs FFA and Elo rules before readying up.",
                "Version editions differ slightly — check the scenario tag.",
            ],
            "howItPlaysOut": {
                "Opening": "Fast center skirmishes with explosive damage scaling.",
                "Midgame": "Snowballing raze bonuses unlock Villagers and siege.",
                "Endgame": "Wipe all enemy Castles before they counter-push.",
            },
            "typicalSettings": {"players": "4v4 / FFA (8p)", "popCap": "200", "mods": "Scenario (auto-download)"},
            "recommendedCivs": [
                {"civ": "Goths", "note": "Multiplied infantry floods"},
                {"civ": "Britons", "note": "Long-range lane dominance"},
                {"civ": "Mongols", "note": "Fast Mangudai kiting"},
            ],
        },
    ),
    (
        re.compile(r"\bcba\b|castle\s*blood", re.I),
        {
            "whatItIs": "Classic zero-economy 4v4 Castle Blood Automatic where four Castles continuously spawn unique units for free.",
            "rulesAndEtiquette": [
                "Destroy all enemy Castles and production buildings to win.",
                "Kills auto-advance your Age; razings grant Villagers for siege.",
                "Delete trapped junk units if pop-capped.",
            ],
            "howItPlaysOut": {
                "Opening": "Focus-fire weak units in the center for early Age spikes.",
                "Midgame": "Push enemy gates to earn Villagers and forward workshops.",
                "Endgame": "Crack remaining Castles with Trebuchets or Bombard Cannons.",
            },
            "typicalSettings": {"players": "4v4 (8p)", "popCap": "200", "mods": "Scenario (auto-download)"},
            "recommendedCivs": [
                {"civ": "Byzantines", "note": "Cataphracts shred infantry waves"},
                {"civ": "Turks", "note": "Janissaries dominate early skirmishes"},
                {"civ": "Mongols", "note": "Mangudai kite safely all game"},
            ],
        },
    ),
    (
        re.compile(r"fast\s*villager\s*defense|\bfvd\b", re.I),
        {
            "whatItIs": "Asymmetric 7v1 survival tower defense: seven Builders build wall mazes and towers to outlast one overpowering Hunter.",
            "rulesAndEtiquette": [
                "Protect your main Villager — if it dies, your base is wiped.",
                "Don't block allied escapes; help repair walls under boss pushes.",
            ],
            "howItPlaysOut": {
                "Opening": "Scatter to corners and seal tight wall mazes + towers.",
                "Midgame": "Upgrade towers and layer decoy walls.",
                "Endgame": "Kite Villagers between backup pockets until the clock expires.",
            },
            "typicalSettings": {"players": "7v1 (8p)", "popCap": "200", "mods": "Scenario + Data Mod"},
            "recommendedCivs": [
                {"civ": "Koreans", "note": "Superior tower upgrades & range"},
                {"civ": "Japanese", "note": "Yasama multi-arrow towers"},
                {"civ": "Byzantines", "note": "High-HP walls and towers"},
            ],
        },
    ),
    (
        re.compile(r"rage\s*forest", re.I),
        {
            "whatItIs": "Competitive community Black Forest script tuned for tight chokes, contested extra boars, and sharp 4v4 team fights.",
            "rulesAndEtiquette": [
                "Flanks wall forward choke points early; Pockets fast-boom.",
                "Respect Elo brackets listed in room titles.",
            ],
            "howItPlaysOut": {
                "Opening": "Dark Age Villager wall wars and neutral boar fights.",
                "Midgame": "Boom into Halberdier + Siege Onager + Bombard Cannon.",
                "Endgame": "Choke-point pushes, trade lines, and surprise Onager cuts.",
            },
            "typicalSettings": {"players": "4v4 (8p)", "popCap": "200–225", "mods": "Custom Map (auto-download)"},
            "recommendedCivs": [
                {"civ": "Celts", "note": "Siege Onager + Halberdier powerhouse"},
                {"civ": "Bohemians", "note": "Houfnice cannons control chokes"},
                {"civ": "Mongols", "note": "Drill Siege Rams slice walls"},
            ],
        },
    ),
    (
        re.compile(r"bamboo\s*nothing|forest\s*nothing", re.I),
        {
            "whatItIs": "Entire map buried in dense trees — chop tunnels outward to carve farms, trade lanes, and surprise war corridors.",
            "rulesAndEtiquette": [
                "Expect long games (60–120+ min); Siege Onagers clear lanes.",
                "Check lobby titles for 3x/10x shared-civ mods.",
            ],
            "howItPlaysOut": {
                "Opening": "Pack Villagers on woodlines and tuck farms inside carved alcoves.",
                "Midgame": "Use Market gold and carve allied trade roads.",
                "Endgame": "Sudden Onager cuts release maxed Imperial armies.",
            },
            "typicalSettings": {"players": "4v4 / FFA", "popCap": "200–500", "mods": "Custom Map"},
            "recommendedCivs": [
                {"civ": "Khmer", "note": "No building prerequisites saves tile space"},
                {"civ": "Celts", "note": "Faster lumberjacks tunnel quickest"},
                {"civ": "Saracens", "note": "Superior Market rates"},
            ],
        },
    ),
    (
        re.compile(r"\bland\s*nomad\b", re.I),
        {
            "whatItIs": "Classic unranked start: scattered Villagers on land with no Town Center. Group up fast, drop your TC, and brawl.",
            "rulesAndEtiquette": [
                "Unwritten rule: no Villager fighting before first Town Centers stand.",
                "Watch for 'rdm civ' and Elo tags in the title.",
            ],
            "howItPlaysOut": {
                "Opening": "Sprint Villagers together to plant TC on wood + hunt/gold.",
                "Midgame": "Castle drops and mobile cavalry raids.",
                "Endgame": "4v4 map control and protected trade lines.",
            },
            "typicalSettings": {"players": "4v4 / FFA", "popCap": "200–250", "mods": "Built-in"},
            "recommendedCivs": [
                {"civ": "Spanish", "note": "Faster TC builders"},
                {"civ": "Persians", "note": "Extra starting resources"},
                {"civ": "Mongols", "note": "Fast hunt boom"},
            ],
        },
    ),
    (
        re.compile(r"\bblack\s*forest\b", re.I),
        {
            "whatItIs": "AoE2's classic closed team map: wall narrow dirt paths, boom huge, and clash with Imperial siege armies.",
            "rulesAndEtiquette": [
                "Flanks wall forward chokes; Pockets boom safely behind.",
                "Check titles for pop cap (300p/400p) and Elo range.",
            ],
            "howItPlaysOut": {
                "Opening": "Wall forward passes before scouts sneak in.",
                "Midgame": "Safe multi-TC boom toward Imperial deathballs.",
                "Endgame": "Onager and Bombard Cannon duels at gateways.",
            },
            "typicalSettings": {"players": "3v3 / 4v4", "popCap": "200–400", "mods": "Built-in"},
            "recommendedCivs": [
                {"civ": "Celts", "note": "Siege Onager + Halberdier"},
                {"civ": "Ethiopians", "note": "Torsion Engines splash damage"},
                {"civ": "Teutons", "note": "Armored infantry & Castles"},
            ],
        },
    ),
]


def _slugify(text: str, max_len: int = 56) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    if not s:
        # Preserve uniqueness for non-ASCII scenario titles using a short stable hash
        import hashlib
        s = "x-" + hashlib.sha1((text or "map").encode("utf-8")).hexdigest()[:10]
    return s[:max_len].strip("-")


def clean_map_display(raw_name: str) -> str:
    """Strip only trailing `(Scenario)`/`(Custom)`/`(Coop)` tags and underscores — never merges variants."""
    s = (raw_name or "").strip()
    s = _TRAILING_TAG_RE.sub("", s).strip()
    s = re.sub(r"^QS\s+", "", s, flags=re.I).strip()
    s = s.replace("_", " ")
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s or (raw_name or "Custom Map")


def is_placeholder_map_image(url: str | None) -> bool:
    if not url:
        return True
    u = str(url).lower()
    return "generic/generic.png" in u or u.endswith("/generic.png")


def build_mods_url(title: str) -> str:
    """Return official AoE2:DE Mods Directory search URL for a custom scenario or map."""
    q = _SEARCH_NOISE_RE.sub(" ", title or "")
    q = re.sub(r"[=_\-–|/:()]+", " ", q)
    q = re.sub(r"\s{2,}", " ", q).strip()
    # Keep search query concise so AoE Mods matches reliably
    tokens = q.split()
    query = " ".join(tokens[:5]) if tokens else (title or "").strip()
    return f"https://www.ageofempires.com/mods/?q={urllib.parse.quote_plus(query)}&game=2"


def match_curated_guide(title: str, civ_lookup: dict[str, str] | None = None) -> dict[str, Any] | None:
    lookup = civ_lookup or {}
    for pat, guide in _CURATED_GUIDE_PATTERNS:
        if pat.search(title or ""):
            out = dict(guide)
            out["recommendedCivs"] = [
                {
                    "civ": rc["civ"],
                    "civSlug": lookup.get(rc["civ"].lower(), rc["civ"].lower()),
                    "note": rc["note"],
                }
                for rc in guide.get("recommendedCivs", [])
            ]
            return out
    return None


def classify_catalog_entry(item: dict[str, Any]) -> tuple[str, str, str] | None:
    """Classify a lobby/match into a strictly un-grouped `(slug, title, kind)` tuple.

    - Custom scenarios (`scenario`) and custom maps (`custom_map`) are NEVER grouped together;
      every distinct mapName becomes its own catalog entry.
    - Built-in maps become `standard` entries (with only `QS ` prefix stripped).
    """
    raw_map = str(item.get("mapName") or "").strip()
    mode = str(item.get("gameModeName") or "").strip()
    scenario_id = str(item.get("scenario") or "").strip()
    if not raw_map or raw_map.lower() in {"unknown", "unknown map"}:
        return None

    ml = raw_map.lower()
    md = mode.lower()

    if "(scenario)" in ml or "(coop)" in ml or "custom scenario" in md or "co-op" in md or "coop" in md:
        kind = "scenario"
        prefix = "scenario-"
    elif "(custom)" in ml:
        kind = "custom_map"
        prefix = "custom-"
    elif scenario_id and scenario_id not in {"0", "None", ""}:
        kind = "scenario"
        prefix = "scenario-"
    else:
        kind = "standard"
        prefix = "standard-"

    title = clean_map_display(raw_map)
    slug = f"{prefix}{_slugify(title)}"
    return slug, title, kind


def is_vs_ai_lobby(item: dict[str, Any]) -> bool:
    """True if lobby has AI slots or explicitly targets vs-AI / Co-Op play."""
    if int(item.get("aiCount") or 0) > 0:
        return True
    mode = str(item.get("gameModeName") or "").lower()
    if "co-op" in mode or "coop" in mode:
        return True
    blob = f"{item.get('name') or ''} {item.get('mapName') or ''} {mode}"
    return bool(_VS_AI_RE.search(blob))


def noob_friendly_reason(item: dict[str, Any]) -> str | None:
    """Return why a lobby is beginner-friendly, or None if excluded/competitive."""
    title = str(item.get("name") or "").strip()
    if _NEGATIVE_NOOB_RE.search(title):
        return None
    if _POSITIVE_NOOB_RE.search(title):
        return "Noob Friendly"
    if is_vs_ai_lobby(item):
        return "vs AI"
    avg_elo = item.get("averageRating")
    avg_rank = item.get("avgRank")
    if isinstance(avg_elo, (int, float)) and 0 < avg_elo <= 1120:
        if not isinstance(avg_rank, (int, float)) or avg_rank > 10000:
            return "Beginner Elo"
    return None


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


def build_monthly_custom_snapshot(
    unranked_matches: list[dict[str, Any]],
    *,
    now_dt: datetime | None = None,
    days: int = 30,
) -> dict[str, Any]:
    """Record EVERY distinct custom scenario, custom map, and standard map played in the last 30 days."""
    now = now_dt or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=days)
    dedup: dict[int, dict[str, Any]] = {}
    for m in unranked_matches:
        mid = m.get("matchId")
        if not mid or m.get("leaderboardId") != "unranked":
            continue
        dt = _parse_iso(m.get("started"))
        if dt is None or dt < cutoff:
            continue
        dedup[int(mid)] = m

    counts: Counter[str] = Counter()
    meta_by_slug: dict[str, dict[str, Any]] = {}
    durations: dict[str, list[int]] = defaultdict(list)

    for m in dedup.values():
        classified = classify_catalog_entry(m)
        if not classified:
            continue
        slug, title, kind = classified
        counts[slug] += 1
        img = m.get("mapImageUrl")
        if slug not in meta_by_slug:
            meta_by_slug[slug] = {
                "title": title,
                "kind": kind,
                "mapName": str(m.get("mapName") or title),
                "mapImageUrl": None if is_placeholder_map_image(img) else img,
            }
        elif not meta_by_slug[slug].get("mapImageUrl") and not is_placeholder_map_image(img):
            meta_by_slug[slug]["mapImageUrl"] = img

        st = _parse_iso(m.get("started"))
        fn = _parse_iso(m.get("finished"))
        if st and fn and fn > st:
            dur = int((fn - st).total_seconds())
            if 60 <= dur <= 18000:
                durations[slug].append(dur)

    items_by_slug: dict[str, dict[str, Any]] = {}
    for slug, cnt in counts.items():
        md = meta_by_slug[slug]
        durs = durations.get(slug, [])
        items_by_slug[slug] = {
            "slug": slug,
            "title": md["title"],
            "kind": md["kind"],
            "mapName": md["mapName"],
            "mapImageUrl": md["mapImageUrl"],
            "matches30d": cnt,
            "avgDurationMin": round(sum(durs) / len(durs) / 60.0, 1) if durs else None,
        }

    return {
        "version": 3,
        "generatedAt": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "windowDays": days,
        "sampledUnrankedMatches30d": len(dedup),
        "itemsBySlug": items_by_slug,
    }


def _lobby_sort_key(lb: dict[str, Any]) -> tuple[Any, ...]:
    """Almost-full joinable lobbies first."""
    return (
        lb.get("openSlots", 0) == 1,
        float(lb.get("fillRatio") or 0.0),
        int(lb.get("filledSlots") or 0),
        int(lb.get("averageRating") or 0),
    )


def merge_open_lobby_hub(
    snapshot: dict[str, Any],
    open_lobbies: list[dict[str, Any]],
    *,
    civ_lookup: dict[str, str] | None = None,
    no_password: bool = True,
    limit: int = 200,
) -> dict[str, Any]:
    """Merge 30-day un-grouped catalog with live open joinable lobbies (almost-full first)."""
    items_map = snapshot.get("itemsBySlug") or {}
    lobbies_by_slug: dict[str, list[dict[str, Any]]] = defaultdict(list)
    live_meta: dict[str, dict[str, Any]] = {}
    noob_lobbies: list[dict[str, Any]] = []
    hidden_password_count = 0
    joinable_total = 0

    for lb in open_lobbies:
        if int(lb.get("openSlots") or 0) <= 0:
            continue
        if lb.get("password"):
            hidden_password_count += 1
            if no_password:
                continue

        classified = classify_catalog_entry(lb)
        if not classified:
            continue
        slug, title, kind = classified
        joinable_total += 1

        is_ai = is_vs_ai_lobby(lb)
        reason = noob_friendly_reason(lb)
        mods_url = build_mods_url(title) if kind in {"scenario", "custom_map"} else None
        img = None if is_placeholder_map_image(lb.get("mapImageUrl")) else lb.get("mapImageUrl")

        enriched = dict(lb)
        enriched["catalogSlug"] = slug
        enriched["mapTitle"] = title
        enriched["kind"] = kind
        enriched["modsUrl"] = mods_url
        enriched["isVsAi"] = is_ai
        enriched["isNoobFriendly"] = bool(reason)
        enriched["noobReason"] = reason
        if is_placeholder_map_image(enriched.get("mapImageUrl")):
            enriched["mapImageUrl"] = None

        lobbies_by_slug[slug].append(enriched)
        if slug not in live_meta:
            live_meta[slug] = {"title": title, "kind": kind, "mapName": str(lb.get("mapName") or title), "mapImageUrl": img}
        elif not live_meta[slug].get("mapImageUrl") and img:
            live_meta[slug]["mapImageUrl"] = img

        if reason:
            noob_lobbies.append(enriched)

    all_slugs = set(items_map.keys()) | set(lobbies_by_slug.keys())
    categories: list[dict[str, Any]] = []

    for slug in all_slugs:
        st = items_map.get(slug) or {}
        lm = live_meta.get(slug) or {}
        title = lm.get("title") or st.get("title") or slug
        kind = lm.get("kind") or st.get("kind") or "standard"
        map_img = lm.get("mapImageUrl") or st.get("mapImageUrl")
        if is_placeholder_map_image(map_img):
            map_img = None

        open_list = sorted(lobbies_by_slug.get(slug, []), key=_lobby_sort_key, reverse=True)
        m30 = int(st.get("matches30d") or 0)
        guide = match_curated_guide(title, civ_lookup)

        categories.append({
            "slug": slug,
            "title": title,
            "kind": kind,
            "kindLabel": KIND_LABELS.get(kind, "Map"),
            "mapImageUrl": map_img,
            "modsUrl": build_mods_url(title) if kind in {"scenario", "custom_map"} else None,
            "matches30d": m30,
            "avgDurationMin": st.get("avgDurationMin"),
            "openLobbyCount": len(open_list),
            "vsAiOpenCount": sum(1 for lb in open_list if lb.get("isVsAi")),
            "noobOpenCount": sum(1 for lb in open_list if lb.get("isNoobFriendly")),
            "openLobbies": open_list,
            "guide": guide,
        })

    # Rank live-open entries first, then by 30-day popularity
    categories.sort(key=lambda c: (c["openLobbyCount"] > 0, c["openLobbyCount"], c["matches30d"], c["title"].lower()), reverse=True)

    # Assign per-kind 30-day popularity rank so every tab shows #1 most-played cleanly
    for k in ("scenario", "custom_map", "standard"):
        k_items = [c for c in categories if c["kind"] == k]
        k_items.sort(key=lambda c: (c["matches30d"], c["openLobbyCount"]), reverse=True)
        for idx, c in enumerate(k_items, 1):
            c["rank"] = idx

    noob_lobbies.sort(key=_lobby_sort_key, reverse=True)

    counts = {
        "scenarioOpen": sum(c["openLobbyCount"] for c in categories if c["kind"] == "scenario"),
        "scenarioTotal30d": sum(1 for c in categories if c["kind"] == "scenario"),
        "customMapOpen": sum(c["openLobbyCount"] for c in categories if c["kind"] == "custom_map"),
        "customMapTotal30d": sum(1 for c in categories if c["kind"] == "custom_map"),
        "standardOpen": sum(c["openLobbyCount"] for c in categories if c["kind"] == "standard"),
        "standardTotal30d": sum(1 for c in categories if c["kind"] == "standard"),
        "noobOpen": len(noob_lobbies),
        "noobVsAiOpen": sum(1 for lb in noob_lobbies if lb.get("isVsAi")),
        "totalJoinableOpen": joinable_total,
        "hiddenPasswordCount": hidden_password_count,
    }

    return {
        "version": 3,
        "generatedAt": snapshot.get("generatedAt"),
        "windowDays": int(snapshot.get("windowDays") or 30),
        "sampledUnrankedMatches30d": int(snapshot.get("sampledUnrankedMatches30d") or 0),
        "noPassword": no_password,
        "counts": counts,
        "noobLobbies": noob_lobbies[:limit],
        "categories": categories[:limit],
    }
