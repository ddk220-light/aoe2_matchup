"""Data-backed SEO rankings, unit matchups, and civ-vs-civ insights for /civilizations/* pages.

Pulls directly from the golden V3 ranking and Matchup Advisor Revision 5 databases
with zero hardcoded stats or matchups. Scoped to Wave 1 (`PRIORITY_SEO_CIVS`) by
default; flipping `ENABLE_ALL_CIVS = True` extends the same pipeline to all 56 civs.
"""
from __future__ import annotations

from functools import lru_cache
import gzip
import json
import sqlite3

from tools.economy.advisor_eco import advisor_model_v5 as advisor_v5

from .content import UNIT_LINE_PAGES
from .sources import GOLDEN_DIR, REF_DB_PATH, connect_readonly

# Wave 1: Top 15 Search Console civilizations by 90-day impressions.
PRIORITY_SEO_CIVS: tuple[str, ...] = (
    'Japanese',
    'Poles',
    'Vietnamese',
    'Britons',
    'Portuguese',
    'Franks',
    'Hindustanis',
    'Huns',
    'Saracens',
    'Burgundians',
    'Ethiopians',
    'Vikings',
    'Spanish',
    'Bohemians',
    'Khmer',
)

# Flip to True after Wave 1 verification to roll out to all 56 civilizations.
ENABLE_ALL_CIVS = False

_LAND_FINAL_SCORE_TYPES = ('militia_value', 'ranged_effectiveness', 'stable_effectiveness')
_SIEGE_BUILD_NUMBER = '177723'
_SIEGE_LINES = ('trebuchet', 'bombard_cannon', 'ram')

# Unupgraded Castle-Age leftovers excluded from iconic matchup highlights.
_CASTLE_LEFTOVER_NAMES = frozenset({
    'Archer',
    'Battle Elephant',
    'Camel Rider',
    'Cavalry Archer',
    'Crossbowman',
    'Knight',
    'Light Cavalry',
    'Long Swordsman',
    'Mounted Crossbowman',
    'Pikeman',
    'Scorpion',
    'Skirmisher',
    'Steppe Lancer',
    'Two-Handed Swordsman',
})

_META_SUFFIXES = (
    'Compare simulated unit rankings, top matchups & counters for AoE2:DE.',
    'Compare full unit rankings, simulated matchups & counters.',
    'Simulated unit rankings, top matchups & counters.',
    'Simulated rankings, matchups & counters.',
    'Unit rankings, matchups & counters.',
)

_UNIT_LINE_BY_KEY = {page['line']: page for page in UNIT_LINE_PAGES}


def enabled_seo_civs() -> frozenset[str] | None:
    """Return the active civ allowlist, or None when all civs are enabled."""
    return None if ENABLE_ALL_CIVS else frozenset(PRIORITY_SEO_CIVS)


def is_seo_enabled(civ_name: str) -> bool:
    allowed = enabled_seo_civs()
    return allowed is None or civ_name in allowed


def _civ_slug(civ_name: str) -> str:
    return civ_name.lower()


@lru_cache(maxsize=1)
def _load_sources() -> dict:
    """Load golden ranking, reference, and Revision 5 advisor datasets once per build."""
    # 1. Landing-page reference DB (valid /vs/ route boundary).
    ref_conn = connect_readonly(REF_DB_PATH)
    try:
        landing_rows = ref_conn.execute(
            'SELECT civ_name, unit_slug, unit_name, age FROM ref_units'
        ).fetchall()
    finally:
        ref_conn.close()

    landing_keys: set[tuple[str, str]] = set()
    valid_civs: set[str] = set()
    main_imperial_names: dict[tuple[str, str], str] = {}
    for civ_name, unit_slug, unit_name, age in landing_rows:
        landing_keys.add((civ_name, unit_slug))
        valid_civs.add(civ_name)
        if age == 'Imperial' and unit_name:
            main_imperial_names[(civ_name, unit_slug)] = unit_name

    # 2. Rankings reference DB (display names for V3 ranking_roster ref_unit_ids).
    rank_ref_conn = connect_readonly(str(GOLDEN_DIR / 'aoe2_reference_rankings.db'))
    try:
        rank_ref_names = {
            row[0]: row[1]
            for row in rank_ref_conn.execute('SELECT id, unit_name FROM ref_units')
        }
    finally:
        rank_ref_conn.close()

    # 3. Derived V3 rankings DB (land rankings + standout #1-#3 siege rankings).
    derived_conn = connect_readonly(str(GOLDEN_DIR / 'derived_data_v3.db'))
    derived_conn.row_factory = sqlite3.Row
    try:
        build_key = json.loads(
            derived_conn.execute(
                "SELECT value_json FROM ranking_dataset WHERE key='build_key'"
            ).fetchone()[0]
        )
        land_totals = {
            r[0]: int(r[1])
            for r in derived_conn.execute(
                'SELECT line_slug, COUNT(*) FROM ranking_roster GROUP BY line_slug'
            )
        }
        siege_totals = {
            r[0]: int(r[1])
            for r in derived_conn.execute(
                """SELECT line_slug, COUNT(*) FROM battle_scores
                   WHERE age='imperial' AND build_number=? AND score_type='anti_building_score'
                   GROUP BY line_slug""",
                (_SIEGE_BUILD_NUMBER,),
            )
        }
        land_rows = [
            dict(r)
            for r in derived_conn.execute(
                """SELECT rr.civ_name, rr.unit_slug, rr.line_slug, rr.source_line,
                          rr.ref_unit_id, rr.is_unique,
                          bs.score_value, bs.rank, bs.median_delta
                   FROM ranking_roster rr
                   JOIN battle_scores bs
                     ON bs.civ_name = rr.civ_name
                    AND bs.unit_slug = rr.unit_slug
                    AND bs.line_slug = rr.line_slug
                   WHERE bs.age = 'imperial'
                     AND bs.build_number = ?
                     AND bs.score_type IN ('militia_value', 'ranged_effectiveness', 'stable_effectiveness')""",
                (build_key,),
            )
        ]
        siege_rows = [
            dict(r)
            for r in derived_conn.execute(
                """SELECT civ_name, unit_slug, line_slug, score_value, rank, median_delta
                   FROM battle_scores
                   WHERE age = 'imperial'
                     AND build_number = ?
                     AND score_type = 'anti_building_score'
                     AND line_slug IN ('trebuchet', 'bombard_cannon', 'ram')
                     AND rank <= 3
                     AND median_delta > 0""",
                (_SIEGE_BUILD_NUMBER,),
            )
        ]
    finally:
        derived_conn.close()

    land_ties: dict[tuple[str, int], int] = {}
    rank_info: dict[tuple[str, str], dict] = {}
    land_by_civ: dict[str, list[dict]] = {}
    for row in land_rows:
        row['unit_name'] = (
            rank_ref_names.get(row['ref_unit_id'])
            or main_imperial_names.get((row['civ_name'], row['unit_slug']))
            or row['unit_slug'].replace('_', ' ').title()
        )
        key = (row['line_slug'], int(row['rank']))
        land_ties[key] = land_ties.get(key, 0) + 1
        rank_info[(row['civ_name'], row['unit_slug'])] = row
        land_by_civ.setdefault(row['civ_name'], []).append(row)

    siege_by_civ: dict[str, list[dict]] = {}
    for row in siege_rows:
        row['unit_name'] = (
            main_imperial_names.get((row['civ_name'], row['unit_slug']))
            or row['unit_slug'].replace('_', ' ').title()
        )
        siege_by_civ.setdefault(row['civ_name'], []).append(row)

    # 4. Advisor matchup matrix + Revision 5 value_a metrics + siege rules.
    adv_conn = connect_readonly(str(GOLDEN_DIR / 'civ_matchups_first_pass.db'))
    try:
        adv_units: dict[int, dict] = {}
        adv_by_civ: dict[str, list[int]] = {}
        for _uid, raw_json in adv_conn.execute('SELECT id, data FROM units'):
            unit = json.loads(raw_json)
            adv_units[unit['id']] = unit
            adv_by_civ.setdefault(unit['civilization'], []).append(unit['id'])
        for ids in adv_by_civ.values():
            ids.sort()
        cells = {
            (r[0], r[1]): (r[2], int(r[3]), int(r[4]))
            for r in adv_conn.execute('SELECT a, b, outcome, count_a, count_b FROM cells')
        }
    finally:
        adv_conn.close()

    metrics_raw = json.loads(
        gzip.decompress((GOLDEN_DIR / 'advisor_cell_metrics.json.gz').read_bytes())
    )
    values: dict[tuple[int, int], float] = {}
    for uid_a, uid_b, val in metrics_raw.get('cells', []):
        values[(uid_a, uid_b)] = float(val)
        values[(uid_b, uid_a)] = -float(val)

    siege_path = GOLDEN_DIR / 'advisor_siege.json'
    siege_data = json.loads(siege_path.read_text()) if siege_path.exists() else None

    # Precompute Revision 5 normalized pair scores across all 56x55 civ matchups (~0.5s).
    adv_civs = sorted(adv_by_civ)
    pair_metrics: dict[tuple[str, str], tuple[float, float]] = {}
    for ca in adv_civs:
        own_ids = adv_by_civ[ca]
        for cb in adv_civs:
            if ca == cb:
                continue
            enemy_ids = adv_by_civ[cb]
            rows = [
                (i, j, None, None, 0, 0, '', 0, 0, values.get((i, j), 0.0))
                for i in own_ids
                for j in enemy_ids
            ]
            result = advisor_v5.plan(rows, adv_units, siege=siege_data)
            m_sum = sum(result['multiplier'].values()) or 1.0
            pair_metrics[(ca, cb)] = (
                result['pairScore'] / m_sum,
                result['pairBeaten'] / m_sum,
            )

    # Precompute iconic Imperial-grade opponent pool for unit-vs-unit highlights.
    iconic_opponent_ids: list[int] = []
    for uid, unit in sorted(adv_units.items()):
        civ = unit['civilization']
        key = (civ, unit['slug'])
        if key not in landing_keys or civ not in valid_civs:
            continue
        if unit['name'] in _CASTLE_LEFTOVER_NAMES:
            continue
        ri = rank_info.get(key)
        if not ri:
            continue
        tc = land_ties.get((ri['line_slug'], int(ri['rank'])), 1)
        # Skip mass-tied generic units (e.g., 22 identical generic Heavy Scorpions).
        if not ri['is_unique'] and tc >= 8:
            continue
        if int(ri['rank']) <= 15 and float(ri['score_value']) >= 45.0 and float(ri['median_delta']) > 0.0:
            iconic_opponent_ids.append(uid)

    return {
        'landing_keys': landing_keys,
        'valid_civs': valid_civs,
        'land_totals': land_totals,
        'siege_totals': siege_totals,
        'land_ties': land_ties,
        'rank_info': rank_info,
        'land_by_civ': land_by_civ,
        'siege_by_civ': siege_by_civ,
        'adv_units': adv_units,
        'adv_by_civ': adv_by_civ,
        'adv_civs': adv_civs,
        'cells': cells,
        'values': values,
        'pair_metrics': pair_metrics,
        'iconic_opponent_ids': iconic_opponent_ids,
    }


def _line_page(source_line: str, line_slug: str) -> dict:
    return _UNIT_LINE_BY_KEY.get(source_line) or _UNIT_LINE_BY_KEY[line_slug]


def _top_ranked_units(civ_name: str, src: dict) -> list[dict]:
    """Return 3-4 standout ranked units for a civ, sorted by line_rank asc, score desc."""
    land_totals = src['land_totals']
    siege_totals = src['siege_totals']
    land_ties = src['land_ties']

    candidates: list[dict] = []
    for row in src['land_by_civ'].get(civ_name, []):
        line_slug = row['line_slug']
        source_line = row['source_line']
        rank = int(row['rank'])
        score = round(float(row['score_value']), 1)
        delta = float(row['median_delta'])
        tc = land_ties.get((line_slug, rank), 1)
        page = _line_page(source_line, line_slug)
        distinctive = (bool(row['is_unique']) and delta >= 0.0) or (tc <= 5 and delta >= 0.5)
        candidates.append({
            'unit_name': row['unit_name'],
            'line_label': page['short'],
            'line_rank': rank,
            'line_total': land_totals[line_slug],
            'score': score,
            'unit_line_url': '/units/' + page['url'],
            '_distinctive': distinctive,
            '_delta': delta,
        })

    for row in src['siege_by_civ'].get(civ_name, []):
        line_slug = row['line_slug']
        page = _line_page(line_slug, line_slug)
        candidates.append({
            'unit_name': row['unit_name'],
            'line_label': page['short'],
            'line_rank': int(row['rank']),
            'line_total': siege_totals[line_slug],
            'score': round(float(row['score_value']), 1),
            'unit_line_url': '/units/' + page['url'],
            '_distinctive': True,
            '_delta': float(row['median_delta']),
        })

    # Deduplicate by unit_name keeping the best rank/score entry.
    candidates.sort(key=lambda item: (item['line_rank'], -item['score'], item['unit_name']))
    deduped: list[dict] = []
    seen_names: set[str] = set()
    for item in candidates:
        if item['unit_name'] in seen_names:
            continue
        seen_names.add(item['unit_name'])
        deduped.append(item)

    # Prefer distinctive (bonused/unique) units ranked <= 30, then fill from above-median units.
    distinctive_top = [c for c in deduped if c['_distinctive'] and c['line_rank'] <= 30]
    above_median = [c for c in deduped if c not in distinctive_top and c['_delta'] > 0.0]
    fallback = [c for c in deduped if c not in distinctive_top and c not in above_median]

    picked = (distinctive_top + above_median)[:4]
    if len(picked) < 3:
        picked = (picked + fallback)[:3]

    picked.sort(key=lambda item: (item['line_rank'], -item['score'], item['unit_name']))
    return [
        {
            'unit_name': item['unit_name'],
            'line_label': item['line_label'],
            'line_rank': item['line_rank'],
            'line_total': item['line_total'],
            'score': item['score'],
            'unit_line_url': item['unit_line_url'],
        }
        for item in picked
    ]


def _get_directed_cell(cells: dict, uid_a: int, uid_b: int) -> tuple[str, int, int] | None:
    cell = cells.get((uid_a, uid_b))
    if cell is not None:
        return cell
    rev = cells.get((uid_b, uid_a))
    if rev is None:
        return None
    outcome, count_b, count_a = rev
    if outcome == 'a_win':
        outcome = 'b_win'
    elif outcome == 'b_win':
        outcome = 'a_win'
    return outcome, count_a, count_b


def _unit_matchups(civ_name: str, src: dict) -> tuple[list[dict], list[dict]]:
    """Return (favorable_matchups, hard_counters): 3 each, anchored on the civ's top units."""
    landing_keys = src['landing_keys']
    valid_civs = src['valid_civs']
    if civ_name not in valid_civs:
        return [], []

    adv_units = src['adv_units']
    rank_info = src['rank_info']
    land_ties = src['land_ties']
    cells = src['cells']
    values = src['values']
    iconic_ids = src['iconic_opponent_ids']

    # Rank this civ's own Imperial landing-valid units in distinctive priority order.
    own_candidates: list[tuple[bool, int, float, float, int]] = []
    for uid in src['adv_by_civ'].get(civ_name, []):
        unit = adv_units[uid]
        key = (civ_name, unit['slug'])
        if key not in landing_keys or unit['name'] in _CASTLE_LEFTOVER_NAMES:
            continue
        ri = rank_info.get(key)
        if not ri:
            continue
        tc = land_ties.get((ri['line_slug'], int(ri['rank'])), 1)
        # Do not anchor on mass-tied generic Heavy Scorpions unless it is a unique unit.
        if not ri['is_unique'] and tc >= 8 and unit['line'] == 'scorpion':
            continue
        delta = float(ri['median_delta'])
        distinctive = (bool(ri['is_unique']) and delta >= 0.0) or (tc <= 5 and delta >= 0.5)
        own_candidates.append((distinctive, int(ri['rank']), -float(ri['score_value']), delta, uid))

    dist = sorted([c for c in own_candidates if c[0] and c[1] <= 35], key=lambda x: (x[1], x[2], x[4]))
    rest = sorted([c for c in own_candidates if c not in dist and c[3] > 0.0], key=lambda x: (x[1], x[2], x[4]))
    fallback = sorted([c for c in own_candidates if c not in dist and c not in rest], key=lambda x: (x[1], x[2], x[4]))
    anchors = [c[4] for c in (dist + rest + fallback)]
    if not anchors:
        return [], []

    def pick_side(is_favorable: bool) -> list[dict]:
        picked: list[tuple[float, int, int, int, int]] = []
        used_opp_civs: set[str] = set()
        used_opp_names: set[str] = set()
        used_pairs: set[tuple[int, int]] = set()

        def best_for_anchor(uid_a: int, min_abs_val: float, require_unique_name: bool):
            best = None
            for uid_b in iconic_ids:
                if (uid_a, uid_b) in used_pairs:
                    continue
                ub = adv_units[uid_b]
                opp_civ = ub['civilization']
                if opp_civ == civ_name or opp_civ in used_opp_civs:
                    continue
                if require_unique_name and ub['name'] in used_opp_names:
                    continue
                cell = _get_directed_cell(cells, uid_a, uid_b)
                if cell is None:
                    continue
                outcome, count_a, count_b = cell
                val = values.get((uid_a, uid_b), 0.0)
                if is_favorable:
                    if outcome != 'a_win' or val < min_abs_val:
                        continue
                else:
                    if outcome != 'b_win' or val > -min_abs_val:
                        continue
                b_ri = rank_info[(opp_civ, ub['slug'])]
                margin = min(abs(val), 1.6)
                opp_quality = (
                    0.5
                    + 0.35 * (1.0 - (int(b_ri['rank']) - 1) / 16.0)
                    + (0.15 if b_ri['is_unique'] else 0.0)
                )
                cand = (margin * opp_quality, uid_a, uid_b, count_a, count_b)
                if best is None or (cand[0], -cand[2]) > (best[0], -best[2]):
                    best = cand
            return best

        # Pass 1: one decisive matchup per top anchor unit (maximizing own-unit diversity).
        for uid_a in anchors:
            if len(picked) == 3:
                break
            best = best_for_anchor(uid_a, min_abs_val=0.35, require_unique_name=True)
            if best is not None:
                picked.append(best)
                used_opp_civs.add(adv_units[best[2]]['civilization'])
                used_opp_names.add(adv_units[best[2]]['name'])
                used_pairs.add((best[1], best[2]))

        # Pass 2 fallback if fewer than 3 found: allow a lower margin or second matchup on top anchors.
        if len(picked) < 3:
            for uid_a in anchors:
                if len(picked) == 3:
                    break
                best = best_for_anchor(uid_a, min_abs_val=0.01, require_unique_name=False)
                if best is not None:
                    picked.append(best)
                    used_opp_civs.add(adv_units[best[2]]['civilization'])
                    used_opp_names.add(adv_units[best[2]]['name'])
                    used_pairs.add((best[1], best[2]))

        rows = []
        for _score, uid_a, uid_b, count_a, count_b in picked:
            ua = adv_units[uid_a]
            ub = adv_units[uid_b]
            rows.append({
                'own_unit': ua['name'],
                'own_slug': ua['slug'],
                'opp_civ': ub['civilization'],
                'opp_unit': ub['name'],
                'opp_slug': ub['slug'],
                'count_a': count_a,
                'count_b': count_b,
                'url': f"/vs/{civ_name}/{ua['slug']}/{ub['civilization']}/{ub['slug']}",
            })
        return rows

    return pick_side(True), pick_side(False)


def _civ_matchup_summary(civ_name: str, src: dict) -> tuple[list[dict], list[dict]]:
    """Return (best_civs, tough_civs): top 3 and bottom 3 opponents by Revision 5 net pair score."""
    pair_metrics = src['pair_metrics']
    scored: list[tuple[float, float, str]] = []
    for opp in src['adv_civs']:
        if opp == civ_name:
            continue
        score_a, beaten_a = pair_metrics[(civ_name, opp)]
        score_b, beaten_b = pair_metrics[(opp, civ_name)]
        scored.append((score_a - score_b, beaten_a - beaten_b, opp))

    scored.sort(key=lambda item: (-item[0], -item[1], item[2]))
    best = [
        {'name': opp, 'slug': _civ_slug(opp), 'url': '/civilizations/' + _civ_slug(opp)}
        for _ns, _nb, opp in scored[:3]
    ]
    tough = [
        {'name': opp, 'slug': _civ_slug(opp), 'url': '/civilizations/' + _civ_slug(opp)}
        for _ns, _nb, opp in reversed(scored[-3:])
    ]
    return best, tough


def build_meta_description(civ_name: str, top_ranked_units: list[dict]) -> str:
    """Build a crisp 125-160 char meta description leading with top ranked units."""
    prefix = f'{civ_name} AoE2 best units: '

    def format_units(items: list[dict], compact: bool = False) -> str:
        parts = []
        for item in items:
            name = item['unit_name']
            if compact:
                name = (
                    name.replace('Heavy Cavalry Archer', 'Heavy Cav Archer')
                    .replace('Heavy Mounted Crossbowman', 'Mounted Crossbowman')
                )
            parts.append(f"#{item['line_rank']} {name}")
        return ', '.join(parts)

    candidates: list[tuple[int, int, int, str]] = []
    for count in (min(4, len(top_ranked_units)), min(3, len(top_ranked_units)), min(2, len(top_ranked_units))):
        if count <= 0:
            continue
        for compact in (False, True):
            body = f'{prefix}{format_units(top_ranked_units[:count], compact=compact)}. '
            for suffix in _META_SUFFIXES:
                text = body + suffix
                if 125 <= len(text) <= 160:
                    candidates.append((count, 0 if not compact else -1, len(text), text))
                    break

    if candidates:
        candidates.sort(key=lambda item: (-item[0], -item[1], -item[2]))
        return candidates[0][3]

    for count in (min(3, len(top_ranked_units)), min(2, len(top_ranked_units)), min(1, len(top_ranked_units))):
        if count <= 0:
            continue
        body = f'{prefix}{format_units(top_ranked_units[:count], compact=True)}. '
        for suffix in reversed(_META_SUFFIXES):
            text = body + suffix
            if len(text) <= 160:
                return text

    return f'{civ_name} AoE2 best units: simulated unit rankings, top matchups & counters.'


@lru_cache(maxsize=64)
def _compute_civ_insights(civ_name: str) -> dict:
    src = _load_sources()
    top_units = _top_ranked_units(civ_name, src)
    favorable, hard_counters = _unit_matchups(civ_name, src)
    best_civs, tough_civs = _civ_matchup_summary(civ_name, src)
    return {
        'top_ranked_units': top_units,
        'favorable_matchups': favorable,
        'hard_counters': hard_counters,
        'best_civs': best_civs,
        'tough_civs': tough_civs,
        'meta_description': build_meta_description(civ_name, top_units),
    }


def civ_seo_insights(civ_name: str, *, force: bool = False) -> dict | None:
    """Return SEO insights for ``civ_name`` if enabled (or ``force=True``), else None."""
    if not force and not is_seo_enabled(civ_name):
        return None
    return _compute_civ_insights(civ_name)


def all_civ_seo_verdict_pairs() -> list[tuple[str, str, str, str]]:
    """Return every (civ_a, slug_a, civ_b, slug_b) pair surfaced across enabled civ pages."""
    src = _load_sources()
    allowed = enabled_seo_civs()
    civ_names = sorted(src['adv_civs']) if allowed is None else list(PRIORITY_SEO_CIVS)
    pairs: list[tuple[str, str, str, str]] = []
    seen: set[tuple[str, str, str, str]] = set()
    for civ_name in civ_names:
        insights = civ_seo_insights(civ_name)
        if not insights:
            continue
        for row in insights['favorable_matchups'] + insights['hard_counters']:
            pair = (civ_name, row['own_slug'], row['opp_civ'], row['opp_slug'])
            if pair not in seen:
                seen.add(pair)
                pairs.append(pair)
    return pairs
