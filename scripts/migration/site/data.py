"""Page data that only the published pages need (moved from the website's HTML routes).

Matchup hub and landing data come from the reference DB; the rankings overview
reuses the API's unit-line projection so the two cannot diverge.
"""
from functools import lru_cache
import gzip
import json
import sqlite3

from .content import POPULAR_MATCHUPS
from .sources import GOLDEN_DIR, REF_DB_PATH, connect_readonly, unit_line_data


def _reference():
    conn = connect_readonly(REF_DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@lru_cache(maxsize=1)
def _advisor_verdict_lookup():
    """Load pre-computed equal-resource matchup verdicts from the advisor DB."""
    db_path = GOLDEN_DIR / "civ_matchups_first_pass.db"
    metrics_path = GOLDEN_DIR / "advisor_cell_metrics.json.gz"
    if not db_path.exists():
        return {}, {}
    conn = connect_readonly(db_path)
    try:
        units = {}
        for row in conn.execute("SELECT id, data FROM units"):
            d = json.loads(row[1])
            units[f"{d['civilization']}/{d['slug']}"] = d["id"]
        cells = {
            (r[0], r[1]): (r[2], r[3], r[4], r[5])
            for r in conn.execute("SELECT a, b, outcome, evidence_type, count_a, count_b FROM cells")
        }
    finally:
        conn.close()
    metrics = {}
    if metrics_path.exists():
        raw = json.loads(gzip.decompress(metrics_path.read_bytes()))
        metrics = {(r[0], r[1]): r[2] for r in raw.get("cells", [])}
    return units, (cells, metrics)


def landing_verdict(civ_a, unit_a, civ_b, unit_b):
    """Return pre-computed equal-resource verdict dict for (a, b), or None."""
    units, payload = _advisor_verdict_lookup()
    if not units:
        return None
    cells, metrics = payload
    uid_a = units.get(f"{civ_a}/{unit_a}")
    uid_b = units.get(f"{civ_b}/{unit_b}")
    if uid_a is None or uid_b is None:
        return None
    if uid_a == uid_b:
        return {"winner": "tie", "count_a": 27, "count_b": 27, "outcome": "equivalent"}
    swapped = False
    cell = cells.get((uid_a, uid_b))
    val = metrics.get((uid_a, uid_b))
    if cell is None:
        cell = cells.get((uid_b, uid_a))
        val = metrics.get((uid_b, uid_a))
        swapped = True
    if cell is None:
        return None
    outcome, _evidence, ca, cb = cell
    if swapped:
        ca, cb = cb, ca
        if outcome == "a_win":
            outcome = "b_win"
        elif outcome == "b_win":
            outcome = "a_win"
        if val is not None:
            val = -val
    if outcome == "a_win":
        winner = "a"
    elif outcome == "b_win":
        winner = "b"
    elif outcome == "close_uncertain" and val is not None and val != 0:
        winner = "a" if val > 0 else "b"
    else:
        winner = "tie"
    return {"winner": winner, "count_a": int(ca), "count_b": int(cb), "outcome": outcome}


def all_landing_verdicts(pairs):
    """Build compact verdict lookup keyed by 'civA/unitA|civB/unitB' for landing pairs."""
    out = {}
    for ca, ua, cb, ub in pairs:
        v = landing_verdict(ca, ua, cb, ub)
        if v is not None:
            out[f"{ca}/{ua}|{cb}/{ub}"] = v
    return out


@lru_cache(maxsize=1)
def unique_units_list():
    """Cached [(civ, slug, name)] — one unique unit per civ (Elite preferred).

    Shared by the related-matchups cross-linker so every /vs/ landing page links
    to a handful of siblings. Without these internal links the landing pages are
    orphans (reachable only via sitemap.xml), which crawlers heavily deprioritize."""
    conn = _reference()
    rows = conn.execute(
        """SELECT civ_name, unit_slug, unit_name FROM ref_units
           WHERE age='Imperial' AND unit_slug LIKE '%\\_%' ESCAPE '\\'
           ORDER BY civ_name, unit_slug""").fetchall()
    conn.close()
    by_civ = {}  # civ -> (slug, name), elite_* taking precedence
    for r in rows:
        civ, slug, name = r["civ_name"], r["unit_slug"], r["unit_name"]
        if not slug.endswith("_" + civ.lower()):
            continue
        existing = by_civ.get(civ)
        if existing is None or (slug.startswith("elite_") and not existing[0].startswith("elite_")):
            by_civ[civ] = (slug, name or slug.replace("_", " ").title())
    return [(civ, slug, name) for civ, (slug, name) in sorted(by_civ.items())]


def load_unit_for_landing(civ_name, unit_slug):
    """ref_units row for a /vs/ landing page (Imperial preferred), or None."""
    conn = _reference()
    row = conn.execute("SELECT * FROM ref_units WHERE civ_name=? AND unit_slug=? AND age='Imperial'",
                       (civ_name, unit_slug)).fetchone()
    if not row:
        row = conn.execute("SELECT * FROM ref_units WHERE civ_name=? AND unit_slug=?",
                           (civ_name, unit_slug)).fetchone()
    conn.close()
    return dict(row) if row else None


def popular_matchup_links():
    """[(label, url)] for the curated popular matchups."""
    out = []
    for m in POPULAR_MATCHUPS:
        (ca, ua), (cb, ub) = m["a"], m["b"]
        out.append((m["label"], f"/vs/{ca}/{ua}/{cb}/{ub}"))
    return out


def matchup_seed_pairs(limit_per_side=200):
    """(civ_a, slug_a, civ_b, slug_b) for the sitemap: every unique unit (one per
    civ, Elite preferred) vs every other unique unit."""
    conn = _reference()
    rows = conn.execute(
        """SELECT civ_name, unit_slug
           FROM ref_units
           WHERE age='Imperial' AND unit_slug LIKE '%\\_%' ESCAPE '\\'
           ORDER BY civ_name, unit_slug""").fetchall()
    conn.close()
    by_civ = {}  # civ -> slug, with elite_* taking precedence
    for r in rows:
        civ, slug = r["civ_name"], r["unit_slug"]
        # Slugs that end with civ name (lowercased) are uniques: e.g. "berserk_vikings"
        if not slug.endswith("_" + civ.lower()):
            continue
        existing = by_civ.get(civ)
        if existing is None or (slug.startswith("elite_") and not existing.startswith("elite_")):
            by_civ[civ] = slug
    uniques = sorted(by_civ.items())[:limit_per_side]
    pairs = []
    for i, a in enumerate(uniques):
        for b in uniques[i + 1:]:
            pairs.append((a[0], a[1], b[0], b[1]))
    return pairs


def matchup_groups():
    """The /matchups hub: each unordered unique-unit matchup exactly once (civ A
    vs civ B where A precedes B), grouped by the first civ."""
    uniques = unique_units_list()
    groups = []
    for i, (civ_a, slug_a, name_a) in enumerate(uniques):
        links = [{"url": f"/vs/{civ_a}/{slug_a}/{civ_b}/{slug_b}", "label": f"{name_a} vs {name_b}"}
                 for j, (civ_b, slug_b, name_b) in enumerate(uniques) if j > i]
        if links:
            groups.append({"civ": civ_a, "unit": name_a, "links": links})
    return groups


# Headline categories for the server-rendered "Rankings at a glance" section.
RANKINGS_HEADLINE_LINES = [
    ("infantry", "Infantry"),
    ("archery", "Archers & Gunpowder"),
    ("stable", "Cavalry"),
    ("siege", "Siege"),
    ("naval", "Naval"),
]


def ranking_score(unit):
    """The one published final ranking score for a unit, or None."""
    value = unit.get("ranking_score")
    return value if isinstance(value, (int, float)) else None


def rankings_overview(top_n=8):
    """Top units per headline category by the published final score."""
    out = []
    for line_slug, label in RANKINGS_HEADLINE_LINES:
        line = unit_line_data(line_slug) or {}
        scored = []
        for u in line.get("imperial", []):
            s = ranking_score(u)
            if s is None:
                continue
            scored.append({"civ": u["civ_name"], "name": u.get("unit_name") or u["unit_slug"],
                           "slug": u["unit_slug"], "score": round(s, 1)})
        scored.sort(key=lambda x: x["score"], reverse=True)
        out.append({"line_slug": line_slug, "label": label, "units": scored[:top_n]})
    return out
