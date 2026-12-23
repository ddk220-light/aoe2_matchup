"""Read-only GA4 Data API + Google Search Console API diagnostic tool for aoe2matchup.com.

Usage:
    .venv/bin/python scripts/analytics_check.py                # Auto-auth & run China bot-vs-human audit
    .venv/bin/python scripts/analytics_check.py --days 30      # Custom lookback window
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from google.analytics.data_v1beta import BetaAnalyticsDataClient
from google.analytics.data_v1beta.types import (
    DateRange,
    Dimension,
    Filter,
    FilterExpression,
    FilterExpressionList,
    Metric,
    OrderBy,
    RunReportRequest,
)

CONFIG_DIR = Path.home() / ".config" / "aoe2matchup"
CLIENT_FILE = CONFIG_DIR / "google-oauth-client.json"
TOKEN_FILE = CONFIG_DIR / "google-oauth-token.json"
YOUTUBE_TOKEN_FILE = CONFIG_DIR / "youtube-oauth-token.json"
BING_KEY_FILE = CONFIG_DIR / "bing-api-key.txt"
IG_CONFIG_FILE = CONFIG_DIR / "instagram-api.json"
SCOPES = [
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/webmasters",
]
YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]


def _load_or_auth(token_file: Path, scopes: list[str]) -> Credentials:
    creds = None
    if token_file.exists():
        saved_scopes = set(json.loads(token_file.read_text()).get("scopes") or [])
        if set(scopes).issubset(saved_scopes):
            creds = Credentials.from_authorized_user_file(str(token_file), scopes)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not CLIENT_FILE.exists():
                sys.exit(f"Missing OAuth client file: {CLIENT_FILE}")
            flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), scopes)
            creds = flow.run_local_server(port=0, open_browser=True, prompt="consent")
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        token_file.write_text(creds.to_json())
        token_file.chmod(0o600)
    return creds


def get_credentials() -> Credentials:
    return _load_or_auth(TOKEN_FILE, SCOPES)


def get_youtube_credentials() -> Credentials:
    return _load_or_auth(YOUTUBE_TOKEN_FILE, YOUTUBE_SCOPES)


def discover_ga4_property(creds: Credentials) -> tuple[str, str]:
    """Return (property_id, display_name) preferring aoe2matchup / G-MYNEW08LBR."""
    admin = build("analyticsadmin", "v1beta", credentials=creds)
    resp = admin.accountSummaries().list().execute()
    candidates = []
    for acct in resp.get("accountSummaries", []):
        for prop in acct.get("propertySummaries", []):
            pid = prop["property"].split("/")[-1]
            name = prop.get("displayName", pid)
            candidates.append((pid, name))
    if not candidates:
        sys.exit("No GA4 properties found for this Google account.")
    for pid, name in candidates:
        if "aoe2" in name.lower():
            return pid, name
    print("Available GA4 properties:")
    for pid, name in candidates:
        print(f"  - {pid}: {name}")
    return candidates[0]


def run_ga(client: BetaAnalyticsDataClient, property_id: str, start: str, end: str,
           dims: list[str], metrics: list[str],
           country: str | None = None, limit: int = 20,
           order_metric: str | None = None, desc: bool = True,
           clean: bool = False):
    req = RunReportRequest(
        property=f"properties/{property_id}",
        date_ranges=[DateRange(start_date=start, end_date=end)],
        dimensions=[Dimension(name=d) for d in dims],
        metrics=[Metric(name=m) for m in metrics],
        limit=limit,
    )
    filters = []
    if country:
        filters.append(FilterExpression(
            filter=Filter(
                field_name="country",
                string_filter=Filter.StringFilter(value=country),
            )
        ))
    if clean:
        # Exclude confirmed China/scraper bot clusters without dropping real users:
        # 1) Confirmed headless/square scraper viewports (0-1% engagement, ~0.3-0.8s avg):
        #    - 1600x1600 (China Beijing bot cluster: 664 sessions, 0 engaged)
        #    - 1366x1366 (Singapore bot cluster: 12 sessions, 0 engaged)
        #    - 1280x1200 (Singapore bot cluster: 299 sessions, 0.3s avg)
        for bad_res in ("1600x1600", "1366x1366", "1280x1200"):
            filters.append(FilterExpression(
                not_expression=FilterExpression(
                    filter=Filter(
                        field_name="screenResolution",
                        string_filter=Filter.StringFilter(value=bad_res),
                    )
                )
            ))
        # 2) China + Android Webview + 393x851 + English (0% engagement)
        filters.append(FilterExpression(
            not_expression=FilterExpression(
                and_group=FilterExpressionList(expressions=[
                    FilterExpression(filter=Filter(field_name="country", string_filter=Filter.StringFilter(value="China"))),
                    FilterExpression(filter=Filter(field_name="browser", string_filter=Filter.StringFilter(value="Android Webview"))),
                    FilterExpression(filter=Filter(field_name="screenResolution", string_filter=Filter.StringFilter(value="393x851"))),
                    FilterExpression(filter=Filter(field_name="language", string_filter=Filter.StringFilter(value="English"))),
                ])
            )
        ))
    if len(filters) == 1:
        req.dimension_filter = filters[0]
    elif len(filters) > 1:
        req.dimension_filter = FilterExpression(and_group=FilterExpressionList(expressions=filters))
    if order_metric:
        req.order_bys = [OrderBy(metric=OrderBy.MetricOrderBy(metric_name=order_metric), desc=desc)]
    else:
        req.order_bys = [OrderBy(dimension=OrderBy.DimensionOrderBy(dimension_name=dims[0]), desc=False)]
    return client.run_report(req)


def print_report(title: str, resp):
    print(f"\n=== {title} ===")
    if not resp.rows:
        print("  (no data)")
        return
    headers = [d.name for d in resp.dimension_headers] + [m.name for m in resp.metric_headers]
    print(" | ".join(headers))
    print("-" * max(40, len(" | ".join(headers))))
    for row in resp.rows:
        vals = [v.value for v in row.dimension_values] + [v.value for v in row.metric_values]
        print(" | ".join(vals))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=14)
    parser.add_argument("--property-id", default=None)
    parser.add_argument("--clean", action="store_true",
                        help="Exclude confirmed headless bot fingerprints (CN 1600x1600 & 393x851 WebView, SG 1280x1200 & 1366x1366)")
    parser.add_argument("--live", action="store_true",
                        help="Run focused /live funnel & search visibility report (GA4 + GSC + Bing)")
    args = parser.parse_args()

    creds = get_credentials()
    if args.property_id:
        prop_id, prop_name = args.property_id, f"properties/{args.property_id}"
    else:
        try:
            prop_id, prop_name = discover_ga4_property(creds)
        except Exception as e:
            sys.exit(
                f"Could not auto-discover GA4 property ({e}). "
                "Enable 'Google Analytics Admin API' or pass --property-id <NUMERIC_ID>."
            )
    print(f"Using GA4 Property: {prop_name} (ID: {prop_id})")

    end = dt.date.today().isoformat()
    start = (dt.date.today() - dt.timedelta(days=args.days)).isoformat()
    ga = BetaAnalyticsDataClient(credentials=creds)

    if args.live:
        run_live_report(creds, ga, prop_id, start, end, days=args.days, clean=args.clean)
        return

    base_metrics = [
        "activeUsers",
        "sessions",
        "engagedSessions",
        "engagementRate",
        "averageSessionDuration",
        "screenPageViews",
        "eventCount",
    ]
    mode = " [CLEAN]" if args.clean else ""
    print_report(f"Top Countries{mode} ({start} to {end})",
                 run_ga(ga, prop_id, start, end, ["country"], base_metrics, limit=15, order_metric="sessions", clean=args.clean))
    print_report(f"China Daily Trend{mode} ({start} to {end})",
                 run_ga(ga, prop_id, start, end, ["date"], base_metrics, country="China", limit=40, clean=args.clean))
    print_report(f"China — City / Device / OS / Browser{mode}",
                 run_ga(ga, prop_id, start, end, ["city", "deviceCategory", "operatingSystem", "browser"],
                        ["sessions", "engagedSessions", "averageSessionDuration", "eventCount"],
                        country="China", limit=20, order_metric="sessions", clean=args.clean))
    print_report(f"China — Screen Resolution & Language{mode}",
                 run_ga(ga, prop_id, start, end, ["screenResolution", "language"],
                        ["sessions", "engagedSessions", "averageSessionDuration"],
                        country="China", limit=20, order_metric="sessions", clean=args.clean))
    print_report(f"China — Source / Medium{mode}",
                 run_ga(ga, prop_id, start, end, ["sessionSourceMedium"],
                        ["sessions", "engagedSessions", "engagementRate", "averageSessionDuration"],
                        country="China", limit=15, order_metric="sessions", clean=args.clean))
    print_report(f"China — Landing Pages{mode}",
                 run_ga(ga, prop_id, start, end, ["landingPagePlusQueryString"],
                        ["sessions", "engagedSessions", "averageSessionDuration", "eventCount"],
                        country="China", limit=20, order_metric="sessions", clean=args.clean))
    print_report(f"China — Events Fired (Real User Signal){mode}",
                 run_ga(ga, prop_id, start, end, ["eventName"],
                        ["eventCount", "activeUsers"],
                        country="China", limit=25, order_metric="eventCount", clean=args.clean))
    print_report(f"United States — Events Fired (Baseline Comparison){mode}",
                 run_ga(ga, prop_id, start, end, ["eventName"],
                        ["eventCount", "activeUsers"],
                        country="United States", limit=25, order_metric="eventCount", clean=args.clean))

    # Search Console
    try:
        sc = build("searchconsole", "v1", credentials=creds)
        sites = sc.sites().list().execute().get("siteEntry", [])
        target_site = None
        for s in sites:
            if "aoe2matchup" in s["siteUrl"].lower():
                target_site = s["siteUrl"]
                break
        if not target_site:
            print("\n=== Search Console ===\n  No aoe2matchup site found:", [s["siteUrl"] for s in sites])
            return
        print(f"\n=== Search Console ({target_site}, {start} to {end}) ===")
        body = {"startDate": start, "endDate": end, "dimensions": ["country"], "rowLimit": 15}
        rows = sc.searchanalytics().query(siteUrl=target_site, body=body).execute().get("rows", [])
        print("country | clicks | impressions | ctr | position")
        for r in rows:
            print(f"{r['keys'][0]} | {r['clicks']} | {r['impressions']} | {r['ctr']:.3f} | {r['position']:.1f}")
        body_cn = {
            "startDate": start,
            "endDate": end,
            "dimensions": ["query"],
            "dimensionFilterGroups": [{
                "filters": [{"dimension": "country", "operator": "equals", "expression": "chn"}]
            }],
            "rowLimit": 15,
        }
        cn_rows = sc.searchanalytics().query(siteUrl=target_site, body=body_cn).execute().get("rows", [])
        print("\n=== Search Console — China (chn) Top Queries ===")
        if not cn_rows:
            print("  (no Search Console clicks/impressions from China)")
        for r in cn_rows:
            print(f"{r['keys'][0]} | {r['clicks']} | {r['impressions']} | {r['ctr']:.3f} | {r['position']:.1f}")
    except Exception as e:
        print(f"\n=== Search Console Error ===\n  {e}")

    # Bing Webmaster Tools API (optional — runs automatically if bing-api-key.txt exists)
    if BING_KEY_FILE.exists():
        try:
            run_bing_report(args.days)
        except Exception as e:
            print(f"\n=== Bing Webmaster Error ===\n  {e}")

    # Instagram Graph API (optional — runs automatically if instagram-api.json exists)
    if IG_CONFIG_FILE.exists():
        try:
            run_instagram_report(limit=25)
        except Exception as e:
            print(f"\n=== Instagram Graph API Error ===\n  {e}")

    # YouTube Data API v3 (separate Brand Account token so @aoe2matchup works cleanly)
    if YOUTUBE_TOKEN_FILE.exists():
        try:
            run_youtube_report(get_youtube_credentials(), limit=25)
        except Exception as e:
            print(f"\n=== YouTube API Error ===\n  {e}")


def _parse_bing_date(raw: str) -> dt.date | None:
    m = re.search(r"/Date\((\d+)", raw or "")
    if not m:
        return None
    return dt.datetime.fromtimestamp(int(m.group(1)) / 1000, tz=dt.timezone.utc).date()


def run_live_report(creds: Credentials, ga: BetaAnalyticsDataClient, property_id: str,
                    start: str, end: str, *, days: int = 14, clean: bool = False):
    """Focused /live report: GA4 traffic & lobby funnel + GSC + Bing search visibility."""
    mode = " [CLEAN]" if clean else ""
    base_not_bots = []
    if clean:
        for bad_res in ("1600x1600", "1366x1366", "1280x1200"):
            base_not_bots.append(FilterExpression(
                not_expression=FilterExpression(
                    filter=Filter(field_name="screenResolution", string_filter=Filter.StringFilter(value=bad_res))
                )
            ))
        base_not_bots.append(FilterExpression(
            not_expression=FilterExpression(
                and_group=FilterExpressionList(expressions=[
                    FilterExpression(filter=Filter(field_name="country", string_filter=Filter.StringFilter(value="China"))),
                    FilterExpression(filter=Filter(field_name="browser", string_filter=Filter.StringFilter(value="Android Webview"))),
                    FilterExpression(filter=Filter(field_name="screenResolution", string_filter=Filter.StringFilter(value="393x851"))),
                    FilterExpression(filter=Filter(field_name="language", string_filter=Filter.StringFilter(value="English"))),
                ])
            )
        ))

    def _run(dims, metrics, extra_filter=None, limit=25, order_metric=None):
        req = RunReportRequest(
            property=f"properties/{property_id}",
            date_ranges=[DateRange(start_date=start, end_date=end)],
            dimensions=[Dimension(name=d) for d in dims],
            metrics=[Metric(name=m) for m in metrics],
            limit=limit,
        )
        exps = list(base_not_bots)
        if extra_filter:
            exps.append(extra_filter)
        if len(exps) == 1:
            req.dimension_filter = exps[0]
        elif len(exps) > 1:
            req.dimension_filter = FilterExpression(and_group=FilterExpressionList(expressions=exps))
        if order_metric:
            req.order_bys = [OrderBy(metric=OrderBy.MetricOrderBy(metric_name=order_metric), desc=True)]
        return ga.run_report(req)

    # 1) GA4 /live page traffic by source/medium
    page_resp = _run(
        ["pagePath", "sessionSourceMedium"],
        ["screenPageViews", "sessions", "activeUsers", "engagedSessions", "averageSessionDuration"],
        extra_filter=FilterExpression(filter=Filter(
            field_name="pagePath",
            string_filter=Filter.StringFilter(match_type=Filter.StringFilter.MatchType.BEGINS_WITH, value="/live"),
        )),
        order_metric="screenPageViews",
    )
    print_report(f"GA4 /live Traffic by Source{mode} ({start} to {end})", page_resp)

    # 2) GA4 /live funnel events
    funnel_names = ["live_nav_click", "live_category_selected", "lobby_hovered", "lobby_join_clicked"]
    ev_resp = _run(
        ["eventName"],
        ["eventCount", "activeUsers"],
        extra_filter=FilterExpression(filter=Filter(
            field_name="eventName",
            in_list_filter=Filter.InListFilter(values=funnel_names),
        )),
        order_metric="eventCount",
    )
    print_report(f"GA4 /live Funnel Events{mode} ({start} to {end})", ev_resp)
    ev_counts = {r.dimension_values[0].value: int(r.metric_values[0].value) for r in ev_resp.rows}
    hovers = ev_counts.get("lobby_hovered", 0)
    joins = ev_counts.get("lobby_join_clicked", 0)
    navs = ev_counts.get("live_nav_click", 0)
    if hovers or joins or navs:
        h2j = f"{(joins / hovers * 100):.1f}%" if hovers else "—"
        print(f"Funnel summary: nav_clicks={navs} | lobby_hovers={hovers} | lobby_joins={joins} | hover->join={h2j}")

    # 3) Google Search Console /live indexation + performance
    try:
        sc = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
        sites = sc.sites().list().execute().get("siteEntry", [])
        target_site = next((s["siteUrl"] for s in sites if "aoe2matchup" in s["siteUrl"].lower()), None)
        if target_site:
            insp = sc.urlInspection().index().inspect(body={
                "inspectionUrl": "https://aoe2matchup.com/live",
                "siteUrl": target_site,
            }).execute()
            idx = (insp.get("inspectionResult") or {}).get("indexStatusResult") or {}
            print(f"\n=== GSC URL Inspection: /live ===")
            print(f"verdict={idx.get('verdict')} | coverage={idx.get('coverageState')} | lastCrawl={idx.get('lastCrawlTime')}")

            live_filter = [{"filters": [{"dimension": "page", "operator": "contains", "expression": "/live"}]}]
            p_rows = sc.searchanalytics().query(siteUrl=target_site, body={
                "startDate": start, "endDate": end,
                "dimensions": ["page"],
                "dimensionFilterGroups": live_filter,
                "rowLimit": 10,
            }).execute().get("rows", [])
            print(f"\n=== GSC /live Page Stats ({start} to {end}) ===")
            if not p_rows:
                print("  (no /live impressions/clicks yet)")
            for r in p_rows:
                print(f"{r['keys'][0]} | clicks={r['clicks']} | impr={r['impressions']} | ctr={r['ctr']*100:.1f}% | pos={r['position']:.1f}")

            q_rows = sc.searchanalytics().query(siteUrl=target_site, body={
                "startDate": start, "endDate": end,
                "dimensions": ["query"],
                "dimensionFilterGroups": live_filter,
                "rowLimit": 20,
            }).execute().get("rows", [])
            print(f"\n=== GSC /live Top Queries ({start} to {end}) ===")
            if not q_rows:
                print("  (no /live queries yet)")
            for r in q_rows:
                print(f"{r['keys'][0]:48s} | clicks={r['clicks']} | impr={r['impressions']} | ctr={r['ctr']*100:.1f}% | pos={r['position']:.1f}")
    except Exception as e:
        print(f"\n=== GSC /live Error ===\n  {e}")

    # 4) Bing Webmaster Tools /live page stats
    if BING_KEY_FILE.exists():
        try:
            key = BING_KEY_FILE.read_text().strip()
            if key:
                q = urllib.parse.urlencode({"apikey": key, "siteUrl": "https://aoe2matchup.com"})
                url = f"https://ssl.bing.com/webmaster/api.svc/json/GetPageStats?{q}"
                with urllib.request.urlopen(url, timeout=15) as r:
                    rows = json.loads(r.read().decode("utf-8")).get("d", [])
                cutoff = dt.date.today() - dt.timedelta(days=days)
                clicks = impr = 0
                wpos = 0.0
                for row in rows:
                    if "/live" not in (row.get("Query") or "").lower():
                        continue
                    d = _parse_bing_date(row.get("Date"))
                    if not d or d < cutoff:
                        continue
                    c = row.get("Clicks", 0)
                    i = row.get("Impressions", 0)
                    clicks += c
                    impr += i
                    pos = row.get("AvgImpressionPosition", 0)
                    if pos and pos > 0:
                        wpos += pos * max(i, 1)
                print(f"\n=== Bing Webmaster /live Page Stats (last {days}d) ===")
                if impr or clicks:
                    ctr = (clicks / impr * 100) if impr else 0.0
                    avg_p = (wpos / impr) if impr else 0.0
                    print(f"https://aoe2matchup.com/live | clicks={clicks} | impr={impr} | ctr={ctr:.1f}% | pos={avg_p:.1f}")
                else:
                    print("  (no /live impressions/clicks in Bing yet)")
        except Exception as e:
            print(f"\n=== Bing /live Error ===\n  {e}")


def run_bing_report(days: int = 30):
    key = BING_KEY_FILE.read_text().strip()
    if not key:
        return

    def bing(method: str, **params):
        q = urllib.parse.urlencode({"apikey": key, **params})
        url = f"https://ssl.bing.com/webmaster/api.svc/json/{method}?{q}"
        with urllib.request.urlopen(url, timeout=15) as r:
            return json.loads(r.read().decode("utf-8")).get("d", [])

    sites = bing("GetUserSites")
    target = next((s["Url"] for s in sites if "aoe2matchup" in s.get("Url", "").lower()), None)
    if not target:
        print("\n=== Bing Webmaster ===\n  No aoe2matchup site found:", [s.get("Url") for s in sites])
        return

    cutoff = dt.date.today() - dt.timedelta(days=days)
    traffic = [r for r in bing("GetRankAndTrafficStats", siteUrl=target)
               if (d := _parse_bing_date(r.get("Date"))) and d >= cutoff]
    tot_clicks = sum(r.get("Clicks", 0) for r in traffic)
    tot_impr = sum(r.get("Impressions", 0) for r in traffic)
    ctr = (tot_clicks / tot_impr * 100) if tot_impr else 0.0
    print(f"\n=== Bing Webmaster Totals ({target}, last {days}d) ===")
    print(f"clicks={tot_clicks} | impressions={tot_impr} | ctr={ctr:.2f}% | days_with_data={len(traffic)}")

    def agg(method: str, label: str, limit: int = 15):
        by_key = defaultdict(lambda: [0, 0, 0.0])  # clicks, impr, weighted_pos
        for r in bing(method, siteUrl=target):
            d = _parse_bing_date(r.get("Date"))
            if not d or d < cutoff:
                continue
            k = r.get("Query", "")
            impr = r.get("Impressions", 0)
            by_key[k][0] += r.get("Clicks", 0)
            by_key[k][1] += impr
            pos = r.get("AvgImpressionPosition", 0)
            if pos and pos > 0:
                by_key[k][2] += pos * max(impr, 1)
        ranked = sorted(by_key.items(), key=lambda kv: (kv[1][0], kv[1][1]), reverse=True)[:limit]
        print(f"\n=== Bing Webmaster {label} (last {days}d) ===")
        for k, (c, i, wp) in ranked:
            avg_p = (wp / i) if i else 0.0
            r_ctr = (c / i * 100) if i else 0.0
            print(f"{k:48s} | clicks={c:3d} | impr={i:4d} | ctr={r_ctr:4.1f}% | pos={avg_p:.1f}")

    agg("GetQueryStats", "Top Queries", 15)
    agg("GetPageStats", "Top Pages", 15)


def run_instagram_report(limit: int = 25):
    raw = IG_CONFIG_FILE.read_text().strip()
    if not raw:
        return
    try:
        cfg = json.loads(raw)
        tok = cfg["access_token"].strip()
        ig_id = cfg.get("ig_user_id", "17841417955117358")
    except json.JSONDecodeError:
        tok = raw
        ig_id = "17841417955117358"

    host = "https://graph.instagram.com" if tok.startswith("IG") else "https://graph.facebook.com"
    ver = "v21.0"

    def ig_get(path: str, **params):
        q = urllib.parse.urlencode({**params, "access_token": tok})
        url = f"{host}/{ver}/{path.lstrip('/')}?{q}"
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                return 200, json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode("utf-8"))

    target = "me" if tok.startswith("IG") else ig_id
    code, prof = ig_get(target, fields="id,username,followers_count,media_count,website")
    if code != 200:
        print("\n=== Instagram Graph API ===\n  Profile error:", prof.get("error", {}).get("message", prof))
        return
    uid = prof.get("id", ig_id)
    print(f"\n=== Instagram (@{prof.get('username')}) ===")
    print(f"followers={prof.get('followers_count')} | media={prof.get('media_count')} | website={prof.get('website')}")

    # Check if instagram_manage_insights is granted
    _, perms = ig_get("me/permissions")
    granted = {p["permission"] for p in perms.get("data", []) if p.get("status") == "granted"}
    has_insights = "instagram_manage_insights" in granted or "instagram_business_manage_insights" in granted

    cm, media = ig_get(
        f"{uid}/media",
        fields="id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count",
        limit=limit,
    )
    items = media.get("data", []) if cm == 200 else []
    if not items:
        print("  (no media returned)")
        return

    rows = []
    for it in items:
        rec = {
            "date": (it.get("timestamp") or "")[:10],
            "likes": it.get("like_count", 0),
            "cmts": it.get("comments_count", 0),
            "views": None,
            "reach": None,
            "shares": None,
            "saved": None,
            "avg_s": None,
            "cap": (it.get("caption") or "").splitlines()[0][:55],
        }
        if has_insights:
            ci, ins = ig_get(
                f"{it['id']}/insights",
                metric="views,reach,saved,shares,ig_reels_avg_watch_time",
            )
            if ci != 200:
                ci, ins = ig_get(f"{it['id']}/insights", metric="views,reach,saved,shares")
            if ci == 200:
                imap = {x["name"]: x["values"][0]["value"] for x in ins.get("data", []) if x.get("values")}
                rec["views"] = imap.get("views")
                rec["reach"] = imap.get("reach")
                rec["shares"] = imap.get("shares")
                rec["saved"] = imap.get("saved")
                if imap.get("ig_reels_avg_watch_time") is not None:
                    rec["avg_s"] = round(imap["ig_reels_avg_watch_time"] / 1000.0, 1)
        rows.append(rec)

    sort_key = (lambda r: (r["views"] or 0, r["likes"])) if has_insights else (lambda r: r["likes"])
    rows.sort(key=sort_key, reverse=True)
    if has_insights:
        print("date       | views  | reach  | likes | cmts | sh | sv | avg_s | caption")
        for r in rows[:15]:
            print(f"{r['date']} | {str(r['views'] or 0):>6s} | {str(r['reach'] or 0):>6s} | {r['likes']:5d} | {r['cmts']:4d} | {str(r['shares'] or 0):>2s} | {str(r['saved'] or 0):>2s} | {str(r['avg_s'] or '-'):>5s} | {r['cap']}")
    else:
        print("  (Note: add 'instagram_manage_insights' permission to unlock views/reach/shares/saves/watch time)")
        print("date       | likes | cmts | caption")
        for r in rows[:15]:
            print(f"{r['date']} | {r['likes']:5d} | {r['cmts']:4d} | {r['cap']}")


def _parse_iso_duration_sec(dur: str) -> int:
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur or "")
    if not m:
        return 0
    return int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)


def run_youtube_report(creds: Credentials, limit: int = 25):
    yt = build("youtube", "v3", credentials=creds)
    ch_resp = yt.channels().list(part="snippet,contentDetails,statistics", mine=True).execute()
    items = ch_resp.get("items", [])
    if not items:
        print("\n=== YouTube ===\n  No channel found for authenticated account.")
        return
    ch = next((c for c in items if "aoe2" in c["snippet"].get("title", "").lower()), items[0])
    uploads_pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    st = ch["statistics"]
    print(f"\n=== YouTube (@{ch['snippet'].get('customUrl', ch['snippet']['title'])}) ===")
    print(f"subs={st.get('subscriberCount')} | views={st.get('viewCount')} | videos={st.get('videoCount')}")

    vid_ids = []
    page_token = None
    while len(vid_ids) < 400:
        pl = yt.playlistItems().list(
            part="contentDetails", playlistId=uploads_pl, maxResults=50, pageToken=page_token
        ).execute()
        vid_ids.extend(it["contentDetails"]["videoId"] for it in pl.get("items", []))
        page_token = pl.get("nextPageToken")
        if not page_token:
            break

    videos = []
    for i in range(0, len(vid_ids), 50):
        chunk = vid_ids[i:i + 50]
        vr = yt.videos().list(part="snippet,contentDetails,statistics,status", id=",".join(chunk)).execute()
        for v in vr.get("items", []):
            if v.get("status", {}).get("privacyStatus") != "public":
                continue
            dur_s = _parse_iso_duration_sec(v["contentDetails"].get("duration", ""))
            v_st = v.get("statistics", {})
            videos.append({
                "id": v["id"],
                "date": v["snippet"]["publishedAt"][:10],
                "title": v["snippet"]["title"],
                "views": int(v_st.get("viewCount", 0)),
                "likes": int(v_st.get("likeCount", 0)),
                "cmts": int(v_st.get("commentCount", 0)),
                "dur_s": dur_s,
                "is_short": dur_s <= 65 or "#shorts" in v["snippet"]["title"].lower(),
            })

    shorts = sorted([v for v in videos if v["is_short"]], key=lambda x: x["views"], reverse=True)
    longform = sorted([v for v in videos if not v["is_short"]], key=lambda x: x["views"], reverse=True)

    print(f"\n=== Top {min(limit, len(shorts))} Public YouTube Shorts (of {len(shorts)}) ===")
    print("date       | views  | likes | dur | id          | title")
    for v in shorts[:limit]:
        print(f"{v['date']} | {v['views']:6d} | {v['likes']:5d} | {v['dur_s']:2d}s | {v['id']} | {v['title'][:58]}")

    print(f"\n=== Top 10 Public YouTube Long-Form Videos (of {len(longform)}) ===")
    print("date       | views  | likes | dur  | id          | title")
    for v in longform[:10]:
        print(f"{v['date']} | {v['views']:6d} | {v['likes']:5d} | {v['dur_s']:3d}s | {v['id']} | {v['title'][:58]}")


if __name__ == "__main__":
    main()
