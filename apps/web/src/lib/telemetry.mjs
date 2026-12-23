import {isPublicHost} from './site-policy.mjs';
import {operation, trackEvent} from './operations.mjs';

const id = 'G-MYNEW08LBR';
const isAutomatedBrowser = () => {
    try {
        if (navigator.webdriver === true) return true;
        const ua = navigator.userAgent || '';
        return /\bHeadlessChrome\b|\bPhantomJS\b|\bPlaywright\b|\bPuppeteer\b/i.test(ua);
    } catch {
        return false;
    }
};
const publicPage = () => isPublicHost(location.hostname)
    && !location.pathname.startsWith('/migration-review/')
    && window[`ga-disable-${id}`] !== true
    && !isAutomatedBrowser();
const stages = new Set(['configuration_ready', 'configuration_error', 'worker_ready',
    'first_frame', 'simulation_error', 'media_error']);
const funnelEvents = new Set([
    'battle_started', 'battle_completed', 'unit_selected',
    'rankings_filtered', 'advisor_queried', 'social_click', 'share_link_copied',
    'live_nav_click', 'live_category_selected', 'lobby_hovered', 'lobby_join_clicked',
]);

if (publicPage()) {
    window.dataLayer = window.dataLayer || [];
    window.gtag = function () { window.dataLayer.push(arguments); };
    const current = new URL(location.href);
    const url = new URL(location.origin + location.pathname);
    // Retain campaign attribution and safe matchup params without arbitrary query values.
    for (const key of ['utm_source', 'utm_medium', 'utm_campaign', 'utm_content', 'utm_term',
        'civ1', 'unit1', 'civ2', 'unit2', 'mode']) {
        if (current.searchParams.has(key))
            url.searchParams.set(key, current.searchParams.get(key).slice(0, 100));
    }
    let pageReferrer = '';
    if (document.referrer) {
        try {
            const ref = new URL(document.referrer);
            pageReferrer = ref.origin + ref.pathname;
        } catch {
            pageReferrer = '';
        }
    }
    window.gtag('js', new Date());
    window.gtag('config', id, {page_location: url.href, page_referrer: pageReferrer});
    const script = document.createElement('script');
    script.async = true;
    script.src = `https://www.googletagmanager.com/gtag/js?id=${id}`;
    document.head.append(script);
}

let sent = 0;
window.addEventListener('aoe2-operation', ({detail}) => {
    if (!publicPage() || !stages.has(detail?.stage) || sent >= 20
        || !Number.isFinite(detail.duration_ms) || typeof window.gtag !== 'function') return;
    sent += 1;
    // Recheck exclusion at send time, including a test flag set after initialization.
    window.gtag('event', 'aoe2_operation', {stage:detail.stage,
        duration_ms:detail.duration_ms, non_interaction:true});
});
window.addEventListener('aoe2-event', ({detail}) => {
    if (!publicPage() || !funnelEvents.has(detail?.name) || typeof window.gtag !== 'function') return;
    const safeParams = {};
    for (const [k, v] of Object.entries(detail.params || {})) {
        if (typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean') {
            safeParams[k] = typeof v === 'string' ? v.slice(0, 100) : v;
        }
    }
    window.gtag('event', detail.name, safeParams);
});
document.addEventListener('click', event => {
    const link = event.target?.closest?.('a[data-social]');
    if (link) trackEvent('social_click', {platform: link.dataset.social || 'unknown'});
    const liveLink = event.target?.closest?.('a[href="/live"], a[href="/live/"]');
    if (liveLink) {
        trackEvent('live_nav_click', {
            from_path: location.pathname,
            location: liveLink.closest('.site-nav') ? 'nav' : 'page',
        });
    }
});
document.addEventListener('error', event => {
    if (event.target instanceof HTMLImageElement) operation('media_error');
}, true);
