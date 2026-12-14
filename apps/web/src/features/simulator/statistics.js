import {ENGINE_ROOT} from './catalog.mjs';
const {summarizeMatchup} = await import(/* @vite-ignore */ `${ENGINE_ROOT}/v3-runtime/src/combat/matchup-summary.js`);
export function createStatisticsView({getBattle, setBattle, getPageSim, unitImages, unitIsSprite, setSimPhase}) {
// ===== LIVE STAT READOUT =====
function setText(id, value) {
    const element = document.getElementById(id);
    if (element) element.textContent = value;
}

function formatCombatMetric(value, suffix = "") {
    if (!Number.isFinite(value)) return "—";
    const rounded = Math.round(value * 10) / 10;
    return `${rounded.toFixed(Number.isInteger(rounded) ? 0 : 1)}${suffix}`;
}

function updateHealthBar(teamNum, hp, startingHp) {
    const fraction = startingHp > 0
        ? Math.max(0, Math.min(1, hp / startingHp))
        : 0;
    const fill = document.getElementById(`prog${teamNum}HealthFill`);
    const track = document.getElementById(`prog${teamNum}HealthTrack`);
    if (fill) fill.style.width = `${(fraction * 100).toFixed(2)}%`;
    if (track) {
        track.setAttribute("aria-valuenow", String(Math.round(fraction * 100)));
        track.setAttribute(
            "aria-valuetext",
            `${Math.round(hp)} of ${Math.round(startingHp)} HP remaining`,
        );
    }
}

function renderCallouts(teamNum, callouts) {
    const list = document.getElementById(`prog${teamNum}Callouts`);
    if (!list) return;
    list.replaceChildren();
    for (const text of callouts) {
        const item = document.createElement("li");
        item.textContent = text;
        list.append(item);
    }
    list.hidden = callouts.length === 0;
}

function unitCost(mechanics) {
    const cost = mechanics.cost;
    return cost.food + cost.wood + cost.gold;
}

function battleStatsFromConfig(config) {
    const [team1, team2] = config.teams;
    const team1Cost = unitCost(team1.mechanics);
    const team2Cost = unitCost(team2.mechanics);
    return {
        team1_civ: team1.civ,
        team1_unit: team1.unit_slug,
        team1_unit_name: team1.unit_name,
        team1_count: team1.count,
        team1_total_cost: team1Cost * team1.count,
        team1_unit_cost: team1Cost,
        team1_max_hp: team1.mechanics.hp,
        team1_start_hp: team1.mechanics.hp * team1.count,
        team2_civ: team2.civ,
        team2_unit: team2.unit_slug,
        team2_unit_name: team2.unit_name,
        team2_count: team2.count,
        team2_total_cost: team2Cost * team2.count,
        team2_unit_cost: team2Cost,
        team2_max_hp: team2.mechanics.hp,
        team2_start_hp: team2.mechanics.hp * team2.count,
        winner: null,
    };
}

let portalCache = {1: {}, 2: {}};

function renderPortalTelemetry(snapshot = null) {
    const box = document.getElementById("ptTelemetryBox");
    const bannerTitle = document.getElementById("ptBannerTitle");
    const kpiUnits = document.getElementById("ptKpiUnits");
    const kpiRes = document.getElementById("ptKpiRes");
    const kpiTtk = document.getElementById("ptKpiTtk");
    const currentBattle = getBattle();
    const p1 = portalCache[1] || {};
    const p2 = portalCache[2] || {};
    const name1 = p1.name || "Pick Team A";
    const name2 = p2.name || "Pick Team B";
    const d1 = document.getElementById("ptDraftNameA");
    const d2 = document.getElementById("ptDraftNameB");
    if (d1) d1.textContent = name1;
    if (d2) d2.textContent = name2;

    if (!currentBattle) {
        if (bannerTitle) bannerTitle.textContent = "Battle Simulation";
        if (kpiUnits) kpiUnits.textContent = "—";
        if (kpiRes) kpiRes.textContent = "—";
        if (kpiTtk) kpiTtk.textContent = "—";
        for (const id of ["ptIconA", "ptIconB"]) {
            const img = document.getElementById(id);
            if (img) img.hidden = true;
        }
        if (box) {
            box.innerHTML = `<div class="portal-method-note">Pick a civilization and unit for both Team A and Team B above to inspect equal-resource combat stats and time to kill.</div>`;
        }
        return;
    }

    if (bannerTitle && p1.name && p2.name) {
        bannerTitle.textContent = `${p1.name} vs ${p2.name}`;
    }

    const rows = { 2: [], 3: [] };
    for (const unit of snapshot?.units || []) {
        if (unit.owner === 2 || unit.owner === 3) rows[unit.owner].push(unit);
    }
    const t1Alive = rows[2].filter((u) => u.alive);
    const t2Alive = rows[3].filter((u) => u.alive);
    const hp1 = snapshot ? t1Alive.reduce((s, u) => s + u.hp, 0) : currentBattle.team1_start_hp;
    const hp2 = snapshot ? t2Alive.reduce((s, u) => s + u.hp, 0) : currentBattle.team2_start_hp;
    const cnt1 = snapshot ? t1Alive.length : currentBattle.team1_count;
    const cnt2 = snapshot ? t2Alive.length : currentBattle.team2_count;
    const pct1 = currentBattle.team1_start_hp > 0 ? Math.max(0, Math.min(100, Math.round((hp1 / currentBattle.team1_start_hp) * 100))) : 0;
    const pct2 = currentBattle.team2_start_hp > 0 ? Math.max(0, Math.min(100, Math.round((hp2 / currentBattle.team2_start_hp) * 100))) : 0;

    if (kpiUnits) kpiUnits.textContent = `${cnt1} vs ${cnt2}`;
    if (kpiRes) kpiRes.textContent = `${currentBattle.team1_total_cost} vs ${currentBattle.team2_total_cost}`;
    if (kpiTtk) kpiTtk.textContent = `${p1.ttk || "—"} vs ${p2.ttk || "—"}`;

    if (!box) return;
    const callouts = [
        ...(p1.callouts || []).map((c) => `${p1.name}: ${c}`),
        ...(p2.callouts || []).map((c) => `${p2.name}: ${c}`),
    ];
    const rowHtml = (name, teamCss, cnt, totalCnt, hp, startHp, pct, res, p) => `
      <tr>
        <td class="pt-tel-unit" style="border-left:3px solid ${teamCss}">${name}</td>
        <td>${cnt} / ${totalCnt}</td>
        <td>${Math.round(hp)} / ${Math.round(startHp)}<span class="pt-hp-bar"><span class="pt-hp-fill" style="width:${pct}%;background:${teamCss}"></span></span></td>
        <td>${res}</td>
        <td>${p.dmg || "—"}</td>
        <td>${p.dps || "—"}</td>
        <td>${p.ttk || "—"}</td>
        <td>${p.atkRld || "—"}</td>
        <td>${p.armMp || "—"}</td>
        <td>${p.rngSpd || "—"}</td>
      </tr>`;

    box.innerHTML = `<table class="pt-tel-table">
      <thead><tr><th>Army</th><th>Units</th><th>HP Left</th><th>Cost</th><th>Dmg</th><th>DPS</th><th>TTK</th><th>Atk / Rld</th><th>Armor</th><th>Rng / Spd</th></tr></thead>
      <tbody>
        ${rowHtml(name1, "var(--team1)", cnt1, currentBattle.team1_count, hp1, currentBattle.team1_start_hp, pct1, currentBattle.team1_total_cost, p1)}
        ${rowHtml(name2, "var(--team2)", cnt2, currentBattle.team2_count, hp2, currentBattle.team2_start_hp, pct2, currentBattle.team2_total_cost, p2)}
      </tbody>
    </table>` + (callouts.length ? `<div class="pt-callouts-strip">${callouts.join(" · ")}</div>` : "");
}

function renderUnitSpecs(teamNum, mechanics) {
    const el = document.getElementById(`prog${teamNum}Specs`);
    if (!mechanics) return;
    const cost = mechanics.cost || {};
    const costParts = [
        cost.food ? `${Math.round(cost.food)}F` : null,
        cost.wood ? `${Math.round(cost.wood)}W` : null,
        cost.gold ? `${Math.round(cost.gold)}G` : null,
    ].filter(Boolean).join(" ");
    const atkMap = mechanics.attack_classes || {};
    const armMap = mechanics.armor_classes || {};
    const baseAtk = mechanics.behavior_class === "melee"
        ? (atkMap["4"] ?? atkMap["3"] ?? mechanics.attack ?? 0)
        : (atkMap["3"] ?? atkMap["4"] ?? mechanics.attack ?? 0);
    const reload = mechanics.reload_seconds ?? mechanics.reload_time ?? 0;
    const meleeArm = armMap["4"] ?? mechanics.melee_armor ?? 0;
    const pierceArm = armMap["3"] ?? mechanics.pierce_armor ?? 0;
    const rangeTiles = mechanics.attack_range_tiles ?? mechanics.range ?? 0;
    const rangeText = rangeTiles > 0
        ? (Number.isInteger(rangeTiles) ? String(rangeTiles) : Number(rangeTiles).toFixed(1))
        : "Melee";
    const speed = mechanics.speed_tiles_per_second ?? mechanics.speed ?? 0;
    const atkRld = `${Math.round(baseAtk)} / ${Number(reload).toFixed(2)}s`;
    const armMp = `${Math.round(meleeArm)} / ${Math.round(pierceArm)}`;
    const rngSpd = `${rangeText} / ${Number(speed).toFixed(2)}`;
    portalCache[teamNum] = {
        ...portalCache[teamNum],
        atkRld,
        armMp,
        rngSpd,
        unitCost: costParts || "0",
    };
    if (!el) return;
    const rows = [
        ["HP", Math.round(mechanics.hp || 0)],
        ["Atk / Reload", atkRld],
        ["Armor M / P", armMp],
        ["Range / Spd", rngSpd],
        ["Unit Cost", costParts || "0"],
    ];
    el.innerHTML = rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("");
    el.hidden = false;
}

function renderMatchupCards(config) {
    const pageSim = getPageSim();
    const [team1, team2] = config.teams;
    setBattle(battleStatsFromConfig(config));
    const summaries = [
        summarizeMatchup(team1.mechanics, team2.mechanics),
        summarizeMatchup(team2.mechanics, team1.mechanics),
    ];
    for (const [index, team] of [team1, team2].entries()) {
        const teamNum = index + 1;
        const summary = summaries[index];
        const dmg = formatCombatMetric(summary.damagePerHit);
        const dps = formatCombatMetric(summary.damagePerSecond);
        const ttk = formatCombatMetric(summary.timeToKillSeconds, "s");
        portalCache[teamNum] = {
            ...portalCache[teamNum],
            name: `${team.civ} ${team.unit_name}`,
            dmg,
            dps,
            ttk,
            callouts: summary.callouts,
        };
        setText(`prog${teamNum}Name`, `${team.civ} ${team.unit_name}`);
        setText(`prog${teamNum}Damage`, dmg);
        setText(`prog${teamNum}Dps`, dps);
        setText(`prog${teamNum}Ttk`, ttk);
        const ttkMetric = document.getElementById(`prog${teamNum}TtkMetric`);
        if (ttkMetric) {
            ttkMetric.title = summary.timeToKillHelp;
            ttkMetric.setAttribute(
                "aria-label",
                `Time to kill ${formatCombatMetric(summary.timeToKillSeconds, " seconds")}. ${summary.timeToKillHelp}`,
            );
        }
        renderCallouts(teamNum, summary.callouts);
        renderUnitSpecs(teamNum, team.mechanics);
        const icon = document.getElementById(`prog${teamNum}Icon`);
        const letter = teamNum === 1 ? "A" : "B";
        const ptIcon = document.getElementById(`ptIcon${letter}`);
        const ptDraftImg = document.getElementById(`ptDraftImg${letter}`);
        if (unitImages[teamNum]?.src) {
            if (icon) {
                icon.src = unitImages[teamNum].src;
                icon.classList.toggle("sprite", !!unitIsSprite[teamNum]);
                icon.style.display = "";
            }
            if (ptIcon) {
                ptIcon.src = unitImages[teamNum].src;
                ptIcon.hidden = false;
            }
            if (ptDraftImg) {
                ptDraftImg.src = unitImages[teamNum].src;
                ptDraftImg.hidden = false;
            }
        }
    }
    updateStats(null);
    setSimPhase(!!pageSim?.config);
}

function updateStats(snapshot, unitIndex = new Map()) {
    const currentBattle = getBattle();
    const rows = { 2: [], 3: [] };
    for (const unit of snapshot?.units || []) {
        if (unit.owner === 2 || unit.owner === 3) rows[unit.owner].push(unit);
    }
    const t1Alive = rows[2].filter((unit) => unit.alive);
    const t2Alive = rows[3].filter((unit) => unit.alive);
    const t1Hp = snapshot
        ? t1Alive.reduce((sum, unit) => sum + unit.hp, 0)
        : (currentBattle?.team1_start_hp || 0);
    const t2Hp = snapshot
        ? t2Alive.reduce((sum, unit) => sum + unit.hp, 0)
        : (currentBattle?.team2_start_hp || 0);
    const t1AliveCount = snapshot ? t1Alive.length : (currentBattle?.team1_count || 0);
    const t2AliveCount = snapshot ? t2Alive.length : (currentBattle?.team2_count || 0);
    const battleTime = (snapshot?.tick ?? 0) / 60;

    setText("battleTimer", `${battleTime.toFixed(1)}s`);

    setText("prog1Units",
        `${t1AliveCount} / ${rows[2].length || currentBattle?.team1_count || 0}`);
    setText("prog1Hp",
        `${Math.round(t1Hp)} / ${Math.round(currentBattle?.team1_start_hp || 0)}`);
    updateHealthBar(1, t1Hp, currentBattle?.team1_start_hp || 0);
    if (currentBattle) {
        setText("prog1Res", currentBattle.team1_total_cost);
        const lostFraction = currentBattle.team1_start_hp > 0
            ? 1 - t1Hp / currentBattle.team1_start_hp : 0;
        const t1Lost = Math.round(currentBattle.team1_total_cost * lostFraction);
        setText("prog1Lost", t1Lost);
    }

    setText("prog2Units",
        `${t2AliveCount} / ${rows[3].length || currentBattle?.team2_count || 0}`);
    setText("prog2Hp",
        `${Math.round(t2Hp)} / ${Math.round(currentBattle?.team2_start_hp || 0)}`);
    updateHealthBar(2, t2Hp, currentBattle?.team2_start_hp || 0);
    if (currentBattle) {
        setText("prog2Res", currentBattle.team2_total_cost);
        const lostFraction = currentBattle.team2_start_hp > 0
            ? 1 - t2Hp / currentBattle.team2_start_hp : 0;
        const t2Lost = Math.round(currentBattle.team2_total_cost * lostFraction);
        setText("prog2Lost", t2Lost);
    }
    renderPortalTelemetry(snapshot);
}


return {updateStats, renderMatchupCards};
}
