# Build-order panel

The panel is what makes this a build-order guide. The owner's description: "the tracker of the build order on the right side, kind of showing how the build works and the uptime"; "which villager goes where, and then when units come out"; "use a timeline as villager build, and … whatever town center is being used, that is your timeline"; "moving villagers from one resource to another … how many villages are in which resource".

Everything it shows comes from `data/build_order_516981613.json` and `data/benchmarks_225_games.json`. Nothing is typed by hand.

## Place and look

- Right side of the frame, 440 pixels wide, full height, on a solid dark background so the text is readable over any terrain. The game picture fills the left 1480 pixels; it is cropped to fit, never squeezed.
- Fonts, colours and icon style follow the project's existing overlays (`apps/video/overlay/`). Use the game's own icons for villagers, units, buildings and technologies where the project already has them.
- Resource colours as players expect: food red, wood brown, gold yellow.
- The panel is present for the whole game section, also while the picture is on the militia. It is not shown during the intro or the ending.

## Layout

```
┌──────────────────────────────────────┐
│ ETHIOPIANS   men-at-arms → archers   │  1 header
│ 6:51     Dark Age → Feudal Age       │
├─ TOWN CENTER ────────────────────────┤  2 the spine
│ ✓ 5:26  Villager 17 → elk            │
│ ✓ 5:51  Loom                         │
│ ✓ 6:17  Villager 18 → wood           │
│ !       idle 8 s                     │
│ ▶ 6:51  FEUDAL AGE   ▓▓░░░░░░  2:10  │
│   9:01  Villager 19 → berries        │
│   9:26  Villager 20 → wood           │
├─ ELSEWHERE ──────────────────────────┤  3 everything not in the Town Center
│ 6:24  Barracks          villager 15  │
│ 7:00  2 villagers   food → wood      │
│ 7:21  Militia 1 of 3                 │
├─ VILLAGERS  18 ──────────────────────┤  4 where they are
│ Food 12     Wood 5     Gold 0        │
│ sheep 0 · elk 12 · berries 0 · farms 0│
│ building 1 · idle 0                  │
├─ PACE ───────────────────────────────┤  5 this game against the usual
│ Feudal click  6:51      usual 6:49   │
│ Town Center idle 11 s   usual 2 s    │
└──────────────────────────────────────┘
```

## 1. Header

- Title: "ETHIOPIANS" and "men-at-arms → archers".
- Game clock, minutes:seconds, from the capture's telemetry for the frame being drawn.
- Age: "Dark Age", then "Dark Age → Feudal Age" from the click (`ages.feudal_click_s`, 6:51) until `ages.feudal_reached_s` (9:01), then "Feudal Age". In the optional tail, "Feudal Age → Castle Age" from 17:10.

## 2. Town Center: the spine

Source: `tc_queue` and `tc_idle`.

- One row per item, in queue order. The time on a row is when the item starts (`start_s`).
- A villager row reads "Villager N → job", with N from `n` and the job from `first_job`. The job is shown from the moment the row appears: the viewer should know where the villager will go before it is born. If `first_job` is missing, show "Villager N".
- Job words: `sheep` sheep, `boar` elk (on this map), `wood` wood, `gold` gold, `berries` berries, `farm` farm.
- Loom and the age-ups are rows too. An age-up row is larger and carries a progress bar with the time left.
- The current row (`start_s` ≤ now < `done_s`) is highlighted and has a progress bar. Rows above it are done and ticked. Show the last three done rows and the next three to come; the list scrolls smoothly, one row at a time.
- An idle gap of three seconds or more (`tc_idle`) becomes its own row, marked as a fault: "idle 8 s". Shorter gaps are not shown. While the Town Center is idle the row counts up live.

For reference, the queue to the Feudal click:

| Start | Item | Start | Item |
|---|---|---|---|
| 0:01 | Villager 4 → sheep | 3:46 | Villager 13 → elk |
| 0:26 | Villager 5 → sheep | 4:11 | Villager 14 → elk |
| 0:51 | Villager 6 → sheep | 4:36 | Villager 15 → gold |
| 1:16 | Villager 7 → sheep | 5:01 | Villager 16 → elk |
| 1:41 | Villager 8 → wood | 5:26 | Villager 17 → elk |
| 2:06 | Villager 9 → wood | 5:51 | Loom |
| 2:31 | Villager 10 → elk | 6:17 | Villager 18 → wood |
| 2:56 | Villager 11 → elk | 6:42 | idle 8 s |
| 3:21 | Villager 12 → wood | 6:51 | Feudal Age |

Villager 7 goes to the sheep for a few seconds and is then sent to build the lumber camp and stay on wood; villager 12 builds a house first. Those show in the next block.

## 3. Elsewhere

Everything the player does that is not a Town Center item, as short rows that appear at their time and stay as a running log (the last four visible).

| Row | When | Source | Example |
|---|---|---|---|
| Building placed | `placed_s` | `buildings` (name, `built_by`) | "2:07 Lumber Camp · villager 7" |
| Farms | `placed_s` | `buildings` where name is Farm | "11:25 2 farms" (group farms placed within 10 seconds) |
| Walls | first `placed_s` of a run | `walls` | "14:51 Palisade wall" (one row per run, not per piece) |
| Unit queued | `start_s` | `production` items of kind `unit` | "7:21 Militia 1 of 3" |
| Upgrade | `clicked_s` | `production` items of kind `tech` | "9:05 Man-at-Arms", "9:05 Double-Bit Axe", "11:18 Fletching" |
| Archers | `start_s` | `range_units` | "10:09 Archer 1 of 10" up to "Archer 10 of 10" at 15:56; the row ticks when `done_s` passes |
| Villagers moved | `t_s` | `villager_moves` where `kind` is `move` | "7:00 2 villagers · food → wood" |
| Lured animal arrives | `t_s` | `villager_moves` from sheep to hunt | "3:10 6 villagers · sheep → elk" |

- Do not show the switches from the lured animal back to sheep (7:35, 8:00); they are not decisions.
- In "from → to", sheep and the lured animal both read as "food" unless the move is between them.
- The militia leaving is a row too: "8:30 Militia set off" (`army.set_off_s`), and "9:15 At the enemy base" (`army.near_enemy_base_first_s`), "9:52 Villager kill", "10:39 Villager kill" (`army.kills`).

The moves in this game, from `villager_moves`:

| Time | Villagers | From → to |
|---|---|---|
| 3:10 | 6 | sheep → elk |
| 7:00 | 2 | food → wood |
| 7:10 | 1 | food → gold |
| 7:40 | 1 | food → wood |
| 10:10 | 2 | sheep → berries (the two range builders) |
| 10:45 | 1 | wood → berries (the mill builder) |
| 11:20 | 1 | berries → wood |
| 11:40 | 1 | sheep → farm |
| 11:45 to 12:00 | 3 | sheep → gold (two of them pass through wood for a few seconds; show them once, as sheep → gold) |
| 11:45 | 1 | sheep → wood |
| 12:05 | 1 | sheep → farm |
| 12:45 | 2 | wood → farm |
| 14:05 | 2 | wood → farm |
| 15:05 | 1 | wood → farm |

## 4. Villagers

Source: `counts`, the 5-second sample at or before now.

- Total: `counts.villagers`.
- Food = `herd` + `hunt` + `berries` + `farm`. Wood = `wood`. Gold = `gold`. Under them, the split of food: sheep (`herd`), elk (`hunt`), berries, farms (`farm`).
- "building" = `build`; "idle" = `none`. Show them small; they explain why the three numbers do not add up to the total.
- Farms standing: `counts.farms`.
- When a number changes, mark the change for two seconds (for example a small "+2" beside Wood) so a move in the picture and the number changing read as one event.

## 5. Pace

Source: `benchmarks_225_games.json`.

- When the game reaches a step in `steps` (its `this_game` time), show "label · this game's time · usual time" for about 12 seconds of video. One at a time; if two fall together, show them one after the other.
- At 10:00, 12:00 and 15:00, show the count line from `marks`: "12:00 · 25 villagers (usual 24) · wood 11 (10) · gold 6 (3) · food 6 (9)".
- Town Center idle: the running total of idle seconds in the current age, from `tc_idle`, beside the usual figure (2 seconds in the Dark Age, 41 in the Feudal Age). It ends at 11 and 65.
- Word it as "usual", not "target". These are medians of what players rated 2000 and above did, not rules.

## Hint captions

Each spoken line has a short `hint` in `data/narration_516981613.json`. Show it in the lower left of the game picture, one line of large text, from the line's cue until the line ends. This is the only text over the game picture.

## Time base

The panel is drawn for the game time of each video frame, taken from the telemetry recorded with that pass. Do not derive game time from video time and a fixed factor; the game does not hold an exact speed.

## Checks

| Game time | The panel must show |
|---|---|
| 2:07 | "Lumber Camp · villager 7" appears. Town Center row: Villager 9 → wood, in progress. |
| 3:10 | "6 villagers · sheep → elk". |
| 6:42 to 6:51 | An idle row counting to 8 seconds, then Feudal Age starts. |
| 6:51 | Villagers 18: food 12, wood 5, gold 0, building 1. |
| 9:01 | Age reads Feudal Age. Villagers 18: food 8, wood 8, gold 2. Villager 19 → berries starts. |
| 9:05 | Man-at-Arms and Double-Bit Axe rows. |
| 12:00 | Villagers 25: food 6, wood 11, gold 6, building 2. Farms 1. |
| 15:00 | Villagers 31: food 13, wood 9, gold 6, building 3. Farms 7. |
| 16:31 | Archer 10 of 10 ticked. Villagers 34. Farms 9. |
