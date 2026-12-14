# AoE2 Matchup — Marketing Funnel Plan & Next 5 High-Engagement Posts

*Prepared: 2026-12-14 · Grounded in Google Search Console (Sep–Nov 2026), Bing Webmaster alerts, YouTube `@aoe2matchup` (348 videos / 592.7K views / 565 subs), Instagram `@aoe2matchup` (1,154 followers / 38 posts), and TikTok `@aoe2matchup` (23 followers).*

---

## 1. Executive Summary: Where the Funnel Leaks & What Changes

| Stage | Current Bottleneck | Fix (Code vs. Off-Site) |
|---|---|---|
| **Google Search (503 clicks / 29.8K impr, 1.69% CTR)** | `/vs/` landing pages lacked pre-computed verdicts in copy/FAQ AND their primary CTA used broken `?a_civ=...` params instead of `?civ1=...&autorun=1`. | **Fixed in code** (`vs/[...path].astro`, `params.mjs`): `/vs/` pages now show the simulated equal-resource verdict + working deep-link autorun CTA. |
| **Bing / ChatGPT Search** | Registered as `http://aoe2matchup.com/` and throttled by Bing crawl-politeness alerts (Oct, Nov, Dec 2026). | **Manual (5 min):** Verify `https://aoe2matchup.com` in Bing Webmaster Tools, submit `https://aoe2matchup.com/sitemap.xml`, and raise crawl rate. |
| **YouTube (`@aoe2matchup`)** | 592.7K total views, 0 pinned comments, and About section hides Instagram & TikTok. | **Manual:** Add IG & TikTok to YouTube About; retrofit pinned comments with UTM deep links on top 10 evergreen videos/Shorts. |
| **Instagram (`@aoe2matchup`)** | **Highest short-form ROI** (exact same *Cav Archer* Reels get **3.7K–17.3K views** vs **459–1.2K** on YT Shorts), but **paused since Nov 29** and Reel captions send users to YouTube instead of `aoe2matchup.com`. | **Resume 4–5 Reels/week**; change Reel caption CTA from *"check our YouTube"* to *"Simulate any matchup free — link in bio (`aoe2matchup.com`)"*. |
| **TikTok (`@aoe2matchup`)** | Stalled since Nov 30; <1,000 followers means bio link is plain-text only. | Cross-post the same vertical 9:16 cuts as IG Reels with plain-text `aoe2matchup.com` watermark + hook toward 1K followers to unlock clickable bio link. |
| **Website & GA4 (`G-MYNEW08LBR`)** | Footer & JSON-LD `sameAs` omitted IG & TikTok; `telemetry.mjs` stripped referrer paths and fired zero product events (`battle_started`, `battle_completed`, etc.). | **Fixed in code** (`SiteFooter.astro`, `config.py`, `telemetry.mjs`, `og-default.png` updated to `56 civilizations`). |

---

## 2. Cross-Platform Profile, Banner, Description & Link Consistency Matrix

Use one unified visual identity (matching the new **Dotabuff-inspired Slate + Crimson/Brass** look and updated `og-default.png`) and exact copy across all surfaces:

### A. Unified Brand & Bio Copy
- **Display Name:** `AoE2 Matchup`
- **Handle:** `@aoe2matchup` (identical on YouTube, Instagram, TikTok)
- **Short Bio (IG / TikTok — under 150 chars):**
  `Who wins in AoE2? Tick-by-tick battle simulations for all 56 civs (Imperial Age). Test any matchup free 👇`
- **Full Channel Description (YouTube About + Reddit/Discord profiles):**
  `Ever wondered which Age of Empires II unit actually wins at equal resources? AoE2 Matchup simulates every unit across all 56 civilizations tick-by-tick — modeling armor classes, attack delays, projectiles, charges, trample, and bleed. Browse unit rankings, civ breakdowns, and test any army fight live at https://aoe2matchup.com`

### B. Banner Specification (YouTube Channel Art `2560×1440` + X/Social Cover)
- **Background:** Dark slate `#1c242b` with subtle technical grid (matches `apps/web/static/img/og-default.png`) and crimson/gold accent bar (`#ed3b1c`).
- **Safe-zone center (`1546×423`):**
  - Left badge: **`AOE2MATCHUP`** crimson block + **`56 CIVILIZATIONS · PATCH 185872`**
  - Headline: **`WHO ACTUALLY WINS?`**
  - Sub-line: **`Tick-by-Tick Battle Sim · Unit Rankings · Matchup Advisor`**
  - Right CTA pill: **`aoe2matchup.com`** (with flanking blue Team A Paladin vs red Team B Halberdier / DLC unit sprites).

### C. Canonical Links & UTM Structure
- **Website Footer (`SiteFooter.astro`) & JSON-LD `sameAs`:**
  - `https://www.youtube.com/@AoE2Matchup`
  - `https://www.instagram.com/aoe2matchup/`
  - `https://www.tiktok.com/@aoe2matchup`
- **YouTube About Links (add all 3):**
  1. `Battle Simulator` → `https://aoe2matchup.com/?utm_source=youtube&utm_medium=channel_about&utm_campaign=profile`
  2. `Instagram Reels` → `https://www.instagram.com/aoe2matchup/`
  3. `TikTok` → `https://www.tiktok.com/@aoe2matchup`
- **YouTube Video/Short Description Boilerplate:**
  ```text
  ▶ Run this exact matchup in the simulator: https://aoe2matchup.com/?civ1=CIV1&unit1=UNIT1&civ2=CIV2&unit2=UNIT2&autorun=1&utm_source=youtube&utm_medium=video_desc&utm_campaign=VIDEO_SLUG
  📊 Full Unit Rankings (56 Civs): https://aoe2matchup.com/units?utm_source=youtube&utm_medium=video_desc
  🛡️ Civ Matchup Advisor: https://aoe2matchup.com/matchup-advisor?utm_source=youtube&utm_medium=video_desc
  📱 Daily Short Matchups on IG: https://www.instagram.com/aoe2matchup/
  ```
- **Instagram Bio Link (keep/standardize):**
  `https://aoe2matchup.com/?utm_source=instagram&utm_medium=bio&utm_campaign=profile`
- **Instagram Reel Caption Template (fixes the current "redirect to YouTube" leak):**
  `[1-sentence surprising outcome or question]. Test this exact fight or build your own army free — link in bio (aoe2matchup.com).`
- **TikTok Bio + Caption CTA:**
  - Bio: `Which AoE2 army wins? ⚔️ Free 56-civ sim: aoe2matchup.com`
  - Caption: `Test any matchup yourself on aoe2matchup.com #aoe2 #ageofempires2 #aoe2de`

---

## 3. Pinned-Comment Retrofit List (Top Evergreen YouTube Videos & Shorts)

None of the inspected top videos/Shorts currently have a pinned comment. Pin these immediately on your top traffic drivers so viewers click straight into an auto-running fight:

1. **How to Counter Obuch with Saxons** *(18.2K views — #1 Short)*
   `Run Saxon Guard vs Elite Obuch yourself (equal resources, auto-starts): https://aoe2matchup.com/?civ1=Saxons&unit1=elite_saxon_guard&civ2=Poles&unit2=elite_obuch_poles&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=obuch_saxons`
2. **Can Varangian Guards Survive Urumi Swordsmen?** *(17K views)*
   `Test Varangian Guard vs Urumi Swordsman live: https://aoe2matchup.com/?civ1=Varangians&unit1=elite_varangian_guard&civ2=Dravidians&unit2=elite_urumi_swordsman_dravidians&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=varangian_urumi`
3. **Champions vs Varangian Guards** *(14K views)*
   `Run this fight live + check infantry rankings: https://aoe2matchup.com/?civ1=Varangians&unit1=elite_varangian_guard&civ2=Aztecs&unit2=champion&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=champ_varangian`
4. **Can the Imperial Camel Win vs Jarl?** *(11K views)*
   `Simulate Hindustanis Imperial Camel vs Danes Jarl here: https://aoe2matchup.com/?civ1=Hindustanis&unit1=imperial_camel&civ2=Danes&unit2=elite_jarl&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=camel_jarl`
5. **Can Mangudai Hold Off Hearth Troops?** *(10K views)*
   `Test Mangudai kite vs Hearth Troops live: https://aoe2matchup.com/?civ1=Mongols&unit1=elite_mangudai_mongols&civ2=Danes&unit2=elite_hearth_troop&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=mangudai_hearth`
6. **Hearth Troop vs Huskarl: Who Counters Archers Better?** *(9.4K views)*
   `Run Hearth Troop vs Huskarl or Arbalester live: https://aoe2matchup.com/?civ1=Danes&unit1=elite_hearth_troop&civ2=Goths&unit2=elite_huskarl_goths&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=hearth_huskarl`
7. **Jarl: Can Any Unit Beat Them?** *(5.8K views — #1 Long-Form)*
   `Full Jarl stats + test any counter against Danes Jarls here: https://aoe2matchup.com/?civ1=Danes&unit1=elite_jarl&civ2=Franks&unit2=paladin&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=jarl_longform`
8. **Hearth Troops: What Units Beat Them?** *(5.7K views — #2 Long-Form)*
   `Run Hearth Troop matchups + check Danes civ breakdown: https://aoe2matchup.com/civilizations/danes?utm_source=youtube&utm_medium=pinned_comment&utm_campaign=hearth_longform`

---

## 4. Category Engagement Analysis (Observed Performance)

| Content Category | YouTube Shorts | YouTube Long-Form | Instagram Reels | Verdict |
|---|---|---|---|---|
| **1. New / DLC Unit Counter Matchups** (*Jarl, Varangian Guard, Hearth Troop, Obuch vs Saxons*) | **6.7K–18.2K views** | **3.1K–5.8K views** | Not yet posted since Nov 29 | **#1 Winner (5–10× reach).** Players actively want to know what beats new/unfamiliar units. |
| **2. Ranked Tier / Unit vs Paladin Series** (*Cav Archer vs Paladins*) | **459–1.2K views** | **501–680 views** | **3.7K–17.3K views** (*Mameluke 17.3K, War Wagon 9.7K, Bolas 8.8K*) | **Massive IG Reels arbitrage.** Same clip gets 10–15× more views on IG than YT Shorts. |
| **3. Classic Counter Myth-Busting** (*Halbs vs Jarls, Champions vs Varangians, Hearth Troop vs Huskarl*) | **1K–14K views** | — | Strong comment potential | **Best comment/share hook** — challenges player intuition ("wait, Halbs lose to this?"). |
| **4. "X vs 73 Unique Units" Full Gauntlets** | — | **465–2.6K views** | — | **Lower ceiling** unless focused tightly on a trending DLC unit (`Varangian` / `Jarl` / `Hearth`). |

**Search Demand Signals (GSC Sep–Nov 2026):**
- `/units` jumped **+100 clicks MoM** (57 → 157 clicks) — unit rankings/tier lists are exploding in Google Search.
- Breakout queries & civs: `aoe2 matchup` (22 clicks), `aoe2 units` (10), `aoe2 damage calculator` (5), `aoe2 burgundians` (+4 MoM), `aoe2 combat simulator` (+3 MoM), `/civilizations/hindustanis` (+12 clicks MoM), `/civilizations/mongols` (+9), `/civilizations/celts` (+7).

---

## 5. The Next 5 Highest-Engagement Posts

Each post below pairs your **proven highest-performing video formats** (17.3K IG Mameluke hook + 6.7K–18K DLC counter hook) with your **fastest-growing Google Search demand** (`/units`, `hindustanis`, `burgundians`):

### Post 1 — "Elite Mameluke vs Every New DLC Unit (Jarl, Varangian Guard, Hearth Troop) — Who Survives?"
- **Why it wins:** Combines your **#1 Instagram Reel winner** (*Elite Mameluke vs Paladins*, 17.3K views / 443 likes) with your **#1 YouTube DLC unit magnets** (*Jarl*, *Varangian Guard*, *Hearth Troop*).
- **Format & Rollout:**
  - **IG Reel + YT Short + TikTok (45s):** Fast-cut 3-round gauntlet at equal resources (`5K vs 5K`), ending on the closest upset.
  - **YT Long-Form (6–8 min):** Full breakdown of why Mameluke melee-ranged attacks + anti-cav bonuses melt or struggle against each DLC unit.
- **Hook (first 2 seconds):** *"Mamelukes destroyed Paladins — can they survive the new DLC powerhouse units?"*
- **IG Caption:** *"Mamelukes shredded Paladins, but Jarls and Varangian Guards hit completely differently. Test any DLC counter free — link in bio (aoe2matchup.com)."*
- **YT Pinned Comment Link:** `https://aoe2matchup.com/?civ1=Saracens&unit1=elite_mameluke_saracens&civ2=Danes&unit2=elite_jarl&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=mameluke_dlc`

### Post 2 — "Do Hindustanis Imperial Camels Actually Counter the New DLC Cavalry?"
- **Why it wins:** Directly targets your **#1 fastest-growing Search Console civ page** (`/civilizations/hindustanis`, +12 clicks MoM) AND builds directly on your **11K-view Short** (*Can the Imperial Camel win vs Jarl?*).
- **Format & Rollout:**
  - **IG Reel + YT Short + TikTok (40s):** Imperial Camel vs Jarl, Xianbei Raider, and Tiger Cavalry at equal resources.
  - **r/aoe2 Discussion Post (24h later):** Short 3-matchup data post with screenshot + `/civilizations/hindustanis` link.
- **Hook:** *"Hindustanis Imperial Camels are supposed to beat every cavalry unit in AoE2... except one."*
- **IG Caption:** *"Imperial Camels vs the newest cavalry in AoE2 at equal resources. Check all Hindustanis matchups — link in bio (aoe2matchup.com)."*
- **YT Pinned Comment Link:** `https://aoe2matchup.com/civilizations/hindustanis?utm_source=youtube&utm_medium=pinned_comment&utm_campaign=hindustanis_camels`

### Post 3 — "Burgundians Coustillier Charge vs Every Heavy Cavalry (Paladin, Boyar, Leitis, Jarl)"
- **Why it wins:** Directly captures your **top-growing GSC query** (`aoe2 burgundians`, +4 MoM) with a high-drama **one-shot burst damage mechanic** that looks incredible in short-form Arena replays.
- **Format & Rollout:**
  - **IG Reel + YT Short + TikTok (35–45s):** Slow-mo first-contact charge volley, then fast-forward 5× to see if Coustilliers hold on sustained DPS.
- **Hook:** *"What happens when 25 Coustilliers land a full charge on Paladins, Boyars, and Jarls?"*
- **IG Caption:** *"That first Coustillier charge deletes HP bars — here's who survives it at equal cost. Try Burgundians vs any civ at link in bio (aoe2matchup.com)."*
- **YT Pinned Comment Link:** `https://aoe2matchup.com/?civ1=Burgundians&unit1=elite_coustillier_burgundians&civ2=Slavs&unit2=elite_boyar_slavs&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=coustillier_charge`

### Post 4 — "The 3 Most Overrated Units in AoE2 (According to 500,000+ Simulations)"
- **Why it wins:** Links straight to **`/units` (Unit Rankings — your #1 fastest-growing search page at +100 clicks MoM)** and triggers massive debate in IG/YT/Reddit comments (algorithm gold).
- **Format & Rollout:**
  - **IG Reel + YT Short (50s):** Pick 3 well-known units whose equal-cost V3 ranking score surprises casual players (e.g., high-gold glass cannons vs cheaper generic lines), show their score bar + 1 quick sim proving why they drop.
  - **YT Long-Form (8 min) + r/aoe2 post:** *"I scored every Imperial unit across 56 civs at equal resources — here are the biggest surprises"* linking to `https://aoe2matchup.com/units`.
- **Hook:** *"Stop massing these 3 Imperial units — the simulator says they lose at equal resources."*
- **IG Caption:** *"Controversial? Every unit scored across 56 civs at equal resources — argue with the numbers at link in bio (aoe2matchup.com/units)."*
- **YT Pinned Comment Link:** `https://aoe2matchup.com/units?utm_source=youtube&utm_medium=pinned_comment&utm_campaign=overrated_units`

### Post 5 — "Can Cheap Trash Beat Expensive DLC Unique Units at Equal Resources? (Halb + Skirm + Hussar)"
- **Why it wins:** Mirrors your proven **10K–14K myth-busting Short formula** (*Champions vs Varangians*, *Halbs vs Jarls*), teaches viewers why your site uses **equal-resource budgets** instead of raw 1v1s, and drives repeat simulator experimentation.
- **Format & Rollout:**
  - **IG Reel + YT Short + TikTok (45s):** Show 27 Halbs vs cost-matched DLC heavy units (`Jarl` / `Varangian Guard` / `Hearth Troop`) — highlight the resource-lost readout!
- **Hook:** *"No gold left? Here is which new DLC units actually melt to pure trash armies."*
- **IG Caption:** *"Equal-resource fights change everything when gold runs out. Test trash counters against any unit — link in bio (aoe2matchup.com)."*
- **YT Pinned Comment Link:** `https://aoe2matchup.com/?civ1=Bulgarians&unit1=halberdier&civ2=Varangians&unit2=elite_varangian_guard&autorun=1&utm_source=youtube&utm_medium=pinned_comment&utm_campaign=trash_vs_dlc`
