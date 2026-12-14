import {blueSheetImage} from './team-colour.mjs';
import {catalog, ENABLED_CIVS, NAME_TO_ICON, UNIQUE_BUILDING, CIV_EMBLEM_BASE, iconUrl, spriteFor, hasSprite, sheetFor, escapeHtml} from './catalog.mjs';
import {readSimParams} from './params.mjs';
/*
 * Role: page — the Battle Sim page shell served at /.
 *
 * The battle runs in a module worker using the shared simulationv3 engine.
 * The page owns selection, playback and the live readout; Golden Arena and its
 * units are drawn by the shared production map renderer.
 *
 * This file is an ES module (templates/simulate.html loads it with
 * type="module"), so it can read the classic scripts' globals — constants.js,
 * unit_sprites.js, api_client.js, sim_params.js and the template's UNIT_SEARCH —
 * but nothing it declares is global. Page functions are wired up through
 * addEventListener, never through inline on*= attributes.
 */

import { createPlaybackController } from './playback.js';
import { createStatisticsView } from './statistics.js';
import { LatestRequest, requestJson } from './api.mjs';
import { createTeamState, readBattleOptions } from './selection.js';
import { trackEvent } from '../../lib/operations.mjs';

const RELIC_MAX = 0;
const KILL_BONUS_MAX = 0;

// ENABLED_CIVS, NAME_TO_ICON, UNIQUE_BUILDING, ICON_BASE,
// CIV_EMBLEM_BASE are loaded from constants.js (via base.html)

function unitIconUrl(name) {
    const id = NAME_TO_ICON[name];
    return id ? iconUrl(id) : "";
}

function civEmblem(civ) {
    return catalog.civilization_emblems?.[civ]
        || `${CIV_EMBLEM_BASE}${civ.toLowerCase()}.png`;
}

function hasRelicOption(state) {
    return false;
}
function hasKillOption(state) {
    return false;
}

// ===== SELECTION STATE =====
const teamState = createTeamState();

// Preloaded unit images for canvas
const unitImages = { 1: null, 2: null };
// Whether the preloaded image is a real (square) sprite vs a portrait fallback —
// drives the no-circle sprite rendering in BattleUnit.render().
const unitIsSprite = { 1: false, 2: false };
// Preloaded attack sprite-sheet per team: { img, meta:{frames,fw,fh,dur} } or null.
// Played frame-by-frame in the canvas while a unit is attacking.
const unitSheets = { 1: null, 2: null };

// ===== SELECTION UI =====
// Click handlers are bound once via delegation in DOMContentLoaded (see
// initSelectionDelegation below). The selection container reads
// [data-action] + sibling data attributes rather than using inline
// onclick= handlers, so user-controllable strings (unit name, civ name)
// never land inside an attribute that becomes executable JavaScript.
// Play is enabled only once both teams have a civ + unit; otherwise the hint
// tells first-time visitors exactly what's missing.
function setDrawerOpen(open) {
    if (open) {
        delete document.documentElement.dataset.simulatorPrefilled;
    }
    const drawer = document.getElementById("portalDraftDrawer");
    if (drawer) {
        drawer.hidden = !open;
        drawer.dataset.drawerOpen = open ? "true" : "false";
    }
    const expanded = String(!!open);
    document.querySelectorAll("[data-pt-toggle-draft]").forEach((btn) => {
        btn.setAttribute("aria-expanded", expanded);
        if (btn.closest(".portal-sec-head")) {
            btn.textContent = open ? "Hide Picker" : "Change Units";
        }
    });
    pageSim?.render();
}

function updateDraftStripFallback(teamNum) {
    const st = teamState[teamNum];
    const letter = teamNum === 1 ? "A" : "B";
    const nameEl = document.getElementById(`ptDraftName${letter}`);
    const imgEl = document.getElementById(`ptDraftImg${letter}`);
    if (nameEl) {
        nameEl.textContent = st.unitName && st.civ ? `${st.civ} ${st.unitName}`
            : st.civ ? `${st.civ} · Pick unit` : `Pick Team ${letter}`;
    }
    if (imgEl && !st.unitSlug) {
        imgEl.setAttribute("src", "");
        imgEl.hidden = true;
    }
    const bannerImgEl = document.getElementById(`ptIcon${letter}`);
    if (bannerImgEl && !st.unitSlug) {
        bannerImgEl.setAttribute("src", "");
        bannerImgEl.hidden = true;
    }
}

function updateStartReady() {
    const ready = !!(
        teamState[1].civ && teamState[1].unitSlug &&
        teamState[2].civ && teamState[2].unitSlug
    );
    const btn = document.getElementById("playPauseBtn");
    const runBtn = document.getElementById("ptRunBtn");
    const restartBtn = document.getElementById("restartBtn");
    const hint = document.getElementById("startHint");
    if (btn) btn.disabled = battleLoading || !ready;
    if (runBtn) runBtn.disabled = battleLoading || !ready;
    if (restartBtn) restartBtn.disabled = battleLoading || !ready || !pageSim?.config;
    if (hint) hint.hidden = ready || !!pageSim?.config;
    document.getElementById("simPage")?.classList.toggle("is-sim-focused", ready);
    updateDraftStripFallback(1);
    updateDraftStripFallback(2);
    return ready;
}

function refreshArenaPreview() {
    pageSim?.showSelectionPreview(teamState, unitImages);
}

function formatResourceBudget(value) {
    const budget = parseInt(value, 10) || 5000;
    if (budget >= 1000 && budget % 1000 === 0) return `${budget / 1000}K`;
    if (budget >= 1000) return `${(budget / 1000).toFixed(1).replace(/\.0$/, "")}K`;
    return String(budget);
}

// Keep the collapsed options summary showing the current army setup.
function updateOptionsCurrent() {
    const el = document.getElementById("optionsCurrent");
    if (!el) return;
    const checked = document.querySelector('input[name="armyMode"]:checked');
    const mode = checked ? checked.value : "cost";
    const formula = document.getElementById("armyCostFormula");
    if (formula) formula.textContent = mode === "cost"
        ? "Food + 0.9 Wood + 1.1 Gold" : "Wood + Food + Gold";
    if (mode === "cost") {
        el.textContent = "Cost-efficient · up to 27 units";
    } else if (mode === "resources") {
        const teamA = (document.getElementById("team1Resources") || {}).value || 5000;
        const teamB = (document.getElementById("team2Resources") || {}).value || 5000;
        el.textContent = `Resource-based · ${formatResourceBudget(teamA)} / ${formatResourceBudget(teamB)}`;
    } else {
        const teamA = (document.getElementById("team1Count") || {}).value || "27";
        const teamB = (document.getElementById("team2Count") || {}).value || "27";
        el.textContent = `Count-based · ${teamA} / ${teamB}`;
    }
}

function isBattlePickerUnit(unit) {
    const type = String(unit?.unit_type || "").toLowerCase();
    const unitClass = String(unit?.unit_class_name || "").toLowerCase();
    const slug = String(unit?.unit_slug || unit?.slug || "").toLowerCase();
    return type !== "naval"
        && unitClass !== "unknown"
        && !slug.includes("trebuchet");
}

function renderSelection(teamNum) {
    const container = document.getElementById(
        `team${teamNum}Selection`,
    );
    const state = teamState[teamNum];
    document.getElementById(`team${teamNum}Rail`).classList.toggle("has-unit", !!state.unitSlug);

    if (!state.civ) {
        // Show civ grid
        let html = '<div class="civ-grid">';
        for (const civ of ENABLED_CIVS) {
            const civSafe = escapeHtml(civ);
            html += `<div class="civ-card" data-action="selectCiv" data-team="${teamNum}" data-civ="${civSafe}">
                        <img src="${civEmblem(civ)}" alt="${civSafe}" width="32" height="32" loading="lazy" decoding="async" />
                        <span>${civSafe}</span>
                    </div>`;
        }
        html += '</div><p class="picker-browse-hint">Scroll for more civilizations, or search above</p>';
        container.innerHTML = html;
        updateStartReady();
        return;
    }

    // Civ selected badge
    const civSafe = escapeHtml(state.civ);
    let html = `<div class="selection-badge">
                <img src="${civEmblem(state.civ)}" alt="${civSafe}" />
                <span class="badge-text">${civSafe}</span>
                <span class="change-btn" data-action="clearCiv" data-team="${teamNum}">change</span>
            </div>`;

    if (!state.unitSlug) {
        // Imperial-only (fully upgraded). Age toggle removed.
        if (state.civData) {
            const units =
                (state.civData.units_by_age[state.age] || [])
                    .filter(isBattlePickerUnit);
            html += '<div class="unit-grid">';
            for (const u of units) {
                const useSprite =
                    typeof hasSprite === "function" &&
                    hasSprite(u.unit_name);
                const iUrl = useSprite
                    ? spriteFor(u.unit_name, teamNum)
                    : unitIconUrl(u.unit_name);
                const imgCls = useSprite ? ' class="sprite"' : "";
                const nameSafe = escapeHtml(u.unit_name);
                const slugSafe = escapeHtml(u.unit_slug);
                html += `<div class="unit-pick" title="${nameSafe}" data-action="selectUnit" data-team="${teamNum}" data-slug="${slugSafe}" data-name="${nameSafe}">
                            <img${imgCls} src="${iUrl}" alt="${nameSafe}" width="32" height="32" loading="lazy" decoding="async" onerror="this.style.display='none'" />
                            <span>${nameSafe}</span>
                        </div>`;
            }
            html += '</div><p class="picker-browse-hint">Scroll for more units</p>';
        } else {
            html +=
                '<div style="color:var(--text-muted);font-size:0.8rem;padding:8px">Loading units...</div>';
        }
    } else {
        // Unit selected badge — transparent sprite in the team's player colour
        // when available (Team A blue, Team B red), boxed portrait otherwise.
        // `sprite` class drops the circular frame.
        const useSprite =
            typeof hasSprite === "function" &&
            hasSprite(state.unitName);
        const iUrl = useSprite
            ? spriteFor(state.unitName, teamNum)
            : unitIconUrl(state.unitName);
        const imgCls = useSprite ? ' class="sprite"' : "";
        const unitNameSafe = escapeHtml(state.unitName);
        html += `<div class="selection-badge">
                    <img${imgCls} src="${iUrl}" alt="${unitNameSafe}" onerror="this.style.display='none'" />
                    <span class="badge-text">${unitNameSafe}</span>
                    <span class="change-btn" data-action="clearUnit" data-team="${teamNum}">change</span>
                </div>`;
        html += renderUnitOptions(teamNum, state);
    }

    container.innerHTML = html;
    updateStartReady();
}

// Contextual pre-battle condition pickers, shown under the unit badge only
// when the picked unit has an adjustable mechanic (Lithuanian relic count,
// starting kills for per-kill snowball units).
function renderUnitOptions(teamNum, state) {
    const pills = (action, max, current) => {
        let s = '<div class="opt-pills">';
        for (let n = 0; n <= max; n++) {
            s += `<span class="opt-pill${n === current ? " active" : ""}" data-action="${action}" data-team="${teamNum}" data-value="${n}">${n}</span>`;
        }
        return s + "</div>";
    };
    let html = "";
    if (hasRelicOption(state)) {
        html += `<div class="unit-opts">
                <div class="opt-label">Relics captured <span class="opt-effect">+${state.relics} attack</span></div>
                ${pills("setRelics", RELIC_MAX, state.relics)}
            </div>`;
    }
    if (hasKillOption(state)) {
        const bonus = Math.min(KILL_BONUS_MAX, state.startKills);
        html += `<div class="unit-opts">
                <div class="opt-label">Starting kills <span class="opt-effect">+${bonus} attack</span></div>
                ${pills("setKills", KILL_BONUS_MAX, state.startKills)}
            </div>`;
    }
    return html;
}

function initSelectionDelegation() {
    [1, 2].forEach((teamNum) => {
        const container = document.getElementById(
            `team${teamNum}Selection`,
        );
        if (!container) return;
        container.addEventListener("click", (event) => {
            const target = event.target.closest("[data-action]");
            if (!target || !container.contains(target)) return;
            const action = target.dataset.action;
            const team = parseInt(target.dataset.team, 10);
            switch (action) {
                case "selectCiv":
                    selectCiv(team, target.dataset.civ);
                    break;
                case "clearCiv":
                    clearCiv(team);
                    break;
                case "setAge":
                    setTeamAge(team, target.dataset.age);
                    break;
                case "selectUnit":
                    selectUnit(
                        team,
                        target.dataset.slug,
                        target.dataset.name,
                    );
                    break;
                case "clearUnit":
                    clearUnit(team);
                    break;
                case "setRelics":
                    setRelics(team, target.dataset.value);
                    break;
                case "setKills":
                    setStartKills(team, target.dataset.value);
                    break;
            }
        });
    });
}

function clampInt(n, lo, hi, dflt) {
    n = parseInt(n, 10);
    if (isNaN(n)) return dflt;
    return Math.max(lo, Math.min(hi, n));
}

function setRelics(teamNum, n) {
    teamState[teamNum].relics = clampInt(n, 0, RELIC_MAX, RELIC_MAX);
    renderSelection(teamNum);
}

function setStartKills(teamNum, n) {
    teamState[teamNum].startKills = clampInt(n, 0, KILL_BONUS_MAX, 0);
    renderSelection(teamNum);
}

function leaveBattleForRosterEdit() {
    battleRequest.cancel();
    battleLoading = false;
    cancelMatchupPreview();
    currentBattle = null;
    pageSim?.reset();
    setSimPhase(false);
}

async function selectCiv(teamNum, civName) {
    leaveBattleForRosterEdit();
    const state = teamState[teamNum];
    state.civ = civName;
    state.unitSlug = null;
    state.unitName = null;
    state.civData = null;
    renderSelection(teamNum);
    refreshArenaPreview();

    const ticket = civRequests[teamNum].begin();
    try {
        if (!catalog.files[civName]) throw new Error(`Unknown civilization: ${civName}`);
        const data = civCache.get(civName) || await requestJson(catalog.files[civName], {signal:ticket.signal});
        if (!ticket.isCurrent() || state.civ !== civName) return false;
        state.civData = data;
        civCache.set(civName,data);
    } catch (e) {
        if (!ticket.isCurrent() || e.name === "AbortError") return false;
        console.error("Failed to load civ data:", e);
    }
    renderSelection(teamNum);
    scheduleMatchupPreview();
    return !!state.civData;
}

function clearCiv(teamNum) {
    delete document.documentElement.dataset.simulatorPrefilled;
    civRequests[teamNum].cancel();
    leaveBattleForRosterEdit();
    teamState[teamNum].civ = null;
    teamState[teamNum].unitSlug = null;
    teamState[teamNum].unitName = null;
    teamState[teamNum].civData = null;
    renderSelection(teamNum);
    refreshArenaPreview();
    scheduleMatchupPreview();
    if (teamState[1].civ && teamState[1].unitSlug && teamState[2].civ && teamState[2].unitSlug) {
        setDrawerOpen(false);
    }
}

function setTeamAge(teamNum, age) {
    leaveBattleForRosterEdit();
    teamState[teamNum].age = age;
    teamState[teamNum].unitSlug = null;
    teamState[teamNum].unitName = null;
    renderSelection(teamNum);
    refreshArenaPreview();
}

function selectUnit(teamNum, slug, name) {
    leaveBattleForRosterEdit();
    teamState[teamNum].unitSlug = slug;
    teamState[teamNum].unitName = name;
    trackEvent('unit_selected', { team: teamNum, civ: teamState[teamNum].civ || '', unit: slug });
    // Preload canvas image: the idle sprite in the team's player colour (Team A
    // blue, Team B red) when the unit has a square sprite, else the portrait.
    // unitIsSprite drives no-circle render.
    const url = spriteFor(name, teamNum);
    if (url) {
        const img = new Image();
        img.addEventListener("load", refreshArenaPreview, { once: true });
        img.src = url;
        unitImages[teamNum] = img;
    } else {
        unitImages[teamNum] = null;
    }
    unitIsSprite[teamNum] = hasSprite(name);
    // Preload the attack sprite-sheet (animated frames) if this unit has one.
    // Sheets only exist in red, so Team A gets a client-side blue recolour
    // (see team-colour.mjs) and never flashes red while attacking.
    const sheet = (typeof sheetFor === "function") ? sheetFor(name) : null;
    if (sheet && sheet.url) {
        let sImg;
        if (teamNum === 1) {
            sImg = blueSheetImage(sheet.url);
        } else {
            sImg = new Image();
            sImg.src = sheet.url;
        }
        unitSheets[teamNum] = { img: sImg, meta: sheet };
    } else {
        unitSheets[teamNum] = null;
    }
    renderSelection(teamNum);
    refreshArenaPreview();
    scheduleMatchupPreview();
    if (teamState[1].civ && teamState[1].unitSlug && teamState[2].civ && teamState[2].unitSlug) {
        setDrawerOpen(false);
    }
}

function clearUnit(teamNum) {
    delete document.documentElement.dataset.simulatorPrefilled;
    leaveBattleForRosterEdit();
    teamState[teamNum].unitSlug = null;
    teamState[teamNum].unitName = null;
    renderSelection(teamNum);
    refreshArenaPreview();
}

// ===== RAIL SEARCH (civ + unique unit) =====
// Index = every enabled civ + every unique unit (embedded as UNIT_SEARCH by the
// template). Typing filters; clicking a civ opens its unit grid, clicking a
// unique unit picks that civ + unit directly. Standard units stay reachable via
// the civ -> unit grid.
const _UNIT_SEARCH =
    Array.isArray(catalog.search)
        ? catalog.search
        : [];
const SEARCH_ITEMS = (() => {
    const items = [];
    const enabled = new Set(ENABLED_CIVS);
    for (const civ of ENABLED_CIVS) {
        items.push({ type: "civ", civ, name: civ, _search: civ.toLowerCase() });
    }
    for (const u of _UNIT_SEARCH) {
        if (!enabled.has(u.civ)) continue;
        if (!isBattlePickerUnit(u)) continue;
        items.push({
            type: "unit",
            civ: u.civ,
            slug: u.slug,
            name: u.name,
            _search: `${u.name} ${u.civ}`.toLowerCase(),
        });
    }
    return items;
})();
const _searchResults = { 1: [], 2: [] };

function renderSearchResults(teamNum, raw) {
    const box = document.getElementById(`team${teamNum}SearchResults`);
    if (!box) return;
    const q = (raw || "").trim().toLowerCase();
    if (!q) {
        box.hidden = true;
        _searchResults[teamNum] = [];
        return;
    }
    const matches = SEARCH_ITEMS.filter((it) => it._search.includes(q)).slice(0, 40);
    _searchResults[teamNum] = matches;
    if (!matches.length) {
        box.innerHTML = '<div class="search-empty">No civ or unit matches</div>';
        box.hidden = false;
        return;
    }
    let html = "";
    matches.forEach((it, idx) => {
        if (it.type === "civ") {
            html += `<div class="search-result" data-idx="${idx}">
                <img class="emblem" src="${civEmblem(it.civ)}" alt="" onerror="this.style.display='none'" />
                <span class="sr-name">${escapeHtml(it.name)}</span>
                <span class="sr-sub">Civ</span>
            </div>`;
        } else {
            const useSprite =
                typeof hasSprite === "function" && hasSprite(it.name);
            const iUrl = useSprite ? spriteFor(it.name, teamNum) : unitIconUrl(it.name);
            html += `<div class="search-result" data-idx="${idx}">
                <img class="${useSprite ? "" : "emblem"}" src="${iUrl}" alt="" onerror="this.style.display='none'" />
                <span class="sr-name">${escapeHtml(it.name)}</span>
                <span class="sr-sub">${escapeHtml(it.civ)}</span>
            </div>`;
        }
    });
    box.innerHTML = html;
    box.hidden = false;
}

function clearSearch(teamNum) {
    const input = document.getElementById(`team${teamNum}Search`);
    const box = document.getElementById(`team${teamNum}SearchResults`);
    if (input) input.value = "";
    if (box) {
        box.hidden = true;
        box.innerHTML = "";
    }
    _searchResults[teamNum] = [];
}

async function pickFromSearch(teamNum, item) {
    clearSearch(teamNum);
    if(!await selectCiv(teamNum, item.civ)) return; // a cancelled search must not select its old unit
    if (item.type === "unit" && teamState[teamNum].civ === item.civ && teamState[teamNum].civData) {
        selectUnit(teamNum, item.slug, item.name);
    }
}

function initRailSearch() {
    [1, 2].forEach((teamNum) => {
        const input = document.getElementById(`team${teamNum}Search`);
        const box = document.getElementById(`team${teamNum}SearchResults`);
        if (!input || !box) return;
        input.addEventListener("input", () =>
            renderSearchResults(teamNum, input.value),
        );
        input.addEventListener("focus", () => {
            if (input.value.trim()) renderSearchResults(teamNum, input.value);
        });
        // Delay hide so a result click registers before blur dismisses the list.
        input.addEventListener("blur", () =>
            setTimeout(() => {
                box.hidden = true;
            }, 160),
        );
        input.addEventListener("keydown", (e) => {
            if (e.key === "Escape") clearSearch(teamNum);
        });
        // mousedown fires before the input's blur, so the pick still registers.
        box.addEventListener("mousedown", (e) => {
            const el = e.target.closest("[data-idx]");
            if (!el) return;
            e.preventDefault();
            const item = _searchResults[teamNum][parseInt(el.dataset.idx, 10)];
            if (item) pickFromSearch(teamNum, item);
        });
    });
}

// ===== PHASE TRANSITION (pick <-> battle) =====
// Battle expands the arena and shrinks the rails to the picked unit + live team
// stats. The media controls remain in place below the arena in every phase.
function setSimPhase(battle) {
    const stage = document.getElementById("simStage");
    if (stage) stage.classList.toggle("battle-active", battle);
    const hide = (id, h) => {
        const el = document.getElementById(id);
        if (el) el.hidden = h;
    };
    hide("battleTimer", !battle);
    hide("dmgToggle", !battle);
    const showMatchupCards = battle || !!currentBattle;
    hide("team1Live", !showMatchupCards);
    hide("team2Live", !showMatchupCards);
    const readyBoth = !!(teamState[1].civ && teamState[1].unitSlug && teamState[2].civ && teamState[2].unitSlug);
    hide("swapTeamsBtn", !readyBoth);
    hide("copyMatchupBtn", !readyBoth);
    const runBtn = document.getElementById("ptRunBtn");
    if (runBtn) runBtn.disabled = battleLoading || !readyBoth;
    const hint = document.getElementById("startHint");
    if (battle) {
        if (hint) hint.style.display = "none";
    } else {
        hide("debugPanel", true);
        const t = document.getElementById("dmgToggle");
        if (t) t.setAttribute("aria-expanded", "false");
        updateStartReady();
    }
    syncPlayerControls();
}

function syncPlayerControls() {
    const button = document.getElementById("playPauseBtn");
    const restartButton = document.getElementById("restartBtn");
    const stage = document.getElementById("simStage");
    if (!button) return;

    const ready = !!(
        teamState[1].civ && teamState[1].unitSlug &&
        teamState[2].civ && teamState[2].unitSlug
    );
    button.disabled = battleLoading || !ready;
    if (restartButton) {
        restartButton.disabled = battleLoading || !ready || !pageSim?.config;
    }
    button.classList.toggle("loading", battleLoading);
    stage?.classList.toggle(
        "battle-running",
        !!pageSim?.running && !pageSim.paused,
    );

    if (battleLoading) {
        button.dataset.state = "loading";
        button.setAttribute("aria-label", "Preparing battle");
    } else if (pageSim?.running && !pageSim.paused) {
        button.dataset.state = "pause";
        button.setAttribute("aria-label", "Pause battle");
    } else if (pageSim?.running && pageSim.paused) {
        button.dataset.state = "play";
        button.setAttribute("aria-label", "Resume battle");
    } else if (pageSim?.complete) {
        button.dataset.state = "play";
        button.setAttribute("aria-label", "Start a new battle");
    } else {
        button.dataset.state = "play";
        button.setAttribute("aria-label", "Start battle");
    }
}

// ===== PAGE-SIDE V3 PLAYBACK DRIVER =====
// ===== INITIALIZATION =====
let pageSim = null;
let currentBattle = null;
let battleLoading = false;
let matchupPreviewSequence = 0;
let matchupPreviewTimer = null;
const PLAYBACK_SPEEDS = [1.7, 3, 6, 1];
let playbackSpeedIndex = 0;

function setPlaybackSpeed(index) {
    playbackSpeedIndex = ((index % PLAYBACK_SPEEDS.length) + PLAYBACK_SPEEDS.length)
        % PLAYBACK_SPEEDS.length;
    const speed = PLAYBACK_SPEEDS[playbackSpeedIndex];
    if (pageSim) pageSim.speedMultiplier = speed;
    const label = document.getElementById("speedLabel");
    const button = document.getElementById("speedBtn");
    if (label) label.textContent = `${speed}×`;
    if (button) button.setAttribute("aria-label", `Playback speed ${speed}x`);
}

const battleRequest = new LatestRequest();
const previewRequest = new LatestRequest();
const civRequests = {1: new LatestRequest(), 2: new LatestRequest()};
const civCache = new Map();
const buildBattlePayload = seed => readBattleOptions(teamState, seed);
const fetchBattleConfig = (payload, signal) => requestJson("/api/v3/battle-config", {method:"POST", body:payload, signal});
function preserveForReload() {
    const url = new URL(location.href);
    for(const side of [1,2]) {
        const state = teamState[side];
        for(const [key,value] of [['civ',state.civ],['unit',state.unitSlug],['age',state.age],['relics',state.relics],['kills',state.startKills]]) {
            if(value !== null && value !== undefined) url.searchParams.set(key+side,String(value));
        }
        url.searchParams.set('count'+side,document.getElementById('team'+side+'Count').value);
        url.searchParams.set('resources'+side,document.getElementById('team'+side+'Resources').value);
    }
    url.searchParams.set('mode',document.querySelector('input[name="armyMode"]:checked')?.value || 'cost');
    history.replaceState(history.state,'',url.pathname+url.search+url.hash);
}

function cancelMatchupPreview() {
    previewRequest.cancel();
    matchupPreviewSequence += 1;
    if (matchupPreviewTimer !== null) {
        clearTimeout(matchupPreviewTimer);
        matchupPreviewTimer = null;
    }
}

function scheduleMatchupPreview(delay = 100) {
    cancelMatchupPreview();
    if (pageSim?.config) return;
    const ready = teamState[1].civ && teamState[1].unitSlug
        && teamState[2].civ && teamState[2].unitSlug;
    if (!ready) {
        currentBattle = null;
        setSimPhase(false);
        return;
    }
    const sequence = matchupPreviewSequence;
    matchupPreviewTimer = setTimeout(async () => {
        matchupPreviewTimer = null;
        try {
            const ticket = previewRequest.begin();
            const config = await fetchBattleConfig(buildBattlePayload(0), ticket.signal);
            if (!ticket.isCurrent()) return;
            if (sequence !== matchupPreviewSequence || pageSim?.config) return;
            renderMatchupCards(config);
            pageSim?.showSelectionPreview(teamState, unitImages, config.teams.map(team => team.count));
        } catch (error) {
            if (sequence !== matchupPreviewSequence || error.name === "AbortError") return;
            if(error.requiresReload) preserveForReload();
            console.error("Could not load matchup statistics", error);
            currentBattle = null;
            setSimPhase(false);
        }
    }, delay);
}

const {updateStats, renderMatchupCards} = createStatisticsView({
    getBattle: () => currentBattle, setBattle: value => {currentBattle = value;},
    getPageSim: () => pageSim, unitImages, unitIsSprite, setSimPhase,
});
const PageSim = createPlaybackController({updateStats, syncPlayerControls, updateBattleWinner});

function initResponsiveMatchupCards() {
    // Telemetry now renders natively in #ptTelemetryBox for both desktop and mobile.
}

async function initialize() {
    initResponsiveMatchupCards();
    const canvas = document.getElementById("battleCanvas");
    pageSim = new PageSim(canvas);
    // Nothing in the templates reaches for the old `simulation` global (grepped
    // at cutover), but this module declares nothing globally, so expose the
    // driver for console debugging and any future inline straggler.
    window.simulation = pageSim;

    const arenaReady = requestJson(catalog.arena_url).then(arena => {
        if(!pageSim.config) {
            pageSim.initializeArena(arena);
            pageSim.showSelectionPreview(teamState,unitImages,currentBattle ? [currentBattle.team1_count,currentBattle.team2_count] : null);
        } else {
            // A slow initial map must not erase a battle already started by the user.
            pageSim.previewPlacementByOwner = arena.placementByOwner;
        }
    }).catch(error => {
        console.error("Could not load the Golden Arena preview", error);
        pageSim.setStatus("Could not load the arena preview", true);
    });

    // Render initial selection UI
    initSelectionDelegation();
    initRailSearch();
    renderSelection(1);
    renderSelection(2);

    // Video-player controls: Play starts or resumes, while the dedicated
    // restart control always starts a fresh randomized run.
    document.getElementById("playPauseBtn").addEventListener("click", async () => {
        if (battleLoading) return;
        if (pageSim.running) {
            pageSim.pause();
            return;
        }
        await startBattle();
    });
    document.getElementById("ptRunBtn")?.addEventListener("click", () => {
        document.getElementById("playPauseBtn")?.click();
    });
    document.querySelectorAll("[data-pt-toggle-draft]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const drawer = document.getElementById("portalDraftDrawer");
            if (!drawer) return;
            const willOpen = drawer.hidden;
            setDrawerOpen(willOpen);
            if (willOpen && drawer.getBoundingClientRect().top < 72) {
                drawer.scrollIntoView({ behavior: "smooth", block: "nearest" });
            }
        });
    });
    const settingsBtn = document.getElementById("simSettingsBtn");
    const settingsPanel = document.getElementById("simSettingsPanel");
    if (settingsBtn && settingsPanel) {
        settingsBtn.addEventListener("click", () => {
            const willOpen = settingsPanel.hidden;
            settingsPanel.hidden = !willOpen;
            settingsBtn.setAttribute("aria-expanded", String(willOpen));
        });
    }
    document.getElementById("restartBtn").addEventListener("click", async () => {
        if (battleLoading || !pageSim.config) return;
        if (pageSim.running && !pageSim.paused) pageSim.pause();
        await startBattle();
    });
    document.getElementById("speedBtn").addEventListener("click", () => {
        setPlaybackSpeed(playbackSpeedIndex + 1);
    });
    setPlaybackSpeed(0);

    document.getElementById("swapTeamsBtn")?.addEventListener("click", async () => {
        const s1 = { ...teamState[1] }, s2 = { ...teamState[2] };
        if (!s1.civ || !s1.unitSlug || !s2.civ || !s2.unitSlug) return;
        leaveBattleForRosterEdit();
        teamState[1].civ = s2.civ; teamState[1].unitSlug = s2.unitSlug; teamState[1].unitName = s2.unitName; teamState[1].civData = s2.civData;
        teamState[2].civ = s1.civ; teamState[2].unitSlug = s1.unitSlug; teamState[2].unitName = s1.unitName; teamState[2].civData = s1.civData;
        [1, 2].forEach((n) => {
            const st = teamState[n];
            const url = spriteFor(st.unitName, n);
            if (url) {
                const img = new Image();
                img.addEventListener("load", refreshArenaPreview, { once: true });
                img.src = url;
                unitImages[n] = img;
            } else unitImages[n] = null;
            unitIsSprite[n] = hasSprite(st.unitName);
            const sheet = typeof sheetFor === "function" ? sheetFor(st.unitName) : null;
            unitSheets[n] = sheet?.url ? { img: n === 1 ? blueSheetImage(sheet.url) : Object.assign(new Image(), { src: sheet.url }), meta: sheet } : null;
            renderSelection(n);
        });
        refreshArenaPreview();
        scheduleMatchupPreview(10);
    });

    document.getElementById("copyMatchupBtn")?.addEventListener("click", async () => {
        const btn = document.getElementById("copyMatchupBtn");
        preserveForReload();
        const shareUrl = new URL(location.href);
        shareUrl.searchParams.set("autorun", "1");
        try {
            await navigator.clipboard.writeText(shareUrl.toString());
            trackEvent("share_link_copied", {
                civ1: teamState[1].civ || "", unit1: teamState[1].unitSlug || "",
                civ2: teamState[2].civ || "", unit2: teamState[2].unitSlug || "",
            });
            if (btn) {
                const orig = btn.textContent;
                btn.textContent = "Copied!";
                setTimeout(() => { btn.textContent = orig; }, 1400);
            }
        } catch {
            history.replaceState(history.state, "", shareUrl.pathname + shareUrl.search);
        }
    });

    // Damage-breakdown toggle (battle phase only).
    const dmgToggle = document.getElementById("dmgToggle");
    if (dmgToggle) {
        dmgToggle.addEventListener("click", () => {
            const panel = document.getElementById("debugPanel");
            if (!panel) return;
            const willOpen = panel.hidden;
            panel.hidden = !willOpen;
            dmgToggle.setAttribute("aria-expanded", String(willOpen));
        });
    }
    // Army mode toggle
    const invalidateBattleOptions = () => {
        if (battleLoading || pageSim?.config) leaveBattleForRosterEdit();
    };
    document
        .querySelectorAll('input[name="armyMode"]')
        .forEach((radio) => {
            radio.addEventListener("change", (e) => {
                invalidateBattleOptions();
                const mode = e.target.value;
                if (mode === "count") {
                    document.getElementById(
                        "countInputs",
                    ).style.display = "grid";
                    document.getElementById(
                        "resourceInput",
                    ).style.display = "none";
                } else if (mode === "resources") {
                    document.getElementById(
                        "countInputs",
                    ).style.display = "none";
                    document.getElementById(
                        "resourceInput",
                    ).style.display = "flex";
                } else {
                    document.getElementById("countInputs").style.display = "none";
                    document.getElementById("resourceInput").style.display = "none";
                }
                updateOptionsCurrent();
                refreshArenaPreview();
                scheduleMatchupPreview();
            });
        });

    // Keep the collapsed-options summary in sync as numbers change.
    ["team1Count", "team2Count", "team1Resources", "team2Resources"].forEach((id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("input", () => {
            invalidateBattleOptions();
            if (id === "team1Count" || id === "team2Count") {
                const parsed = parseInt(el.value, 10);
                if (parsed > 27) el.value = "27";
            }
            updateOptionsCurrent();
            refreshArenaPreview();
            scheduleMatchupPreview();
        });
    });
    ["team1Count", "team2Count"].forEach((id) => {
        document.getElementById(id)?.addEventListener("change", (event) => {
            invalidateBattleOptions();
            event.target.value = String(Math.min(27, Math.max(1,
                parseInt(event.target.value, 10) || 27)));
            updateOptionsCurrent();
            refreshArenaPreview();
            scheduleMatchupPreview();
        });
    });
    ["team1Resources", "team2Resources"].forEach((id) => {
        document.getElementById(id)?.addEventListener("change", (event) => {
            invalidateBattleOptions();
            event.target.value = String(Math.max(1,
                parseInt(event.target.value, 10) || 5000));
            updateOptionsCurrent();
            scheduleMatchupPreview();
        });
    });
    updateOptionsCurrent();

    pageSim.render();
    await arenaReady;

    // Handle URL params for deep-linking from ranking hover cards
    const params = new URLSearchParams(window.location.search);
    const dl = (typeof readSimParams === "function") ? readSimParams(window.location.search) : null;
    if (dl && catalog.files[dl.civ1] && dl.unit1 && !teamState[1].civ) {
        const civ1 = dl.civ1;
        const unit1 = dl.unit1;
        if (dl && dl.age1) setTeamAge(1, dl.age1);
        const selected = await selectCiv(1, civ1);
        // Find unit in civ data by slug
        if (selected && teamState[1].civ === civ1 && teamState[1].civData && !teamState[1].unitSlug) {
            const units =
                teamState[1].civData.units_by_age[
                    teamState[1].age
                ] || [];
            const found = units.find((u) => u.unit_slug === unit1);
            if (found)
                selectUnit(1, found.unit_slug, found.unit_name);
        }
        if (dl && dl.relics1 != null) setRelics(1, dl.relics1);
        if (dl && dl.kills1 != null) setStartKills(1, dl.kills1);
    }
    if (dl && catalog.files[dl.civ2] && dl.unit2 && !teamState[2].civ) {
        const civ2 = dl.civ2;
        const unit2 = dl.unit2;
        if (dl && dl.age2) setTeamAge(2, dl.age2);
        const selected = await selectCiv(2, civ2);
        if (selected && teamState[2].civ === civ2 && teamState[2].civData && !teamState[2].unitSlug) {
            const units =
                teamState[2].civData.units_by_age[
                    teamState[2].age
                ] || [];
            const found = units.find((u) => u.unit_slug === unit2);
            if (found)
                selectUnit(2, found.unit_slug, found.unit_name);
        }
        if (dl && dl.relics2 != null) setRelics(2, dl.relics2);
        if (dl && dl.kills2 != null) setStartKills(2, dl.kills2);
    }
    if (params.has("mode")) {
        const mode = params.get("mode");
        const radio = [...document.querySelectorAll('input[name="armyMode"]')].find(input => input.value === mode);
        if (radio) {
            radio.checked = true;
            radio.dispatchEvent(new Event("change"));
        }
        if (params.has("resources")) {
            for (const id of ["team1Resources", "team2Resources"]) {
                const element = document.getElementById(id);
                if (element) element.value = params.get("resources");
            }
        }
        for (const [param, id] of [
            ["resources1", "team1Resources"],
            ["resources2", "team2Resources"],
        ]) {
            if (params.has(param)) {
                document.getElementById(id).value = String(Math.max(1,
                    parseInt(params.get(param), 10) || 5000));
            }
        }
        for (const [param, id] of [
            ["count1", "team1Count"],
            ["count2", "team2Count"],
        ]) {
            if (params.has(param)) {
                document.getElementById(id).value = String(Math.min(27, Math.max(1,
                    parseInt(params.get(param), 10) || 27)));
            }
        }
        updateOptionsCurrent();
        refreshArenaPreview();
    }
    delete document.documentElement.dataset.simulatorPrefilled;
    if(!teamState[1].unitSlug || !teamState[2].unitSlug) {
        setDrawerOpen(true);
    } else {
        setDrawerOpen(false);
    }
    if (dl && dl.autorun && teamState[1].unitSlug && teamState[2].unitSlug) {
        await startBattle();
    }
}
if(document.readyState==='loading') document.addEventListener('DOMContentLoaded',initialize,{once:true});
else initialize();

window.addEventListener('pagehide',()=>{
    battleRequest.cancel(); cancelMatchupPreview();
    for(const request of Object.values(civRequests)) request.cancel();
    pageSim?.stop();
});
window.addEventListener('pageshow',event=>{
    if(!event.persisted||!pageSim)return;
    leaveBattleForRosterEdit(); refreshArenaPreview(); scheduleMatchupPreview();
});

async function startBattle() {
    const ticket = battleRequest.begin();
    const s1 = teamState[1],
        s2 = teamState[2];
    if (!s1.unitSlug || !s1.civ || !s2.unitSlug || !s2.civ) {
        alert(
            "Please select a civilization and unit for both teams",
        );
        return;
    }

    try {
        cancelMatchupPreview();
        setDrawerOpen(false);
        battleLoading = true;
        pageSim.state = "loading";
        syncPlayerControls();
        const settingsPanelEl = document.getElementById("simSettingsPanel");
        if (settingsPanelEl) settingsPanelEl.hidden = true;
        document.getElementById("simSettingsBtn")?.setAttribute("aria-expanded", "false");

        const seed = (Math.random() * 2 ** 32) >>> 0;
        const config = await fetchBattleConfig(buildBattlePayload(seed), ticket.signal);
        if (!ticket.isCurrent()) return;

        const assets = {
            2: { img: unitImages[1], sheet: unitSheets[1] },
            3: { img: unitImages[2], sheet: unitSheets[2] },
        };

        pageSim.reset();
        pageSim.setup({
            config,
            assets,
        });

        updateOptionsCurrent();
        renderMatchupCards(config);

        battleLoading = false;
        setSimPhase(true);
        trackEvent('battle_started', {
            civ1: s1.civ, unit1: s1.unitSlug,
            civ2: s2.civ, unit2: s2.unitSlug,
            mode: document.querySelector('input[name="armyMode"]:checked')?.value || 'cost',
        });
        pageSim.start();

        const arenaEl = document.getElementById("arena");
        if (arenaEl && typeof arenaEl.scrollIntoView === "function") {
            const arenaRect = arenaEl.getBoundingClientRect();
            const arenaFullyVisible = arenaRect.top >= 0
                && arenaRect.bottom <= window.innerHeight;
            const desktopShell = window.matchMedia(
                "(min-width: 1025px) and (min-height: 560px)",
            ).matches;
            if (!desktopShell && !arenaFullyVisible) {
                arenaEl.scrollIntoView({
                    behavior: "smooth",
                    block: "start",
                });
            }
        }
    } catch (error) {
        if (!ticket.isCurrent() || error.name === "AbortError") return;
        if(error.requiresReload) preserveForReload();
        console.error(error);
        pageSim.state = "failed";
        battleLoading = false;
        pageSim?.setStatus(`Could not start: ${error.message}`, true);
        alert(`Error: ${error.message}`);
        syncPlayerControls();
    }
}

function updateBattleWinner(winner) {
    if (currentBattle) currentBattle.winner = winner;
}

document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && pageSim) pageSim.pause();
});
