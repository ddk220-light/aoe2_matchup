"""Tests for Wave 1 Civilization Pages SEO & DB Rankings upgrade."""
import json
from pathlib import Path

from scripts.migration.site import civ_seo, content, data, pages, sources

ROOT = Path(__file__).resolve().parents[1]
VALID_UNIT_LINE_URLS = {'/units/' + page['url'] for page in content.UNIT_LINE_PAGES}
EXPECTED_WAVE_1 = (
    'Japanese', 'Poles', 'Vietnamese', 'Britons', 'Portuguese',
    'Franks', 'Hindustanis', 'Huns', 'Saracens', 'Burgundians',
    'Ethiopians', 'Vikings', 'Spanish', 'Bohemians', 'Khmer',
)


def _meta(page, key):
    for tag in page['meta']:
        if key in (tag.get('name'), tag.get('property')):
            return tag['content']
    return None


def test_wave1_scope_and_non_wave1_untouched():
    assert civ_seo.PRIORITY_SEO_CIVS == EXPECTED_WAVE_1
    assert len(civ_seo.PRIORITY_SEO_CIVS) == 15
    assert civ_seo.ENABLE_ALL_CIVS is False

    all_civs = sources.page_civilizations()
    assert len(all_civs) == 56
    wave1 = set(EXPECTED_WAVE_1)
    others = [c for c in all_civs if c not in wave1]
    assert len(others) == 41

    for civ in others:
        assert civ_seo.civ_seo_insights(civ) is None, civ


def test_wave1_rankings_and_meta_descriptions():
    overview = {civ['name']: civ for civ in sources.civilization_overview()}
    seen_descriptions = set()

    for civ_name in EXPECTED_WAVE_1:
        insights = civ_seo.civ_seo_insights(civ_name)
        assert insights is not None, civ_name

        top_units = insights['top_ranked_units']
        assert 3 <= len(top_units) <= 4, civ_name
        assert len({u['unit_name'] for u in top_units}) == len(top_units), civ_name
        assert top_units == sorted(top_units, key=lambda u: (u['line_rank'], -u['score'], u['unit_name']))
        for u in top_units:
            assert 1 <= u['line_rank'] <= u['line_total'], (civ_name, u)
            assert u['unit_line_url'] in VALID_UNIT_LINE_URLS, (civ_name, u)
            assert u['line_label'], (civ_name, u)
            assert isinstance(u['score'], float) and u['score'] == round(u['score'], 1), (civ_name, u)

        desc = insights['meta_description']
        assert 110 <= len(desc) <= 160, (civ_name, len(desc), desc)
        assert desc.startswith(f'{civ_name} AoE2 best units: #'), (civ_name, desc)
        assert desc.endswith('.'), (civ_name, desc)
        assert desc not in seen_descriptions, (civ_name, desc)
        seen_descriptions.add(desc)

        head = pages.civilization_head(overview[civ_name], seo_insights=insights)
        assert head['title'] == f'{civ_name} — AoE2 Civilization: Best Units & Strategy'
        assert _meta(head, 'description') == desc
        assert _meta(head, 'og:description') == desc
        assert _meta(head, 'twitter:description') == desc


def test_wave1_unit_matchups_and_civ_summaries():
    valid_civs = sources.valid_civilizations()
    all_page_slugs = {c.lower() for c in sources.page_civilizations()}
    src = civ_seo._load_sources()
    rank_info = src['rank_info']
    verdict_pairs = set(civ_seo.all_civ_seo_verdict_pairs())

    for civ_name in EXPECTED_WAVE_1:
        insights = civ_seo.civ_seo_insights(civ_name)
        assert insights is not None

        for key, expected_winner in (('favorable_matchups', 'a'), ('hard_counters', 'b')):
            rows = insights[key]
            assert len(rows) == 3, (civ_name, key, rows)
            assert len({r['own_slug'] for r in rows}) >= 2, (civ_name, key, rows)
            assert len({r['opp_civ'] for r in rows}) == 3, (civ_name, key, rows)
            for row in rows:
                assert row['opp_civ'] != civ_name
                assert row['opp_civ'] in valid_civs
                assert row['opp_unit'] not in civ_seo._CASTLE_LEFTOVER_NAMES
                assert row['url'] == f"/vs/{civ_name}/{row['own_slug']}/{row['opp_civ']}/{row['opp_slug']}"
                assert data.load_unit_for_landing(civ_name, row['own_slug']) is not None
                assert data.load_unit_for_landing(row['opp_civ'], row['opp_slug']) is not None
                opp_ri = rank_info[(row['opp_civ'], row['opp_slug'])]
                assert int(opp_ri['rank']) <= 15 and float(opp_ri['score_value']) >= 45.0
                verdict = data.landing_verdict(civ_name, row['own_slug'], row['opp_civ'], row['opp_slug'])
                assert verdict is not None and verdict['winner'] == expected_winner, (civ_name, row, verdict)
                assert (civ_name, row['own_slug'], row['opp_civ'], row['opp_slug']) in verdict_pairs

        best_civs = insights['best_civs']
        tough_civs = insights['tough_civs']
        assert len(best_civs) == 3 and len(tough_civs) == 3
        best_names = {c['name'] for c in best_civs}
        tough_names = {c['name'] for c in tough_civs}
        assert len(best_names) == 3 and len(tough_names) == 3
        assert not (best_names & tough_names)
        assert civ_name not in best_names and civ_name not in tough_names
        for entry in best_civs + tough_civs:
            assert entry['slug'] in all_page_slugs
            assert entry['url'] == '/civilizations/' + entry['slug']


def test_generated_release_files_match_wave1_contract():
    civ_pages_path = ROOT / 'apps/web/src/generated/civilization-pages.json'
    rem_pages_path = ROOT / 'apps/web/src/generated/remaining-pages.json'
    strategies_path = ROOT / 'apps/backend/aoe2_api/data/civilization-strategies.json'

    civ_pages = json.loads(civ_pages_path.read_text())['pages']
    rem_pages = json.loads(rem_pages_path.read_text())
    strategies = json.loads(strategies_path.read_text())['descriptions']
    verdicts = rem_pages['landing_verdicts']
    landing_units = rem_pages['landing_units']

    wave1_slugs = {c.lower() for c in EXPECTED_WAVE_1}
    assert len(civ_pages) == 56

    for slug, page in civ_pages.items():
        name = page['name']
        assert page['title'] == f'{name} — AoE2 Civilization: Best Units & Strategy'
        if name in strategies:
            assert page['strategy'] == strategies[name], name

        if slug in wave1_slugs:
            insights = page.get('seo_insights')
            assert insights is not None, name
            assert _meta(page, 'description') == insights['meta_description']
            for row in insights['favorable_matchups'] + insights['hard_counters']:
                a_key = f"{name}/{row['own_slug']}"
                b_key = f"{row['opp_civ']}/{row['opp_slug']}"
                assert a_key in landing_units and b_key in landing_units, (name, row)
                assert f'{a_key}|{b_key}' in verdicts, (name, row)
        else:
            assert 'seo_insights' not in page, name
            assert _meta(page, 'description').startswith(
                f'{name} in Age of Empires II — strongest fully-upgraded units by role, tiers, and strategy.'
            ), name
