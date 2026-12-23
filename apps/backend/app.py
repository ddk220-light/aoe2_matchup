"""Thin Vercel entrypoint around the frozen, read-only API package.

The API package (aoe2_api) and the aoe2x library are imported from the sealed
runtime/ directory that scripts/migration/prepare_release.py writes, never from
the source tree next to this file.
"""
import importlib
import json
import os
from pathlib import Path
import sys
import time
import resource
import uuid

from flask import abort, g, jsonify, request
from advisor_cache import ExactCache

STARTED = time.perf_counter()
BOOT_ID = uuid.uuid4().hex

RUNTIME = Path(__file__).resolve().parent/'runtime'
RELEASE = json.loads((RUNTIME/'release.json').read_text())
# runtime/ mirrors repo-relative paths: aoe2x/ at its root (so aoe2x.paths.REPO_ROOT
# is runtime/) and the API package at runtime/apps/backend/aoe2_api.
sys.path[:0] = [str(RUNTIME), str(RUNTIME/'apps/backend')]
website = importlib.import_module('aoe2_api.web')
assert Path(website.__file__).resolve().is_relative_to(RUNTIME), website.__file__
PUBLIC_CATALOG = json.loads((RUNTIME/'public-catalog.json').read_text())
# Freeze the existing projection; the server must not scan unpublished images
# or consult Railway to construct asset metadata. M3 publishes the media bytes.
website._catalog_payload = lambda: PUBLIC_CATALOG
app = website.app
advisor_cache = ExactCache(RELEASE["release_id"])
website.get_matchup_sims = advisor_cache.wrap("sims", website.get_matchup_sims)
website.get_matchup_recommendations = advisor_cache.wrap("recommendations", website.get_matchup_recommendations)
app.config.update(SEARCH_INDEXING='false', MAX_CONTENT_LENGTH=4_500_000)
INITIALIZATION_MS = (time.perf_counter()-STARTED)*1000

def candidate_boundary():
    g.migration_started = time.perf_counter()
    if not request.path.startswith('/api/') and request.path != '/_internal/release':
        abort(404)
    if request.path.startswith('/api/v3/'):
        versions = RELEASE['retention']
        for header,key in [('X-AoE2-Simulation-Version','supported_simulation_versions'),
                           ('X-AoE2-Engine-Version','supported_engine_versions')]:
            requested = request.headers.get(header)
            if requested and requested not in versions[key]:
                return jsonify(error='This simulation release is no longer supported. Reload the page.',
                               requested_version=requested, supported_versions=versions[key]), 409

# Run before legacy canonical redirects, including responses that return early.
app.before_request_funcs.setdefault(None, []).insert(0, candidate_boundary)

@app.after_request
def candidate_headers(response):
    response.headers['X-AoE2-Release'] = RELEASE['release_id']
    response.headers['X-AoE2-Simulation-Version'] = RELEASE['components']['simulator']['version']
    response.headers['X-AoE2-Engine-Version'] = RELEASE['components']['engine']['version']
    is_cacheable_read = (
        request.method in {'GET', 'HEAD'}
        and response.status_code == 200
        and request.path.startswith('/api/')
    )
    if request.endpoint == 'cached_advisor' and response.status_code == 200:
        response.headers['Cache-Control'] = 'public, max-age=31536000, immutable'
        response.headers['Vercel-CDN-Cache-Control'] = 'public, s-maxage=31536000'
    elif request.path.startswith('/api/live/cron/'):
        response.headers['Cache-Control'] = 'no-store'
    elif is_cacheable_read and request.path.startswith('/api/live/players/'):
        response.headers['Cache-Control'] = 'public, max-age=60, stale-while-revalidate=300'
        response.headers['Vercel-CDN-Cache-Control'] = 'public, s-maxage=300, stale-while-revalidate=1800'
    elif is_cacheable_read and request.path.startswith('/api/live/replay-check/'):
        response.headers['Cache-Control'] = 'public, max-age=300'
        response.headers['Vercel-CDN-Cache-Control'] = 'public, s-maxage=3600, stale-while-revalidate=86400'
    elif is_cacheable_read and request.path.startswith('/api/live/'):
        response.headers['Cache-Control'] = 'public, max-age=20, stale-while-revalidate=60'
        response.headers['Vercel-CDN-Cache-Control'] = 'public, s-maxage=30, stale-while-revalidate=180'
    elif is_cacheable_read:
        response.headers['Cache-Control'] = 'public, max-age=300, stale-while-revalidate=86400'
        response.headers['Vercel-CDN-Cache-Control'] = 'public, s-maxage=86400, stale-while-revalidate=604800'
    else:
        response.headers['Cache-Control'] = 'no-store'
    response.headers['Server-Timing'] = f"backend;dur={(time.perf_counter()-g.migration_started)*1000:.2f}"
    if os.environ.get('AOE2_DEBUG_TIMING') == '1':
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1024 if sys.platform == 'linux' else 1)
        response.headers['Server-Timing'] += f', rss;desc="{rss}"'
    return response

@app.get('/_internal/release')
def internal_release():
    return jsonify(schema_version=1, release_id=RELEASE['release_id'],
                   production_baseline=RELEASE['production_baseline'],
                   backend_bytes=RELEASE['backend_bytes'],
                   frontend_public_bytes=RELEASE['frontend_public_bytes'],
                   runtime={'python':sys.version.split()[0], 'boot_id':BOOT_ID,
                            'initialization_ms':round(INITIALIZATION_MS, 2),
                            'peak_rss_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                                * (1024 if sys.platform == 'linux' else 1)})

@app.get('/api/cached-advisor/<revision>/<kind>/<age>/<left>/<right>')
def cached_advisor(revision, kind, age, left, right):
    if revision != RELEASE['release_id']:
        return jsonify(error='This advisor release is no longer supported. Reload the page.'), 409
    if kind not in {'sims', 'recommendations'}:
        abort(404)
    for civ in (left, right):
        error = website._validate_civ_name(civ)
        if error: return error
    error = website._validate_age(age)
    if error: return error
    function = website.get_matchup_sims if kind == 'sims' else website.get_matchup_recommendations
    result = function(left, right, age.lower())
    if 'error' in result: return jsonify(result), 400
    return jsonify(result)
