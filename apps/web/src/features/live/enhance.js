/* Interactive controller for /live (Live Matches, Lobbies, Player Profiles, Meta Pulse). */
import { trackEvent } from "../../lib/operations.mjs";

(function () {
  const esc = (v) =>
    String(v ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");

  const fmtInt = (n) => {
    if (n === null || n === undefined || n === "") return "—";
    const num = typeof n === "number" ? n : Number(n);
    return Number.isFinite(num) ? num.toLocaleString("en-US") : "—";
  };
  const fmtPct = (n) => (typeof n === "number" && Number.isFinite(n) ? `${n.toFixed(1)}%` : "—");

  function fmtDur(sec) {
    if (typeof sec !== "number" || !Number.isFinite(sec) || sec < 0) return "—";
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60);
    if (h > 0) return `${h}h ${String(m).padStart(2, "0")}m`;
    return `${m}:${String(s).padStart(2, "0")}`;
  }

  function fmtAgo(iso) {
    if (!iso) return "";
    const t = Date.parse(iso);
    if (!Number.isFinite(t)) return "";
    const sec = Math.max(0, Math.floor((Date.now() - t) / 1000));
    if (sec < 60) return `${sec}s ago`;
    if (sec < 3600) return `${Math.floor(sec / 60)}m ago`;
    if (sec < 86400) return `${Math.floor(sec / 3600)}h ago`;
    return `${Math.floor(sec / 86400)}d ago`;
  }

  function winColor(wr) {
    if (typeof wr !== "number") return "var(--text-muted)";
    if (wr >= 53) return "var(--strong)";
    if (wr <= 47) return "var(--weak)";
    return "var(--gold-light)";
  }

  function civImg(url, name) {
    if (!url) return "";
    return `<img class="live-civ-ico" src="${esc(url)}" alt="${esc(name || "")}" width="20" height="20" loading="lazy" />`;
  }

  function mapThumb(url, name) {
    if (!url) return `<span class="live-map-thumb" aria-hidden="true"></span>`;
    return `<img class="live-map-thumb" src="${esc(url)}" alt="${esc(name || "")}" width="28" height="28" loading="lazy" />`;
  }

  async function getJson(url) {
    const r = await fetch(url, { headers: { Accept: "application/json" } });
    if (!r.ok) {
      let msg = `HTTP ${r.status}`;
      try {
        const body = await r.json();
        if (body && body.error) msg = body.error;
      } catch {}
      throw new Error(msg);
    }
    return r.json();
  }

  function cleanMapTitle(raw) {
    const s = String(raw || "")
      .replace(/\s*\((?:Scenario|Custom|Coop)\)\s*/gi, "")
      .replace(/_/g, " ")
      .replace(/\s{2,}/g, " ")
      .trim();
    return s || String(raw || "Custom Map");
  }

  // State
  const state = {
    tab: "lobbies",
    playerData: null,
    customData: null,
    customKind: "all",
    customVsAi: "all",
    rulesCatSlug: null,
    chartLadder: null,
    chartWindow: "90d",
    civScope: "90d",
    profileId: null,
    featuredLoaded: false,
    lobbiesTimer: null,
  };

  // Elements
  const tabBtns = [...document.querySelectorAll(".portal-btab[data-tab]")];
  const panels = {
    lobbies: document.getElementById("panel-lobbies"),
    players: document.getElementById("panel-players"),
  };

  function updateUrl(params) {
    const url = new URL(window.location.href);
    Object.entries(params).forEach(([k, v]) => {
      if (v === null || v === undefined || v === "") url.searchParams.delete(k);
      else url.searchParams.set(k, String(v));
    });
    history.replaceState({}, "", url.pathname + (url.search || ""));
  }

  function normalizeTab(raw) {
    if (raw === "players") return "players";
    return "lobbies";
  }

  function switchTab(tab, opts = {}) {
    tab = normalizeTab(tab);
    state.tab = tab;
    tabBtns.forEach((b) => {
      const on = b.dataset.tab === tab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    Object.entries(panels).forEach(([k, el]) => {
      if (el) el.hidden = k !== tab;
    });
    if (!opts.skipUrl) {
      updateUrl({
        tab: tab === "lobbies" ? null : tab,
        profile: tab === "players" ? state.profileId : null,
        rules: tab === "lobbies" ? state.rulesCatSlug : null,
        cat: null,
      });
    }
    if (tab === "lobbies") {
      if (!state.customData) loadCustomScenarios();
      else {
        renderCustomSplit();
        if (state.rulesCatSlug) openCustomRulesModal(state.rulesCatSlug, { skipUrl: true });
      }
    }
    if (tab === "players") {
      if (!state.featuredLoaded) loadLeaderboardDirectory();
      if (state.profileId && !opts.skipProfileLoad) openPlayer(state.profileId, { skipUrl: true });
    }
  }

  function setKpis(data) {
    if (!data) return;
    const cnt = data.counts || {};
    const openTotal = Number(cnt.totalJoinableOpen || 0);
    const waiting = (data.categories || []).reduce(
      (sum, c) => sum + (c.openLobbies || []).reduce((s, lb) => s + Number(lb.humanCount || 0), 0),
      0
    );
    const elOpen = document.getElementById("kpiOpenLobbies");
    const elWait = document.getElementById("kpiPlayersWaiting");
    const elNoob = document.getElementById("kpiNoobOpen");
    if (elOpen) elOpen.textContent = fmtInt(openTotal);
    if (elWait) elWait.textContent = fmtInt(waiting);
    if (elNoob) elNoob.textContent = fmtInt(cnt.noobOpen || 0);
  }

  // ---- TAB 1: LIVE MATCHES ----
  function renderPlayerInline(p, alignRight) {
    const cls = p.verified ? "live-prow-btn is-verified" : "live-prow-btn";
    const displayName = (p.name || "").trim() || (p.profileId ? `Player #${p.profileId}` : "Player");
    const elo = p.rating ? `<span class="live-p-elo">${esc(p.rating)}</span>` : "";
    const flag = p.country ? `<span class="live-flag">${esc(p.country)}</span>` : "";
    const twitch = p.socialTwitchChannelUrl
      ? `<a class="live-twitch" href="${esc(p.socialTwitchChannelUrl)}" target="_blank" rel="noopener">LIVE</a>`
      : "";
    const nameBtn = p.profileId
      ? `<button type="button" class="${cls}" data-open-profile="${esc(p.profileId)}" title="${esc(displayName)}">${esc(displayName)}</button>`
      : `<span class="live-prow-btn" title="${esc(displayName)}">${esc(displayName)}</span>`;
    const civ = civImg(p.civImageUrl, p.civName);
    const civName = p.civSlug
      ? `<a class="live-civ-link" href="/civilizations/${esc(p.civSlug)}" title="${esc(p.civName)}">${civ}</a>`
      : civ;
    return alignRight
      ? `<div class="live-prow">${twitch}${elo}${nameBtn}${flag}${civName}</div>`
      : `<div class="live-prow">${civName}${flag}${nameBtn}${elo}${twitch}</div>`;
  }

  function renderMatchesTable(matches) {
    const tbody = document.getElementById("matchesBody");
    if (!matches || !matches.length) {
      tbody.innerHTML = `<tr><td colspan="4" class="live-empty">No live matches match your filters right now.</td></tr>`;
      return;
    }
    tbody.innerHTML = matches
      .map((m) => {
        const isRanked = ["rm_1v1", "rm_team", "ew_1v1", "ew_team"].includes(m.leaderboardId);
        const teams = m.teams || [];
        let matchupHtml = "";
        if (teams.length === 2) {
          const left = teams[0].map((p) => renderPlayerInline(p, true)).join("");
          const right = teams[1].map((p) => renderPlayerInline(p, false)).join("");
          matchupHtml = `<div class="live-matchup"><div class="live-team is-left">${left}</div><span class="live-vs-sep">vs</span><div class="live-team is-right">${right}</div></div>`;
        } else {
          const allP = teams.flat().map((p) => renderPlayerInline(p, false)).join("");
          matchupHtml = `<div class="live-ffa-grid">${allP}</div>`;
        }
        const adv = m.advisorUrl
          ? `<a class="live-btn live-btn-sm" href="${esc(m.advisorUrl)}" title="Open Matchup Advisor">Advisor</a>`
          : "";
        return `<tr>
          <td class="col-elo">
            <span class="live-elo-val">${m.averageRating ? esc(m.averageRating) : "—"}</span>
            <span class="live-mode-tag ${isRanked ? "is-ranked" : ""}">${esc(m.leaderboardName)}</span>
          </td>
          <td class="col-map">
            <div class="live-map-cell">
              ${mapThumb(m.mapImageUrl, m.mapName)}
              <div style="min-width:0">
                <span class="live-map-name" title="${esc(m.mapName)}">${esc(cleanMapTitle(m.mapName))}</span>
                <span class="live-map-sub">${esc(m.serverLabel)} · ${fmtDur(m.durationSec)}</span>
              </div>
            </div>
          </td>
          <td>${matchupHtml}</td>
          <td class="col-actions">
            <div class="live-actions-stack">
              <a class="live-btn live-btn-sm live-btn-teal" href="${esc(m.spectateUrl)}" title="Open directly in Age of Empires II: DE">Spectate</a>
              ${adv}
            </div>
          </td>
        </tr>`;
      })
      .join("");
  }

  function renderSidebarFromOverview(topCivs, topMaps, summary) {
    if (Array.isArray(topCivs)) {
      const civBox = document.getElementById("sideTopCivs");
      if (topCivs.length) {
        const maxPick = Math.max(...topCivs.map((c) => c.pickRate || 0), 1);
        civBox.innerHTML = topCivs
          .map((c) => {
            const label = c.civSlug
              ? `<a class="live-civ-link" href="/civilizations/${esc(c.civSlug)}">${civImg(c.civImageUrl, c.civName)}<span>${esc(c.civName)}</span></a>`
              : `<span class="live-civ-link">${civImg(c.civImageUrl, c.civName)}<span>${esc(c.civName)}</span></span>`;
            return `<div class="live-mini-row">
              ${label}
              <span><strong>${fmtPct(c.pickRate)}</strong> <span style="color:${winColor(c.winRate)}">(${fmtPct(c.winRate)} W)</span></span>
              <div class="live-mini-bar"><span style="width:${Math.round(((c.pickRate || 0) / maxPick) * 100)}%"></span></div>
            </div>`;
          })
          .join("");
      } else {
        civBox.innerHTML = `<div class="live-muted">Weekly sample unavailable.</div>`;
      }
    }

    if (Array.isArray(topMaps)) {
      const mapBox = document.getElementById("sideTopMaps");
      if (topMaps.length) {
        const maxS = Math.max(...topMaps.map((m) => m.sharePct || 0), 1);
        mapBox.innerHTML = topMaps
          .map((m) => `<div class="live-mini-row">
            <span class="live-civ-link">${mapThumb(m.mapImageUrl, m.mapName)}<span>${esc(m.mapName)}</span></span>
            <span><strong>${fmtPct(m.sharePct)}</strong></span>
            <div class="live-mini-bar is-teal"><span style="width:${Math.round(((m.sharePct || 0) / maxS) * 100)}%"></span></div>
          </div>`)
          .join("");
      }
    }

    const brkBox = document.getElementById("sideLiveBreakdown");
    if (summary && summary.byLadder) {
      const tot = Math.max(1, summary.totalMatches || 1);
      brkBox.innerHTML = summary.byLadder
        .slice(0, 6)
        .map((l) => `<div class="live-mini-row">
          <span>${esc(l.label)}</span>
          <span><strong>${fmtInt(l.count)}</strong></span>
          <div class="live-mini-bar"><span style="width:${Math.round((l.count / tot) * 100)}%"></span></div>
        </div>`)
        .join("");
    }
  }

  async function loadOverview() {
    const status = document.getElementById("matchesStatus");
    status.textContent = "Loading live feed…";
    try {
      const data = await getJson("/api/live/overview");
      setKpis(data.kpis);
      renderMatchesTable(data.matches);
      renderSidebarFromOverview(data.topCivs7d, data.topMaps7d, data.matchesSummary);
      status.classList.add("is-live");
      status.textContent = `${fmtInt(data.matchesSummary.totalMatches)} live · updated ${data.cache?.ageSec || 0}s ago`;
    } catch (err) {
      status.classList.remove("is-live");
      status.textContent = `Error: ${err.message}`;
      document.getElementById("matchesBody").innerHTML = `<tr><td colspan="4" class="live-empty">Could not reach live feed (${esc(err.message)}). Click Refresh to retry.</td></tr>`;
    }
  }

  async function loadMatches(force = false) {
    const status = document.getElementById("matchesStatus");
    const q = document.getElementById("matchesSearch").value.trim();
    const verified = document.getElementById("matchesVerified").checked ? "1" : "0";
    const sort = document.getElementById("matchesSort").value;
    const params = new URLSearchParams({ leaderboard: state.lb, q, verified, sort, limit: "150" });
    if (force) params.set("refresh", "1");
    status.textContent = "Refreshing…";
    try {
      const data = await getJson(`/api/live/matches?${params}`);
      document.getElementById("kpiLiveMatches").textContent = fmtInt(data.summary.totalMatches);
      document.getElementById("kpiPlayersInGame").textContent = fmtInt(data.summary.totalPlayers);
      renderMatchesTable(data.matches);
      renderSidebarFromOverview(null, null, data.summary);
      status.classList.add("is-live");
      status.textContent = `Showing ${data.matches.length} of ${fmtInt(data.filteredCount)} · updated ${data.cache?.ageSec || 0}s ago`;
    } catch (err) {
      status.classList.remove("is-live");
      status.textContent = `Error: ${err.message}`;
    }
  }

  // ---- TAB 2: OPEN LOBBIES ----
  async function loadLobbies(force = false) {
    const status = document.getElementById("lobbiesStatus");
    const tbody = document.getElementById("lobbiesBody");
    const q = document.getElementById("lobbiesSearch").value.trim();
    const openOnly = document.getElementById("lobbiesOpenOnly").checked ? "1" : "0";
    const noPass = document.getElementById("lobbiesNoPass").checked ? "1" : "0";
    const server = document.getElementById("lobbiesServer").value;
    const params = new URLSearchParams({ q, open_only: openOnly, no_password: noPass, server, limit: "150" });
    if (force) params.set("refresh", "1");
    status.textContent = "Loading lobbies…";
    try {
      const data = await getJson(`/api/live/lobbies?${params}`);
      state.lobbiesLoaded = true;
      document.getElementById("kpiOpenLobbies").textContent = fmtInt(data.summary.openLobbies);

      // Populate server dropdown once
      const sel = document.getElementById("lobbiesServer");
      if (sel.options.length <= 1 && data.summary.servers) {
        data.summary.servers.forEach((s) => {
          const opt = document.createElement("option");
          opt.value = s.id;
          opt.textContent = s.label;
          sel.appendChild(opt);
        });
      }

      status.classList.add("is-live");
      status.textContent = `${data.lobbies.length} of ${fmtInt(data.summary.totalLobbies)} rooms · ${fmtInt(data.summary.waitingPlayers)} waiting`;
      if (!data.lobbies.length) {
        tbody.innerHTML = `<tr><td colspan="5" class="live-empty">No open lobbies match your filters.</td></tr>`;
        return;
      }
      tbody.innerHTML = data.lobbies
        .map((lb) => {
          const pct = Math.min(100, Math.round((lb.filledSlots / Math.max(1, lb.totalSlots)) * 100));
          const lockTag = lb.password ? `<span class="live-mode-tag is-lock">Password</span>` : "";
          const modTag = lb.mod ? `<span class="live-mode-tag">Mod</span>` : "";
          const chips = (lb.players || [])
            .map((p) => {
              const r = p.rating ? `<span class="live-p-elo">${esc(p.rating)}</span>` : "";
              return p.profileId
                ? `<button type="button" class="live-wait-chip" data-open-profile="${esc(p.profileId)}">${p.country ? `<span class="live-flag">${esc(p.country)}</span>` : ""}${esc(p.name)}${r}</button>`
                : `<span class="live-wait-chip">${esc(p.name)}${r}</span>`;
            })
            .join("");
          return `<tr>
            <td>
              <div class="live-lobby-title">${esc(lb.name)}</div>
              <div class="live-lobby-meta">
                <span>${esc(lb.gameModeName)}</span>
                <span>· ${esc(lb.startingAgeName)}</span>
                <span>· Pop ${esc(lb.population)}</span>
                ${lockTag}${modTag}
              </div>
            </td>
            <td class="col-map">
              <div class="live-map-cell">
                ${mapThumb(lb.mapImageUrl, lb.mapName)}
                <div style="min-width:0">
                  <span class="live-map-name">${esc(lb.mapName)}</span>
                  <span class="live-map-sub">${esc(lb.serverLabel)}</span>
                </div>
              </div>
            </td>
            <td class="col-slots">
              <div><strong>${lb.filledSlots}/${lb.totalSlots}</strong> ${lb.averageRating ? `· <span class="live-p-elo">${lb.averageRating}</span>` : ""}</div>
              <div class="live-slot-bar"><div class="live-slot-fill" style="width:${pct}%"></div></div>
            </td>
            <td><div class="live-waiting-list">${chips || `<span class="live-muted">—</span>`}</div></td>
            <td class="col-actions"><a class="live-btn live-btn-sm live-btn-teal" href="${esc(lb.joinUrl)}">Join</a></td>
          </tr>`;
        })
        .join("");
    } catch (err) {
      status.classList.remove("is-live");
      status.textContent = `Error: ${err.message}`;
      tbody.innerHTML = `<tr><td colspan="5" class="live-empty">Could not load lobbies (${esc(err.message)}).</td></tr>`;
    }
  }

  // ---- TAB 3: PLAYER PROFILES ----
  async function loadLeaderboardDirectory() {
    try {
      const data = await getJson("/api/live/players/search");
      state.featuredLoaded = true;
      const feat = document.getElementById("featuredPlayers");
      feat.innerHTML =
        `<span class="live-muted">Quick jump:</span>` +
        (data.featured || [])
          .map(
            (p) =>
              `<button type="button" class="live-quick-chip" data-open-profile="${esc(p.profileId)}">${p.country ? `<span class="live-flag">${esc(p.country)}</span> ` : ""}${esc(p.name)}</button>`
          )
          .join("");

      const tbody = document.getElementById("leaderboardBody");
      const rows = data.profiles || [];
      tbody.innerHTML = rows
        .map((p) => {
          const dec = (p.wins || 0) + (p.losses || 0);
          const wr = dec ? (100 * p.wins) / dec : null;
          const streak = p.streak || 0;
          const stColor = streak > 0 ? "var(--strong)" : streak < 0 ? "var(--weak)" : "var(--text-dim)";
          return `<tr>
            <td class="col-rank">${esc(p.rank ?? "—")}</td>
            <td>
              <button type="button" class="live-prow-btn ${p.verified ? "is-verified" : ""}" data-open-profile="${esc(p.profileId)}">
                ${p.country ? `<span class="live-flag">${esc(p.country)}</span> ` : ""}${esc(p.name)}
              </button>
            </td>
            <td class="col-num"><strong style="color:var(--gold-light)">${fmtInt(p.rating)}</strong></td>
            <td class="col-num">${fmtInt(p.maxRating)}</td>
            <td class="col-num">${fmtInt(p.wins)} – ${fmtInt(p.losses)}</td>
            <td class="col-bar">
              <div class="live-bar-cell">
                <div class="live-bar-top"><span style="color:${winColor(wr)}">${fmtPct(wr)}</span><span class="live-muted">${fmtInt(p.games)}g</span></div>
                <div class="live-bar-track"><span style="width:${Math.round(wr || 0)}%;background:${winColor(wr)}"></span></div>
              </div>
            </td>
            <td class="col-num" style="color:${stColor};font-weight:700">${streak > 0 ? `+${streak}` : streak}</td>
          </tr>`;
        })
        .join("");
    } catch (err) {
      document.getElementById("leaderboardBody").innerHTML = `<tr><td colspan="7" class="live-empty">Failed to load leaderboard (${esc(err.message)}).</td></tr>`;
    }
  }

  async function runPlayerSearch(query) {
    const box = document.getElementById("playerSearchResults");
    const q = (query || "").trim();
    if (!q) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    box.innerHTML = `<div class="live-muted">Searching "${esc(q)}"…</div>`;
    try {
      const data = await getJson(`/api/live/players/search?q=${encodeURIComponent(q)}`);
      const list = data.profiles || [];
      if (!list.length) {
        box.innerHTML = `<div class="live-muted">No players found for "${esc(q)}".</div>`;
        return;
      }
      box.innerHTML =
        `<div class="live-box-head">Search results (${list.length})</div>` +
        `<div class="live-waiting-list">` +
        list
          .slice(0, 20)
          .map(
            (p) =>
              `<button type="button" class="live-wait-chip" data-open-profile="${esc(p.profileId)}">${p.country ? `<span class="live-flag">${esc(p.country)}</span>` : ""}<strong>${esc(p.name)}</strong>${p.games ? `<span class="live-p-elo">${fmtInt(p.games)}g</span>` : ""}</button>`
          )
          .join("") +
        `</div>`;
    } catch (err) {
      box.innerHTML = `<div class="live-muted">Search failed: ${esc(err.message)}</div>`;
    }
  }

  function renderEloChart(bundle) {
    const holder = document.getElementById("eloChartContainer");
    if (!holder) return;
    const histMap = bundle.ratingHistory || {};
    const ladderKeys = Object.keys(histMap);
    if (!ladderKeys.length) {
      holder.innerHTML = `<div class="live-muted">No rating history available yet.</div>`;
      return;
    }
    if (!state.chartLadder || !histMap[state.chartLadder]) {
      state.chartLadder = histMap.rm_1v1 ? "rm_1v1" : ladderKeys[0];
    }
    const series = histMap[state.chartLadder];
    let pts = series.points || [];
    const now = Date.now();
    if (state.chartWindow === "90d") {
      const cut = now - 90 * 86400 * 1000;
      const sliced = pts.filter((p) => Date.parse(p.date) >= cut);
      if (sliced.length >= 2) pts = sliced;
    } else if (state.chartWindow === "1y") {
      const cut = now - 365 * 86400 * 1000;
      const sliced = pts.filter((p) => Date.parse(p.date) >= cut);
      if (sliced.length >= 2) pts = sliced;
    }
    if (pts.length > 260) {
      const step = Math.ceil(pts.length / 260);
      pts = pts.filter((_, i) => i % step === 0 || i === pts.length - 1);
    }

    const ladderBtns = ladderKeys
      .slice(0, 6)
      .map(
        (k) =>
          `<button type="button" class="live-seg-btn ${k === state.chartLadder ? "active" : ""}" data-chart-lb="${esc(k)}">${esc(histMap[k].leaderboardName)}</button>`
      )
      .join("");
    const winBtns = [
      ["90d", "3M"],
      ["1y", "1Y"],
      ["all", "All"],
    ]
      .map(
        ([k, lbl]) =>
          `<button type="button" class="live-seg-btn ${k === state.chartWindow ? "active" : ""}" data-chart-win="${k}">${lbl}</button>`
      )
      .join("");

    const W = 900;
    const H = 220;
    const pad = { l: 48, r: 16, t: 16, b: 26 };
    const ratings = pts.map((p) => p.rating);
    const minR = Math.floor((Math.min(...ratings) - 25) / 25) * 25;
    const maxR = Math.ceil((Math.max(...ratings) + 25) / 25) * 25;
    const spanR = Math.max(50, maxR - minR);
    const xOf = (i) => pad.l + (pts.length <= 1 ? 0 : (i / (pts.length - 1)) * (W - pad.l - pad.r));
    const yOf = (val) => pad.t + (1 - (val - minR) / spanR) * (H - pad.t - pad.b);

    const linePath = pts.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(i).toFixed(1)},${yOf(p.rating).toFixed(1)}`).join(" ");
    const areaPath =
      linePath +
      ` L${xOf(pts.length - 1).toFixed(1)},${(H - pad.b).toFixed(1)} L${xOf(0).toFixed(1)},${(H - pad.b).toFixed(1)} Z`;

    const gridLines = [0, 0.25, 0.5, 0.75, 1]
      .map((f) => {
        const val = Math.round(minR + spanR * f);
        const y = yOf(val).toFixed(1);
        return `<line x1="${pad.l}" y1="${y}" x2="${W - pad.r}" y2="${y}" stroke="rgba(255,255,255,0.06)" />
                <text x="${pad.l - 8}" y="${Number(y) + 4}" text-anchor="end" fill="#8E95A6" font-size="11">${val}</text>`;
      })
      .join("");

    const peakVal = Math.max(...ratings);
    const peakIdx = ratings.indexOf(peakVal);
    const peakX = xOf(peakIdx).toFixed(1);
    const peakY = yOf(peakVal).toFixed(1);
    const peakLabelX = Math.min(W - pad.r - 44, Math.max(pad.l + 44, Number(peakX))).toFixed(1);

    const dateStart = pts[0]?.date ? pts[0].date.slice(0, 10) : "";
    const dateMid = pts[Math.floor(pts.length / 2)]?.date ? pts[Math.floor(pts.length / 2)].date.slice(0, 10) : "";
    const dateEnd = pts[pts.length - 1]?.date ? pts[pts.length - 1].date.slice(0, 10) : "";

    holder.innerHTML = `
      <div class="live-chart-head">
        <div class="live-seg">${ladderBtns}</div>
        <div class="live-seg">${winBtns}</div>
      </div>
      <svg class="live-chart-svg" id="eloChartSvg" viewBox="0 0 ${W} ${H}">
        <defs>
          <linearGradient id="eloAreaGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stop-color="#E7C067" stop-opacity="0.28"/>
            <stop offset="100%" stop-color="#E7C067" stop-opacity="0.0"/>
          </linearGradient>
        </defs>
        ${gridLines}
        <path d="${areaPath}" fill="url(#eloAreaGrad)" />
        <path d="${linePath}" fill="none" stroke="#E7C067" stroke-width="2" />
        <circle cx="${peakX}" cy="${peakY}" r="3.5" fill="#4ADE80" stroke="#0F1119" stroke-width="1" />
        <text x="${peakLabelX}" y="${Math.max(12, Number(peakY) - 8)}" text-anchor="middle" fill="#4ADE80" font-size="11" font-weight="700">Peak ${peakVal}</text>
        <text x="${pad.l}" y="${H - 6}" fill="#8E95A6" font-size="11">${dateStart}</text>
        <text x="${W / 2}" y="${H - 6}" text-anchor="middle" fill="#8E95A6" font-size="11">${dateMid}</text>
        <text x="${W - pad.r}" y="${H - 6}" text-anchor="end" fill="#8E95A6" font-size="11">${dateEnd}</text>
        <line id="eloHoverLine" x1="0" y1="${pad.t}" x2="0" y2="${H - pad.b}" stroke="rgba(255,223,145,0.45)" stroke-dasharray="3 3" visibility="hidden" />
        <circle id="eloHoverDot" cx="0" cy="0" r="4" fill="#FFDF91" stroke="#0F1119" stroke-width="1.5" visibility="hidden" />
      </svg>
      <div class="live-chart-tip" id="eloChartTip" hidden></div>
    `;

    // Interactive hover tooltip
    const svg = document.getElementById("eloChartSvg");
    const tip = document.getElementById("eloChartTip");
    const hline = document.getElementById("eloHoverLine");
    const hdot = document.getElementById("eloHoverDot");
    svg.addEventListener("mousemove", (ev) => {
      const rect = svg.getBoundingClientRect();
      const relX = ((ev.clientX - rect.left) / rect.width) * W;
      const frac = Math.max(0, Math.min(1, (relX - pad.l) / (W - pad.l - pad.r)));
      const idx = Math.round(frac * (pts.length - 1));
      const p = pts[idx];
      if (!p) return;
      const cx = xOf(idx);
      const cy = yOf(p.rating);
      hline.setAttribute("x1", cx);
      hline.setAttribute("x2", cx);
      hline.setAttribute("visibility", "visible");
      hdot.setAttribute("cx", cx);
      hdot.setAttribute("cy", cy);
      hdot.setAttribute("visibility", "visible");
      const diffTxt = typeof p.diff === "number" ? ` (${p.diff >= 0 ? "+" : ""}${p.diff})` : "";
      tip.innerHTML = `<strong>${p.rating}</strong>${diffTxt}<br/><span class="live-muted">${(p.date || "").slice(0, 10)}</span>`;
      tip.hidden = false;
      const px = ev.clientX - holder.getBoundingClientRect().left;
      tip.style.left = `${Math.min(holder.clientWidth - 110, Math.max(12, px + 12))}px`;
      tip.style.top = `46px`;
    });
    svg.addEventListener("mouseleave", () => {
      hline.setAttribute("visibility", "hidden");
      hdot.setAttribute("visibility", "hidden");
      tip.hidden = true;
    });
  }

  function renderFavoriteCivsList(bundle) {
    const box = document.getElementById("favCivsList");
    if (!box) return;
    let civs = [];
    if (state.civScope === "career_rm1v1") {
      civs = bundle.careerStats?.rm_1v1?.civ || [];
    } else if (state.civScope === "career_rmteam") {
      civs = bundle.careerStats?.rm_team?.civ || [];
    } else {
      civs = bundle.recent90d?.favoriteCivs || [];
    }
    if (!civs.length) {
      box.innerHTML = `<div class="live-muted">No civilization games recorded for this scope.</div>`;
      return;
    }
    const maxG = Math.max(...civs.map((c) => c.games || 0), 1);
    box.innerHTML = civs
      .slice(0, 12)
      .map((c) => {
        const nameHtml = c.civSlug
          ? `<a class="live-civ-link" href="/civilizations/${esc(c.civSlug)}">${civImg(c.civImageUrl, c.civName)}<span>${esc(c.civName)}</span></a>`
          : `<span class="live-civ-link">${civImg(c.civImageUrl, c.civName)}<span>${esc(c.civName)}</span></span>`;
        return `<div class="live-mini-row">
          ${nameHtml}
          <span><strong>${fmtInt(c.games)}</strong>g · <span style="color:${winColor(c.winRate)}">${fmtPct(c.winRate)}</span></span>
          <div class="live-mini-bar"><span style="width:${Math.round((c.games / maxG) * 100)}%"></span></div>
        </div>`;
      })
      .join("");
  }

  function renderPlayerDetail(bundle) {
    state.playerData = bundle;
    document.getElementById("playerDirectory").hidden = true;
    document.getElementById("playerSearchResults").hidden = true;
    const container = document.getElementById("playerDetail");
    container.hidden = false;

    const p = bundle.profile;
    const recent = bundle.recent90d;
    const rsum = recent.summary;
    const socials = [
      p.socialTwitchChannelUrl ? `<a class="live-btn live-btn-sm" href="${esc(p.socialTwitchChannelUrl)}" target="_blank" rel="noopener">Twitch</a>` : "",
      p.socialYoutubeChannelUrl ? `<a class="live-btn live-btn-sm" href="${esc(p.socialYoutubeChannelUrl)}" target="_blank" rel="noopener">YouTube</a>` : "",
      p.socialLiquipedia ? `<a class="live-btn live-btn-sm" href="https://liquipedia.net/ageofempires/${encodeURIComponent(p.socialLiquipedia)}" target="_blank" rel="noopener">Liquipedia</a>` : "",
      `<button type="button" class="live-btn live-btn-sm" id="backToDirectory">← Leaderboard</button>`,
    ].join("");

    const laddersHtml = (bundle.leaderboards || [])
      .slice(0, 4)
      .map(
        (lb) => `<div class="live-ladder-cell">
          <div class="live-ladder-lbl">${esc(lb.leaderboardName)}</div>
          <div class="live-ladder-elo">${fmtInt(lb.rating)}</div>
          <div class="live-ladder-meta"><span>Peak ${fmtInt(lb.maxRating)}</span><span>${lb.rank ? `#${fmtInt(lb.rank)}` : "Unranked"}</span></div>
          <div class="live-ladder-meta"><span>${fmtInt(lb.wins)}W – ${fmtInt(lb.losses)}L</span><span style="color:${winColor(lb.winRate)}">${fmtPct(lb.winRate)}</span></div>
        </div>`
      )
      .join("");

    const maxMapG = Math.max(...(recent.favoriteMaps || []).map((m) => m.games || 0), 1);
    const favMapsHtml = (recent.favoriteMaps || [])
      .slice(0, 8)
      .map(
        (m) => `<div class="live-mini-row">
          <span class="live-civ-link">${mapThumb(m.mapImageUrl, m.mapName)}<span>${esc(m.mapName)}</span></span>
          <span><strong>${m.games}</strong>g · <span style="color:${winColor(m.winRate)}">${fmtPct(m.winRate)}</span></span>
          <div class="live-mini-bar is-teal"><span style="width:${Math.round((m.games / maxMapG) * 100)}%"></span></div>
        </div>`
      )
      .join("");

    const peersHtml = [...(recent.topOpponents || []).slice(0, 5)]
      .map(
        (pr) => `<div class="live-mini-row">
          <button type="button" class="live-prow-btn" data-open-profile="${esc(pr.profileId)}">${pr.country ? `<span class="live-flag">${esc(pr.country)}</span> ` : ""}${esc(pr.name)}</button>
          <span>${pr.wins}–${pr.losses} <span class="live-muted">(${pr.games}g)</span></span>
        </div>`
      )
      .join("");

    const formHtml = (rsum.form || [])
      .map((ch) => `<span class="live-form-sq ${ch === "W" ? "is-w" : "is-l"}">${ch}</span>`)
      .join("");

    const maxWk = Math.max(...(rsum.weeklyActivity || []).map((w) => w.games || 0), 1);
    const sparkHtml = (rsum.weeklyActivity || [])
      .map(
        (w) =>
          `<span class="live-spark-bar" style="height:${Math.max(3, Math.round((w.games / maxWk) * 28))}px" title="${w.weekStart}: ${w.games} games (${w.wins}W-${w.losses}L)"></span>`
      )
      .join("");

    const matchesRows = (recent.matches || [])
      .slice(0, 80)
      .map((m) => {
        const resTag =
          m.won === true
            ? `<span class="live-mode-tag is-win">WIN</span>`
            : m.won === false
              ? `<span class="live-mode-tag is-loss">LOSS</span>`
              : `<span class="live-mode-tag">—</span>`;
        const diff =
          typeof m.myRatingDiff === "number"
            ? `<span style="color:${m.myRatingDiff >= 0 ? "var(--strong)" : "var(--weak)"};font-weight:700">${m.myRatingDiff >= 0 ? "+" : ""}${m.myRatingDiff}</span>`
            : "";
        const teamsHtml =
          m.teams.length === 2
            ? `<div class="live-matchup">
                <div class="live-team is-left">${m.teams[0].map((pl) => renderPlayerInline(pl, true)).join("")}</div>
                <span class="live-vs-sep">vs</span>
                <div class="live-team is-right">${m.teams[1].map((pl) => renderPlayerInline(pl, false)).join("")}</div>
              </div>`
            : `<div class="live-team is-right">${m.teams.flat().map((pl) => renderPlayerInline(pl, false)).join("")}</div>`;
        const adv = m.advisorUrl ? `<a class="live-btn live-btn-sm" href="${esc(m.advisorUrl)}">Advisor</a>` : "";
        return `<tr>
          <td class="col-elo">
            <div>${resTag} ${diff}</div>
            <span class="live-mode-tag is-ranked">${esc(m.leaderboardName)}</span>
          </td>
          <td class="col-map">
            <div class="live-map-cell">
              ${mapThumb(m.mapImageUrl, m.mapName)}
              <div style="min-width:0">
                <span class="live-map-name">${esc(m.mapName)}</span>
                <span class="live-map-sub">${fmtDur(m.durationSec)} · ${fmtAgo(m.started)}</span>
              </div>
            </div>
          </td>
          <td>${teamsHtml}</td>
          <td class="col-actions">
            <div class="live-actions-stack">
              ${adv}
              <button type="button" class="live-btn live-btn-sm" data-replay-check="${esc(m.replayCheckUrl)}" data-replay-dl="${esc(m.replayDownloadUrl)}">Replay</button>
            </div>
          </td>
        </tr>`;
      })
      .join("");

    const initials = (p.name || "?")
      .replace(/[^A-Za-z0-9 ]+/g, " ")
      .trim()
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0]?.toUpperCase() || "")
      .join("") || "?";

    container.innerHTML = `
      <div class="live-prof-head">
        <div class="live-prof-id">
          ${p.avatarUrl ? `<img class="live-prof-avatar" src="${esc(p.avatarUrl)}" alt="${esc(p.name)}" width="60" height="60" />` : `<div class="live-prof-avatar" aria-hidden="true">${esc(initials)}</div>`}
          <div>
            <h2 class="live-prof-name">${p.clan ? `<span style="color:var(--text-dim)">[${esc(p.clan)}]</span> ` : ""}${esc(p.name)}</h2>
            <div class="live-prof-sub">
              ${p.countryName ? `<span><span class="live-flag">${esc(p.country)}</span> ${esc(p.countryName)}</span>` : ""}
              <span>· Profile #${esc(p.profileId)}</span>
              ${p.games ? `<span>· ${fmtInt(p.games)} total games</span>` : ""}
              ${p.verified ? `<span style="color:var(--gold)">· Verified Pro</span>` : ""}
            </div>
          </div>
        </div>
        <div class="live-prof-socials">${socials}</div>
      </div>

      <div class="live-ladders-strip">${laddersHtml || `<div class="live-muted">No active ranked ladders.</div>`}</div>

      <div class="live-chart-box" id="eloChartContainer"></div>

      <div class="live-grid-2col" style="margin-bottom:16px">
        <div class="live-box">
          <div class="live-chart-head" style="margin-bottom:8px">
            <h3 class="live-box-head" style="margin:0;border:0;padding:0">Favorite Civilizations</h3>
            <div class="live-seg">
              <button type="button" class="live-seg-btn ${state.civScope === "90d" ? "active" : ""}" data-civ-scope="90d">90 Days</button>
              <button type="button" class="live-seg-btn ${state.civScope === "career_rm1v1" ? "active" : ""}" data-civ-scope="career_rm1v1">Career 1v1</button>
              <button type="button" class="live-seg-btn ${state.civScope === "career_rmteam" ? "active" : ""}" data-civ-scope="career_rmteam">Career Team</button>
            </div>
          </div>
          <div id="favCivsList" class="live-mini-list"></div>
        </div>
        <div class="live-side-col">
          <div class="live-box">
            <h3 class="live-box-head">Favorite Maps (${recent.olderFallback ? "Recent" : "90d"})</h3>
            <div class="live-mini-list">${favMapsHtml || `<div class="live-muted">No maps recorded.</div>`}</div>
          </div>
          <div class="live-box">
            <h3 class="live-box-head">Frequent Opponents</h3>
            <div class="live-mini-list">${peersHtml || `<div class="live-muted">No repeat opponents in window.</div>`}</div>
          </div>
        </div>
      </div>

      <div class="live-90d-ribbon">
        <div><strong>${recent.olderFallback ? "Recent Matches (older than 90d)" : "Last 3 Months"}:</strong> ${fmtInt(rsum.games)} games · ${rsum.wins}W – ${rsum.losses}L · <span style="color:${winColor(rsum.winRate)};font-weight:700">${fmtPct(rsum.winRate)}</span> · ${rsum.distinctCivs} civs played</div>
        <div style="display:flex;align-items:center;gap:14px;flex-wrap:wrap">
          <div class="live-form-strip" title="Last 15 matches">${formHtml}</div>
          <div class="live-spark-bars" title="Weekly match volume (13 weeks)">${sparkHtml}</div>
        </div>
      </div>
      <div class="live-table-wrap" style="border-top-left-radius:0;border-top-right-radius:0">
        <table class="live-table">
          <thead>
            <tr>
              <th class="col-elo">Result</th>
              <th class="col-map">Map &amp; Time</th>
              <th>Teams &amp; Civs</th>
              <th class="col-actions">Links / Replay</th>
            </tr>
          </thead>
          <tbody>${matchesRows || `<tr><td colspan="4" class="live-empty">No matches recorded.</td></tr>`}</tbody>
        </table>
      </div>
    `;

    renderEloChart(bundle);
    renderFavoriteCivsList(bundle);
  }

  async function openPlayer(profileId, opts = {}) {
    const pid = Number(profileId);
    if (!Number.isFinite(pid) || pid <= 0) return;
    state.profileId = pid;
    state.chartLadder = null;
    switchTab("players", { skipUrl: true, skipProfileLoad: true });
    if (!opts.skipUrl) updateUrl({ tab: "players", profile: pid });

    document.getElementById("playerDirectory").hidden = true;
    document.getElementById("playerSearchResults").hidden = true;
    const container = document.getElementById("playerDetail");
    container.hidden = false;
    container.innerHTML = `<div class="live-box" style="padding:28px;text-align:center"><span class="live-muted">Loading player profile #${pid} &amp; 3-month match history…</span></div>`;

    try {
      const bundle = await getJson(`/api/live/players/${pid}?days=90`);
      renderPlayerDetail(bundle);
    } catch (err) {
      container.innerHTML = `<div class="live-box"><p class="live-muted">Unable to load profile #${pid}: ${esc(err.message)}</p><button type="button" class="live-btn" id="backToDirectory">← Back to Leaderboard</button></div>`;
    }
  }

  // ---- TAB 4: META PULSE (7D) ----
  function renderMeta() {
    const data = state.metaData;
    if (!data) return;
    const b = data.brackets?.[state.bracket] || data.brackets?.all;
    if (!b) return;
    const filter = (document.getElementById("metaCivSearch").value || "").trim().toLowerCase();
    const civs = (b.civs || []).filter((c) => !filter || c.civName.toLowerCase().includes(filter));
    const topPick = (b.civs || [])[0];
    const bestWin = [...(b.civs || [])].filter((c) => c.picks >= 5).sort((a, x) => (x.winRate || 0) - (a.winRate || 0))[0];
    const topMap = (b.maps || [])[0];

    document.getElementById("metaSummaryStrip").innerHTML = `
      <div class="live-meta-stat">
        <div class="live-meta-stat-lbl">Civs Played (7d)</div>
        <div class="live-meta-stat-val">${b.distinctCivsPlayed} / ${b.rosterSize || 56}</div>
        <div class="live-meta-stat-sub">${data.liveSummary?.distinctLiveCivs || 0} active right now</div>
      </div>
      <div class="live-meta-stat">
        <div class="live-meta-stat-lbl">Ranked Matches Sampled</div>
        <div class="live-meta-stat-val">${fmtInt(b.matchesSampled)}</div>
        <div class="live-meta-stat-sub">${fmtInt(b.picksSampled)} civ picks across ${data.sampledPlayers || 0} players</div>
      </div>
      <div class="live-meta-stat">
        <div class="live-meta-stat-lbl">Most Popular Civ</div>
        <div class="live-meta-stat-val">${topPick ? esc(topPick.civName) : "—"}</div>
        <div class="live-meta-stat-sub">${topPick ? `${fmtPct(topPick.pickRate)} pick · ${fmtPct(topPick.winRate)} win` : ""}</div>
      </div>
      <div class="live-meta-stat">
        <div class="live-meta-stat-lbl">Highest Win Rate</div>
        <div class="live-meta-stat-val">${bestWin ? esc(bestWin.civName) : "—"}</div>
        <div class="live-meta-stat-sub">${bestWin ? `${fmtPct(bestWin.winRate)} (${bestWin.picks} picks)` : "Not enough sample"}</div>
      </div>
      <div class="live-meta-stat">
        <div class="live-meta-stat-lbl">Most Played Map</div>
        <div class="live-meta-stat-val">${topMap ? esc(topMap.mapName) : "—"}</div>
        <div class="live-meta-stat-sub">${topMap ? `${fmtPct(topMap.sharePct)} share · avg ${topMap.avgDurationMin || "—"}m` : ""}</div>
      </div>
    `;

    document.getElementById("metaSampleNote").textContent = `Stratified 4-tier ranked sample · refreshed ${fmtAgo(data.generatedAt)}`;

    const maxPick = Math.max(...(b.civs || []).map((c) => c.pickRate || 0), 1);
    document.getElementById("metaCivsBody").innerHTML = civs.length
      ? civs
          .map((c, idx) => {
            const nameHtml = c.civSlug
              ? `<a class="live-civ-link" href="/civilizations/${esc(c.civSlug)}">${civImg(c.civImageUrl, c.civName)}<span>${esc(c.civName)}</span></a>`
              : `<span class="live-civ-link">${civImg(c.civImageUrl, c.civName)}<span>${esc(c.civName)}</span></span>`;
            return `<tr>
              <td class="col-rank">${idx + 1}</td>
              <td>${nameHtml}</td>
              <td class="col-bar">
                <div class="live-bar-cell">
                  <div class="live-bar-top"><strong>${fmtPct(c.pickRate)}</strong></div>
                  <div class="live-bar-track"><span style="width:${Math.round(((c.pickRate || 0) / maxPick) * 100)}%;background:var(--gold)"></span></div>
                </div>
              </td>
              <td class="col-bar">
                <div class="live-bar-cell">
                  <div class="live-bar-top"><span style="color:${winColor(c.winRate)};font-weight:700">${fmtPct(c.winRate)}</span><span class="live-muted">${c.wins}W–${c.losses}L</span></div>
                  <div class="live-bar-track"><span style="width:${Math.round(c.winRate || 0)}%;background:${winColor(c.winRate)}"></span></div>
                </div>
              </td>
              <td class="col-num">${fmtInt(c.picks)}</td>
              <td class="col-num">${c.liveNow ? `<strong style="color:var(--strong)">${c.liveNow}</strong>` : `<span class="live-muted">0</span>`}</td>
            </tr>`;
          })
          .join("")
      : `<tr><td colspan="6" class="live-empty">No civilizations match filter in this bracket.</td></tr>`;

    const maxMap = Math.max(...(b.maps || []).map((m) => m.sharePct || 0), 1);
    document.getElementById("metaMapsBody").innerHTML = (b.maps || [])
      .slice(0, 12)
      .map(
        (m) => `<div class="live-mini-row">
          <span class="live-civ-link">${mapThumb(m.mapImageUrl, m.mapName)}<span>${esc(m.mapName)}</span></span>
          <span><strong>${fmtPct(m.sharePct)}</strong> <span class="live-muted">(${m.matches})</span></span>
          <div class="live-mini-bar is-teal"><span style="width:${Math.round(((m.sharePct || 0) / maxMap) * 100)}%"></span></div>
          <span class="live-muted" style="grid-column:1/-1;font-size:0.7rem">Avg ${m.avgDurationMin || "—"}m${m.topCivName ? ` · Most seen: ${esc(m.topCivName)}` : ""}${m.liveNow ? ` · ${m.liveNow} live` : ""}</span>
        </div>`
      )
      .join("");

    const reg = data.liveSummary?.byRegion || [];
    const maxReg = Math.max(...reg.map((r) => r.count || 0), 1);
    document.getElementById("metaLiveBreak").innerHTML = reg.length
      ? reg
          .map(
            (r) => `<div class="live-mini-row">
              <span>${esc(r.region)}</span>
              <span><strong>${fmtInt(r.count)}</strong> matches</span>
              <div class="live-mini-bar"><span style="width:${Math.round((r.count / maxReg) * 100)}%"></span></div>
            </div>`
          )
          .join("")
      : `<div class="live-muted">No active region data.</div>`;
  }

  async function loadMeta(force = false) {
    const status = document.getElementById("metaStatus");
    status.textContent = "Computing 7-day meta sample…";
    try {
      const data = await getJson(`/api/live/meta${force ? "?refresh=1" : ""}`);
      state.metaData = data;
      document.getElementById("kpiCivs7d").textContent = `${data.distinctCivsPlayed} / ${data.rosterSize || 56}`;
      status.classList.add("is-live");
      status.textContent = `${fmtInt(data.matchesSampled)} ranked games · cached ${data.cache?.ageSec || 0}s ago`;
      renderMeta();
    } catch (err) {
      status.classList.remove("is-live");
      status.textContent = `Error: ${err.message}`;
      document.getElementById("metaCivsBody").innerHTML = `<tr><td colspan="6" class="live-empty">Failed to load weekly meta (${esc(err.message)}).</td></tr>`;
    }
  }

  // ---- TAB 1: FRIENDLY OPEN LOBBIES (LIVE ROOMS ONLY, VISUAL TILES) ----
  const FRIENDLY_REGION = {
    eastus: "US East",
    westus: "US West",
    westus2: "US West",
    westus3: "US West",
    westeurope: "Europe",
    northeurope: "Europe",
    ukwest: "UK",
    brazilsouth: "Brazil",
    southeastasia: "SE Asia",
    eastasia: "East Asia",
    koreacentral: "Korea",
    japaneast: "Japan",
    australiaeast: "Australia",
    australiasoutheast: "Australia",
    centralindia: "India",
    india: "India",
    southafricanorth: "South Africa",
  };

  function friendlySkillLabel(tier) {
    const k = tier?.key || "";
    if (k === "top100") return "Pro · Top 100";
    if (k === "top500") return "Pro · Top 500";
    if (k === "top1k") return "High · Top 1K";
    if (k === "top5k") return "Strong · Top 5K";
    if (k === "top10k") return "Mid · Top 10K";
    if (k === "top25k") return "Casual · Top 25K";
    if (k === "beginner") return "Beginner";
    if (k === "casual") return "Casual";
    return tier?.label || "";
  }

  function rankTierClass(tier) {
    const k = tier?.key || "";
    if (k === "top100" || k === "top500") return "is-tier-gold";
    if (k === "top1k") return "is-tier-amber";
    if (k === "top5k" || k === "top10k" || k === "top25k") return "is-tier-teal";
    if (k === "beginner") return "is-beginner";
    return "is-tier-casual";
  }

  function monogramFor(title) {
    const words = String(title || "?")
      .replace(/[^A-Za-z0-9 ]+/g, " ")
      .trim()
      .split(/\s+/)
      .filter(Boolean);
    if (!words.length) return "??";
    if (words.length === 1) return words[0].slice(0, 2).toUpperCase();
    return (words[0][0] + words[1][0]).toUpperCase();
  }

  function renderTilePopover(lb) {
    const players = lb.players || [];
    const rows = players
      .map((p) => {
        const star = p.isHost ? `<span class="lt-host-star" title="Host">★</span>` : `<span class="lt-host-spacer"></span>`;
        const flag = p.country ? `<span class="live-flag">${esc(p.country)}</span>` : "";
        const elo = p.rating ? `<span class="lt-pop-elo">${fmtInt(p.rating)}</span>` : `<span class="lt-pop-elo is-dim">—</span>`;
        const rk = p.rank ? `<span class="lt-pop-rk">#${fmtInt(p.rank)}</span>` : "";
        return `<div class="lt-pop-row">${star}${flag}<span class="lt-pop-name">${esc(p.name)}</span>${elo}${rk}</div>`;
      })
      .join("");
    const aiRow =
      lb.aiCount > 0 ? `<div class="lt-pop-ai">+ ${lb.aiCount} AI opponent${lb.aiCount === 1 ? "" : "s"}</div>` : "";
    return `<div class="lobby-tile-popover" role="tooltip">
      <div class="lt-pop-head">
        <span>Waiting (${players.length})</span>
        <span class="lt-pop-sub">Elo · Rank</span>
      </div>
      ${rows || `<div class="live-muted" style="font-size:0.72rem">Waiting for players…</div>`}
      ${aiRow}
      <div class="lt-pop-cta">Click to join in AoE2:DE →</div>
    </div>`;
  }

  function renderLobbyTile(lb, opts = {}) {
    const pct = Math.min(100, Math.round((lb.filledSlots / Math.max(1, lb.totalSlots)) * 100));
    const left = Number(lb.openSlots || 0);
    const isHot = left <= 2;
    const spotWord = left === 1 ? "1 spot left" : `${left} spots left`;
    const tier = lb.lobbyRankTier;
    const skillLabel = friendlySkillLabel(tier);
    const tierPill = skillLabel
      ? `<span class="lt-badge ${rankTierClass(tier)}">${esc(skillLabel)}</span>`
      : "";
    const aiPill = lb.isVsAi ? `<span class="lt-badge is-ai">vs AI</span>` : "";
    const region = FRIENDLY_REGION[(lb.server || "").toLowerCase()] || lb.serverLabel || "Global";
    const avgTxt = lb.averageRating ? `~<strong>${fmtInt(lb.averageRating)}</strong> Elo` : `<strong>Unranked</strong>`;
    const hostTxt = lb.hostRating ? `Host <strong>${fmtInt(lb.hostRating)}</strong>` : "";
    const subLine = opts.showMap
      ? `<div class="lt-map-tag">${esc(lb.mapTitle || lb.mapName)}</div>`
      : "";

    return `<a class="lobby-tile ${isHot ? "is-hot" : ""}" href="${esc(lb.joinUrl)}" aria-label="Join ${esc(lb.name)} (${lb.filledSlots}/${lb.totalSlots})" data-lobby-tile="1" data-match-id="${esc(lb.matchId || "")}" data-map-slug="${esc(lb.catalogSlug || "")}" data-lobby-kind="${esc(lb.kind || "")}" data-is-vs-ai="${lb.isVsAi ? "1" : "0"}" data-is-noob="${lb.isNoobFriendly ? "1" : "0"}" data-open-slots="${esc(lb.openSlots ?? 0)}" data-filled-slots="${esc(lb.filledSlots ?? 0)}" data-total-slots="${esc(lb.totalSlots ?? 0)}">
      <div class="lt-top">
        <div class="lt-slots">
          <span class="lt-slots-num">${lb.filledSlots}/${lb.totalSlots}</span>
          <span class="lt-left ${isHot ? "is-hot" : ""}">${esc(spotWord)}</span>
        </div>
        <div class="lt-badges">${aiPill}${tierPill}</div>
      </div>
      <div class="lt-bar"><span class="${isHot ? "is-hot" : ""}" style="width:${pct}%"></span></div>
      <div class="lt-title" title="${esc(lb.name)}">${esc(lb.name)}</div>
      ${subLine}
      <div class="lt-foot">
        <span class="lt-elo-pair">${avgTxt}${hostTxt ? ` · ${hostTxt}` : ""}</span>
        <span class="lt-srv">${esc(region)}</span>
      </div>
      ${renderTilePopover(lb)}
    </a>`;
  }

  function renderActiveMapSection(c) {
    const imgHtml = c.mapImageUrl
      ? `<img src="${esc(c.mapImageUrl)}" alt="${esc(c.title)}" loading="lazy" />`
      : `<span class="lt-mono">${esc(monogramFor(c.title))}</span>`;
    const modsBtn = c.modsUrl
      ? `<a class="live-btn live-btn-sm" href="${esc(c.modsUrl)}" target="_blank" rel="noopener">Mods ↗</a>`
      : "";
    const rulesBtn = c.guide
      ? `<button type="button" class="live-btn live-btn-sm" data-open-rules="${esc(c.slug)}">Rules</button>`
      : "";
    const roomLabel = c.openLobbyCount === 1 ? "1 open" : `${c.openLobbyCount} open`;

    return `<section class="lobby-sec" id="cat-sec-${esc(c.slug)}" data-cat-slug="${esc(c.slug)}">
      <div class="lobby-sec-head">
        <div class="lobby-sec-id">
          <div class="live-cat-icon-wrap is-sm">${imgHtml}</div>
          <h3 class="lobby-sec-title">${esc(c.title)}</h3>
          <span class="lt-badge is-open">${roomLabel}</span>
        </div>
        <div class="lobby-sec-actions">${rulesBtn}${modsBtn}</div>
      </div>
      <div class="lobby-tile-grid">
        ${c.openLobbies.map((lb) => renderLobbyTile(lb)).join("")}
      </div>
    </section>`;
  }

  function updateCustomCounts(data) {
    const cnt = data?.counts || {};
    const set = (id, n) => {
      const el = document.getElementById(id);
      if (el) el.textContent = fmtInt(n || 0);
    };
    set("cntAllOpen", cnt.totalJoinableOpen || 0);
    set("cntScenario", cnt.scenarioOpen || 0);
    set("cntCustomMap", cnt.customMapOpen || 0);
    set("cntNoob", cnt.noobOpen || 0);
    set("cntStandard", cnt.standardOpen || 0);
  }

  function sortAlmostFull(a, b) {
    const aHot = a.openSlots === 1 ? 1 : 0;
    const bHot = b.openSlots === 1 ? 1 : 0;
    if (bHot !== aHot) return bHot - aHot;
    if ((b.fillRatio || 0) !== (a.fillRatio || 0)) return (b.fillRatio || 0) - (a.fillRatio || 0);
    return (b.filledSlots || 0) - (a.filledSlots || 0);
  }

  function renderCustomSplit() {
    const data = state.customData;
    const stripEl = document.getElementById("openMapStrip");
    const wrap = document.getElementById("customSectionsWrap");
    const aiBar = document.getElementById("noobAiFilter");

    document.querySelectorAll(".live-hub-tab[data-ckind]").forEach((b) => {
      const on = b.dataset.ckind === state.customKind;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    if (aiBar) aiBar.hidden = state.customKind !== "noob";
    if (!data) {
      wrap.innerHTML = `<div class="live-empty live-box">Finding open Age of Empires II lobbies right now…</div>`;
      return;
    }

    updateCustomCounts(data);
    setKpis(data);

    const q = (document.getElementById("customSearch").value || "").trim().toLowerCase();
    const statusEl = document.getElementById("customStatus");
    const hiddenPw = data.counts?.hiddenPasswordCount || 0;
    const pwNote = data.noPassword && hiddenPw > 0 ? ` · ${hiddenPw} private hidden` : "";

    // Special Noob Friendly view (+ vs AI / PvP toggle)
    if (state.customKind === "noob") {
      if (stripEl) stripEl.hidden = true;
      let list = [...(data.noobLobbies || [])];
      if (state.customVsAi === "only") list = list.filter((lb) => lb.isVsAi);
      else if (state.customVsAi === "exclude") list = list.filter((lb) => !lb.isVsAi);
      if (q) {
        list = list.filter(
          (lb) =>
            (lb.name || "").toLowerCase().includes(q) ||
            (lb.mapTitle || "").toLowerCase().includes(q) ||
            (lb.hostName || "").toLowerCase().includes(q)
        );
      }
      list.sort(sortAlmostFull);
      statusEl.classList.add("is-live");
      statusEl.textContent = `${list.length} open right now${pwNote}`;
      if (!list.length) {
        wrap.innerHTML = `<div class="live-empty live-box">No noob-friendly rooms are open right this second. Check <strong>All Open</strong> or hit Refresh in a minute.</div>`;
        return;
      }
      wrap.innerHTML = `<div class="lobby-tile-grid is-wide">${list.map((lb) => renderLobbyTile(lb, { showMap: true })).join("")}</div>`;
      return;
    }

    // Only keep maps/scenarios that actually have an open lobby right now!
    let activeCats = (data.categories || []).filter((c) => c.openLobbyCount > 0);
    if (state.customKind !== "all") {
      activeCats = activeCats.filter((c) => c.kind === state.customKind);
    }
    if (q) {
      activeCats = activeCats
        .map((c) => {
          const titleHit = c.title.toLowerCase().includes(q);
          const matching = (c.openLobbies || []).filter(
            (lb) =>
              titleHit ||
              (lb.name || "").toLowerCase().includes(q) ||
              (lb.hostName || "").toLowerCase().includes(q)
          );
          if (!matching.length) return null;
          return { ...c, openLobbies: matching, openLobbyCount: matching.length };
        })
        .filter(Boolean);
    }

    const totalOpen = activeCats.reduce((acc, c) => acc + (c.openLobbyCount || 0), 0);
    statusEl.classList.add("is-live");
    statusEl.textContent = `${totalOpen} open right now${pwNote}`;

    if (!activeCats.length) {
      if (stripEl) stripEl.hidden = true;
      const labelMap = {
        scenario: "custom scenario",
        custom_map: "custom map",
        standard: "standard map",
        all: "",
      };
      const lbl = labelMap[state.customKind] || "";
      wrap.innerHTML = `<div class="live-empty live-box">No ${lbl} lobbies are open right this second. Try <strong>All Open</strong> or hit Refresh in a minute.</div>`;
      return;
    }

    // Quick-jump chip strip (only maps with open rooms right now!)
    if (stripEl && activeCats.length > 1) {
      stripEl.hidden = false;
      stripEl.innerHTML = activeCats
        .map(
          (c) =>
            `<button type="button" class="lobby-qchip" data-jump-cat="${esc(c.slug)}">${esc(c.title)} <span>${c.openLobbyCount}</span></button>`
        )
        .join("");
    } else if (stripEl) {
      stripEl.hidden = true;
    }

    // On "All Open", group cleanly into readable bands (only non-empty bands shown)
    if (state.customKind === "all") {
      const bands = [
        ["scenario", "Custom Scenarios"],
        ["custom_map", "Custom Maps"],
        ["standard", "Standard Maps"],
      ];
      let html = "";
      for (const [kindKey, bandTitle] of bands) {
        const bandCats = activeCats.filter((c) => c.kind === kindKey);
        if (!bandCats.length) continue;
        const bandCount = bandCats.reduce((s, c) => s + c.openLobbyCount, 0);
        html += `<div class="lobby-band">
          <div class="lobby-band-head">
            <h2>${esc(bandTitle)}</h2>
            <span class="lt-meta-pill">${bandCount} open</span>
          </div>
          ${bandCats.map(renderActiveMapSection).join("")}
        </div>`;
      }
      wrap.innerHTML = html;
      return;
    }

    wrap.innerHTML = activeCats.map(renderActiveMapSection).join("");
  }

  function openCustomRulesModal(slug, opts = {}) {
    const data = state.customData;
    const modal = document.getElementById("customRulesModal");
    if (!modal || !data) return;
    const c = (data.categories || []).find((x) => x.slug === slug);
    if (!c || !c.guide) return;

    const g = c.guide;
    state.rulesCatSlug = slug;
    if (!opts.skipUrl) updateUrl({ tab: null, rules: slug, cat: null });

    const ts = g.typicalSettings || {};
    const rulesHtml = (g.rulesAndEtiquette || []).map((r) => `<li>${esc(r)}</li>`).join("");
    const phasesHtml = Object.entries(g.howItPlaysOut || {})
      .map(([k, v]) => `<div class="live-phase-item"><span class="live-phase-lbl">${esc(k)}</span>${esc(v)}</div>`)
      .join("");
    const civsHtml = (g.recommendedCivs || [])
      .map((rc) => `<div class="live-rec-civ-row"><a href="/civilizations/${esc(rc.civSlug)}">${esc(rc.civ)}</a><span class="live-muted">${esc(rc.note)}</span></div>`)
      .join("");

    modal.innerHTML = `<div class="live-modal-card" role="document">
      <div class="live-modal-head">
        <div class="live-prof-id">
          <div class="live-cat-icon-wrap" style="width:44px;height:44px">
            ${c.mapImageUrl ? `<img src="${esc(c.mapImageUrl)}" alt="${esc(c.title)}" />` : `<span class="lt-mono">${esc(monogramFor(c.title))}</span>`}
          </div>
          <div>
            <h2 id="customRulesTitle" class="live-modal-title">${esc(c.title)}</h2>
            <div class="live-cat-tags" style="margin-top:4px">
              <span class="live-mode-tag is-ranked">${esc(c.kindLabel)}</span>
              ${c.openLobbyCount ? `<span class="lt-badge is-open">${c.openLobbyCount} open</span>` : ""}
              ${c.modsUrl ? `<a class="live-btn live-btn-sm" href="${esc(c.modsUrl)}" target="_blank" rel="noopener">Mods Page ↗</a>` : ""}
            </div>
          </div>
        </div>
        <button type="button" class="live-btn live-btn-sm" id="closeCustomRulesModal" aria-label="Close rules">Close ✕</button>
      </div>
      <div class="live-modal-body">
        <p class="live-cat-desc" style="font-size:0.86rem;margin-bottom:12px">${esc(g.whatItIs)}</p>
        <div class="live-guide-grid" style="margin-bottom:12px">
          <div>
            <h3 class="live-box-head">How to Play &amp; Rules</h3>
            <ul class="live-guide-rules">${rulesHtml}</ul>
          </div>
          <div>
            <h3 class="live-box-head">Game Flow</h3>
            <div class="live-phase-list" style="margin-top:0">${phasesHtml}</div>
          </div>
        </div>
        <div class="live-cat-settings" style="margin-bottom:12px">
          <span><strong>Players:</strong> ${esc(ts.players || "Varies")}</span>
          <span><strong>Pop:</strong> ${esc(ts.popCap || "200")}</span>
          <span><strong>Mods:</strong> ${esc(ts.mods || "None")}</span>
        </div>
        ${civsHtml ? `<h3 class="live-box-head">Popular Civilizations</h3><div class="live-rec-civs">${civsHtml}</div>` : ""}
      </div>
    </div>`;
    modal.hidden = false;
    document.body.style.overflow = "hidden";
  }

  function closeCustomRulesModal() {
    const modal = document.getElementById("customRulesModal");
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    modal.innerHTML = "";
    document.body.style.overflow = "";
    state.rulesCatSlug = null;
    updateUrl({ tab: null, rules: null, cat: null });
  }

  async function loadCustomScenarios(force = false) {
    const status = document.getElementById("customStatus");
    const noPw = document.getElementById("customHidePassword")?.checked !== false;
    status.textContent = "Finding open rooms…";
    try {
      const data = await getJson(`/api/live/custom-scenarios?limit=250&no_password=${noPw ? "1" : "0"}${force ? "&refresh=1" : ""}`);
      state.customData = data;
      renderCustomSplit();
      if (state.rulesCatSlug) openCustomRulesModal(state.rulesCatSlug, { skipUrl: true });
    } catch (err) {
      status.classList.remove("is-live");
      status.textContent = `Could not refresh right now`;
      document.getElementById("customSectionsWrap").innerHTML = `<div class="live-empty live-box">Unable to load open lobbies right now (${esc(err.message)}). Hit Refresh to try again.</div>`;
    }
  }

  function lobbyEventParams(tile) {
    return {
      match_id: Number(tile.dataset.matchId || 0) || 0,
      map_slug: String(tile.dataset.mapSlug || "").slice(0, 80),
      lobby_kind: String(tile.dataset.lobbyKind || "unknown"),
      category: state.customKind,
      is_vs_ai: tile.dataset.isVsAi === "1",
      is_noob: tile.dataset.isNoob === "1",
      open_slots: Number(tile.dataset.openSlots || 0),
      filled_slots: Number(tile.dataset.filledSlots || 0),
      total_slots: Number(tile.dataset.totalSlots || 0),
    };
  }

  const hoveredLobbyIds = new Set();
  const hoverTimers = new Map();

  function cancelHoverTimer(tile) {
    const t = hoverTimers.get(tile);
    if (t) {
      clearTimeout(t);
      hoverTimers.delete(tile);
    }
  }

  function recordLobbyHover(tile) {
    const mid = tile?.dataset?.matchId;
    if (!mid || hoveredLobbyIds.has(mid)) return;
    hoveredLobbyIds.add(mid);
    trackEvent("lobby_hovered", lobbyEventParams(tile));
  }

  // ---- Event Wiring ----
  tabBtns.forEach((b) =>
    b.addEventListener("click", () => {
      const nextTab = normalizeTab(b.dataset.tab);
      if (nextTab !== state.tab) {
        trackEvent("live_category_selected", {
          tab: nextTab,
          category: state.customKind,
          vs_ai: state.customVsAi,
        });
      }
      switchTab(b.dataset.tab);
    })
  );

  document.querySelectorAll("[data-ckind]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.customKind = btn.dataset.ckind;
      trackEvent("live_category_selected", {
        tab: state.tab,
        category: state.customKind,
        vs_ai: state.customVsAi,
      });
      renderCustomSplit();
    })
  );
  document.querySelectorAll("[data-vsai]").forEach((btn) =>
    btn.addEventListener("click", () => {
      state.customVsAi = btn.dataset.vsai;
      trackEvent("live_category_selected", {
        tab: state.tab,
        category: state.customKind,
        vs_ai: state.customVsAi,
      });
      document.querySelectorAll("[data-vsai]").forEach((b) => b.classList.toggle("active", b === btn));
      renderCustomSplit();
    })
  );

  // Track intentional desktop hover (>=350ms dwell) & keyboard focus on lobby tiles (deduped per match_id).
  document.addEventListener(
    "pointerenter",
    (e) => {
      if (e.pointerType === "touch") return;
      const tile = e.target?.closest?.(".lobby-tile[data-lobby-tile]");
      if (!tile || e.relatedTarget?.closest?.(".lobby-tile[data-lobby-tile]") === tile) return;
      const mid = tile.dataset.matchId;
      if (!mid || hoveredLobbyIds.has(mid) || hoverTimers.has(tile)) return;
      hoverTimers.set(
        tile,
        setTimeout(() => {
          hoverTimers.delete(tile);
          recordLobbyHover(tile);
        }, 350)
      );
    },
    true
  );
  document.addEventListener(
    "pointerleave",
    (e) => {
      const tile = e.target?.closest?.(".lobby-tile[data-lobby-tile]");
      if (!tile || e.relatedTarget?.closest?.(".lobby-tile[data-lobby-tile]") === tile) return;
      cancelHoverTimer(tile);
    },
    true
  );
  document.addEventListener("focusin", (e) => {
    const tile = e.target?.closest?.(".lobby-tile[data-lobby-tile]");
    if (!tile) return;
    try {
      if (tile.matches(":focus-visible")) recordLobbyHover(tile);
    } catch {}
  });
  document.getElementById("customSearch").addEventListener("input", () => renderCustomSplit());
  document.getElementById("customHidePassword").addEventListener("change", () => loadCustomScenarios(false));
  document.getElementById("customRefresh").addEventListener("click", () => loadCustomScenarios(true));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeCustomRulesModal();
  });

  document.getElementById("playerSearchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    runPlayerSearch(document.getElementById("playerSearchInput").value);
  });

  // Delegated clicks (lobby join, quick-jump chip, rules modal, open profile, chart controls, civ scope, back, replay check/download)
  document.addEventListener("click", async (e) => {
    const tile = e.target.closest(".lobby-tile[data-lobby-tile]");
    if (tile) {
      cancelHoverTimer(tile);
      trackEvent("lobby_join_clicked", lobbyEventParams(tile));
      return;
    }
    const jumpBtn = e.target.closest("[data-jump-cat]");
    if (jumpBtn) {
      e.preventDefault();
      const target = document.getElementById(`cat-sec-${jumpBtn.dataset.jumpCat}`);
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
      return;
    }
    const rulesBtn = e.target.closest("[data-open-rules]");
    if (rulesBtn) {
      e.preventDefault();
      openCustomRulesModal(rulesBtn.dataset.openRules);
      return;
    }
    if (e.target.closest("#closeCustomRulesModal") || e.target.id === "customRulesModal") {
      closeCustomRulesModal();
      return;
    }
    const profBtn = e.target.closest("[data-open-profile]");
    if (profBtn) {
      e.preventDefault();
      openPlayer(profBtn.dataset.openProfile);
      return;
    }
    const back = e.target.closest("#backToDirectory");
    if (back) {
      state.profileId = null;
      document.getElementById("playerDetail").hidden = true;
      document.getElementById("playerDirectory").hidden = false;
      updateUrl({ tab: "players", profile: null });
      if (!state.featuredLoaded) loadLeaderboardDirectory();
      return;
    }
    const clb = e.target.closest("[data-chart-lb]");
    if (clb && state.playerData) {
      state.chartLadder = clb.dataset.chartLb;
      renderEloChart(state.playerData);
      return;
    }
    const cwin = e.target.closest("[data-chart-win]");
    if (cwin && state.playerData) {
      state.chartWindow = cwin.dataset.chartWin;
      renderEloChart(state.playerData);
      return;
    }
    const csc = e.target.closest("[data-civ-scope]");
    if (csc && state.playerData) {
      state.civScope = csc.dataset.civScope;
      document.querySelectorAll("[data-civ-scope]").forEach((b) => b.classList.toggle("active", b === csc));
      renderFavoriteCivsList(state.playerData);
      return;
    }
    const repBtn = e.target.closest("[data-replay-check]");
    if (repBtn) {
      const checkUrl = repBtn.dataset.replayCheck;
      const dlUrl = repBtn.dataset.replayDl;
      repBtn.disabled = true;
      repBtn.textContent = "Checking…";
      try {
        const res = await getJson(checkUrl);
        if (res.available) {
          const a = document.createElement("a");
          a.href = dlUrl;
          a.download = "";
          a.rel = "noopener";
          a.className = "live-btn live-btn-sm live-btn-teal";
          a.textContent = "Download .zip";
          repBtn.replaceWith(a);
          a.click();
        } else {
          repBtn.textContent = "Expired";
          repBtn.title = res.message || "Replay no longer available on official server.";
        }
      } catch {
        repBtn.textContent = "Retry";
        repBtn.disabled = false;
      }
    }
  });

  // Auto-refresh open lobbies silently every 45s while visible on the Open Lobbies tab
  state.lobbiesTimer = setInterval(() => {
    if (!document.hidden && state.tab === "lobbies") loadCustomScenarios(false);
  }, 45000);

  // Boot from URL params (keep ?tab=custom and ?profile= working seamlessly)
  const url = new URL(window.location.href);
  const startRules = url.searchParams.get("rules");
  const startProfile = url.searchParams.get("profile");
  const rawTab = url.searchParams.get("tab");
  const startTab = startProfile ? "players" : normalizeTab(rawTab);
  if (startProfile) state.profileId = Number(startProfile);
  if (startRules) state.rulesCatSlug = startRules;

  switchTab(startTab, { skipUrl: true });
})();
