# Build-order panel and callouts

The panel is what makes this a build-order guide. The owner's description: "the tracker of the build order on the right side, kind of showing how the build works and the uptime"; "which villager goes where, and then when units come out"; "use a timeline as villager build, and … whatever town center is being used, that is your timeline"; "moving villagers from one resource to another … how many villages are in which resource".

Two notes from the owner on 2026-11-29 shape this version:

- The viewer follows the build by **villager number**, the way a player follows the population count at the top of the screen. The game's own counter is hidden by the no-UI mod, so the panel must show the villager count large and clear.
- "The overlay kind of points out things that's being talked about in the narration, so that everything kind of blends together." Every spoken line lights up its panel rows and marks its subject in the game picture. See "Callouts".

Everything the panel shows comes from `data/build_order_516981613.json`. Nothing is typed by hand. Nothing on screen compares this game with what other players usually do.

## Place and look

- Right side of the frame, 440 pixels wide, full height, on a solid dark background so the text is readable over any terrain. The game picture fills the left 1480 pixels; it is cropped to fit, never squeezed.
- Fonts, colours and icon style follow the project's existing overlays (`apps/video/overlay/`). Use the game's own icons for villagers, units, buildings and technologies where the project already has them.
- Resource colours as players expect: food red, wood brown, gold yellow.
- One accent colour is kept for callouts and used for nothing else.
- The panel is present for the whole game section, also while the picture is on the militia. It slides in during the last line of the intro and leaves before the ending.

## Layout

```
┌──────────────────────────────────────┐
│ ETHIOPIANS   men-at-arms → archers   │  1 header
│  VILLAGERS 18     pop 19      6:51   │
│  Dark Age → Feudal Age               │
├─ TOWN CENTER ────────────────────────┤  2 the spine
│ ✓ 17  → elk                          │
│ ✓ Loom                               │
│ ✓ 18  → wood                         │
│ ▶ FEUDAL AGE      ▓▓░░░░░░░   2:10   │
│   next: villager → berries           │
├─ ELSEWHERE ──────────────────────────┤  3 everything not in the Town Center
│ Barracks              gold miner     │
│ 2 villagers   food → wood            │
│ Militia 1 of 3                       │
├─ WHERE THEY ARE ─────────────────────┤  4 villagers per resource
│ Food 12      Wood 5      Gold 0      │
│ sheep 0 · elk 12 · berries 0 · farms 0│
│ building 1                           │
└──────────────────────────────────────┘
```

## 1. Header

- Title: "ETHIOPIANS" and "men-at-arms → archers".
- **Villager count**, the largest number on the panel: `counts.villagers`. Beside it, smaller, the population (`counts.population`), which is the number a player sees in the game, and the game clock.
- The count ticks up with a small pulse each time a villager is born, so the eye catches "villager 7" at the moment the voice says it.
- Age: "Dark Age", then "Dark Age → Feudal Age" from the click (`ages.feudal_click_s`, 6:51) until `ages.feudal_reached_s` (9:01), then "Feudal Age". In the optional tail, "Feudal Age → Castle Age" from 17:10.
- The game clock is from the capture's telemetry for the frame being drawn.

## 2. Town Center: the spine

Source: `tc_queue` and `tc_idle`.

- One row per item, in queue order: villagers, Loom, the age-up.
- **Before the Feudal click a villager row leads with its number**, large: "7 → lumber camp, then wood". The number is `n`; the three starting villagers are 1 to 3, so the first trained villager is 4.
- What follows the arrow:
  - if `first_build` is set: "→ {building}, then {then_job}" (villager 7: lumber camp, then wood; villager 12: house, then wood; villager 15: mining camp, then gold);
  - if the villager is the lurer in `lures` and the lure is its first act (villager 10): "→ lures the elk";
  - otherwise `first_job`.
- Job words: `sheep` sheep, `boar` elk (on this map), `wood` wood, `gold` gold, `berries` berries, `farm` farm.
- The destination is shown from the moment the row appears, before the villager is born. The viewer should know where it will go.
- **After the Feudal click, villager rows drop the number** and read "villager → berries". The count is still in the header. This follows the owner's note not to go by villager number after the click.
- Loom and the age-up are rows too. The age-up row is larger and carries a progress bar with the time left; when it completes it shows "Feudal Age" with the time it was reached. That is the "uptime" the owner asked to see.
- The current row (`start_s` ≤ now < `done_s`) is highlighted and has a progress bar. Rows above it are done and ticked. Show the last three done rows and the next two to come; the list scrolls smoothly, one row at a time.
- An idle gap of three seconds or more (`tc_idle`) shows as a thin "Town Center idle" row that counts up while it lasts. Shorter gaps are not shown.

The queue to the Feudal click, as the panel should read it:

| Row | Row |
|---|---|
| 4 → sheep | 13 → elk |
| 5 → sheep | 14 → elk |
| 6 → sheep | 15 → mining camp, then gold |
| 7 → lumber camp, then wood | 16 → elk |
| 8 → wood | 17 → elk |
| 9 → wood | Loom |
| 10 → lures the elk | 18 → wood |
| 11 → elk | FEUDAL AGE (18 villagers) |
| 12 → house, then wood | |

## 3. Elsewhere

Everything the player does that is not a Town Center item, as short rows that appear at their time and stay as a running log (the last four visible). No clock times on these rows; the header clock is enough.

| Row | When | Source | Example |
|---|---|---|---|
| Building placed | `placed_s` | `buildings` (name, `built_by`) | "Lumber Camp · villager 7" before the click; "Archery Range · 2 villagers" after it |
| Lure | `first_hit_s` | `lures` | "Elk lured · villager 10" |
| Farms | `placed_s` | `buildings` where name is Farm | "2 farms" (group farms placed within 10 seconds) |
| Walls | first `placed_s` of a run | `walls` | "Palisade wall" (one row per run, not per piece) |
| Unit queued | `start_s` | `production` items of kind `unit` | "Militia 1 of 3" |
| Upgrade | `clicked_s` | `production` items of kind `tech` | "Man-at-Arms", "Double-Bit Axe", "Fletching" |
| Archers | `start_s` | `range_units` | "Archer 1 of 10" up to "Archer 10 of 10"; the row ticks when `done_s` passes |
| Villagers moved | `t_s` | `villager_moves` where `kind` is `move` | "2 villagers · food → wood" |
| The elk arrives | `t_s` | `villager_moves` from sheep to hunt | "6 villagers · sheep → elk" |
| The attack | `army` | `set_off_s`, `near_enemy_base_first_s`, `kills`, `deaths` | "Militia set off", "At the enemy base", "Villager kill" |

- Do not show the switches from the elk back to sheep (7:35, 8:00); they are not decisions.
- In "from → to", sheep and elk both read as "food" unless the move is between them.
- Three villagers go from sheep to gold between 11:45 and 12:00, two of them passing through wood for a few seconds. Show that once, as "3 villagers · food → gold".

## 4. Where they are

Source: `counts`, the 5-second sample at or before now.

- Food = `herd` + `hunt` + `berries` + `farm`. Wood = `wood`. Gold = `gold`. Under them, the split of food: sheep (`herd`), elk (`hunt`), berries, farms (`farm`).
- "building" = `build`; "idle" = `none`. Show them small; they explain why the three numbers do not add up to the total.
- Farms standing: `counts.farms`.
- When a number changes, mark the change for two seconds (a small "+2" beside Wood) so a move in the picture and the number changing read as one event.
- In the last stretch, an archer counter joins this block: "Archers made 7 of 10" (`range_units` with `done_s` ≤ now).

## Callouts: the overlay points at what the voice is talking about

Every line in `data/narration_516981613.json` carries `panel`, `world` and sometimes `stamp`. They are active from the line's cue until the voice finishes the line, plus one second.

**`panel`: rows that light up.** A lit row gets the accent colour and a soft pulse; the list scrolls if needed so the row is visible.

| Selector | The element |
|---|---|
| `tc:villager:N` | The Town Center row of villager N |
| `tc:tech:Loom`, `tc:age:Feudal Age` | That Town Center row |
| `tc:current` | Whatever the Town Center is making now |
| `header:villagers`, `header:age` | The villager count or the age line in the header |
| `elsewhere:building:NAME` | The latest Elsewhere row for that building |
| `elsewhere:unit:NAME`, `elsewhere:tech:NAME` | The latest Elsewhere row for that unit or upgrade |
| `elsewhere:lure:K` | The row for the first or second lure |
| `elsewhere:move:M:SS` | The villagers-moved row at that time |
| `elsewhere:farms`, `elsewhere:walls` | The latest farms or walls row |
| `elsewhere:army:set_off`, `:arrived`, `:kill:K`, `:deaths` | The matching attack row |
| `villagers:food`, `villagers:wood`, `villagers:gold` | That number in "Where they are" |
| `archers` | The archer counter |

**`world`: markers in the game picture**, in the same accent colour as the lit rows, so the eye joins the two.

| Entry | Marker |
|---|---|
| `{"tile": [x, y], "label": …}` | A ring on that tile with a short label. For a building, the ring sits on the foundation. |
| `{"villager": N, "label": …}` | A small ring that follows villager N, with its number. Unit ids are in `villagers` in the build-order file; positions come from the telemetry of the pass. |
| `{"units": [ids], "label": …}` | One ring around the group, following it. |

- A marker is drawn only while its subject is inside the picture. If it is outside, do not draw an arrow to the edge; the lit panel row carries the callout alone.
- Markers fade in and out over a quarter of a second. Never more than three at once.
- When the picture is on the militia, home-base markers are not drawn, and the other way round.

**`stamp`: three big moments.** A short banner across the top of the game picture for about three seconds of video: "FEUDAL AGE CLICK: 18 VILLAGERS" (G10), "FEUDAL AGE" (G14), "10 ARCHERS" (G27). These are the moments the voice is excited; the stamp should arrive with the voice, not before it.

**Hint captions.** Each line has a short `hint`. Show it in the lower left of the game picture, one line of large text, from the line's cue until the line ends. The hint, the lit rows and the markers all belong to the same line and appear together.

## Time base

The panel and the callouts are drawn for the game time of each video frame, taken from the telemetry recorded with that pass. Do not derive game time from video time and a fixed factor; the game does not hold an exact speed.

## Checks

| Game time | The overlay must show |
|---|---|
| 1:41 | Header count ticks to 7. Row "7 → lumber camp, then wood". During G03 that row and "Lumber Camp" are lit, with a ring on villager 7 and one on tile [95, 48]. |
| 3:11 | "Elk lured · villager 10", then "6 villagers · sheep → elk". |
| 6:51 | Villagers 18: food 12, wood 5, gold 0, building 1. Stamp "FEUDAL AGE CLICK: 18 VILLAGERS". The Feudal Age row starts its progress bar. |
| 9:01 | Age reads Feudal Age, reached 9:01. Villagers 18: food 8, wood 8, gold 2. The next villager row has no number. |
| 9:05 | "Man-at-Arms" and "Double-Bit Axe" rows, lit during G14. |
| 12:00 | Villagers 25: food 6, wood 11, gold 6, building 2. Farms 1. All three resource numbers lit during G21. |
| 15:00 | Villagers 31: food 13, wood 9, gold 6, building 3. Farms 7. |
| 16:31 | "Archer 10 of 10" ticked, stamp "10 ARCHERS". Villagers 34. Farms 9. |
| Any time | No "usual", "median" or other comparison anywhere on screen. |
