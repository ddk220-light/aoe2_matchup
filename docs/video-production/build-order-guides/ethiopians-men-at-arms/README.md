# Ethiopian men-at-arms build-order guide: hand-off to the recording PC

Written 2026-11-29 by the analysis session; revised the same day after the owner's review. This folder is everything the recording PC (Starlight) needs to record one game, build the intro sequence, lay a build-order panel and callouts over the game, voice it and assemble the video. Read this file first, then `OVERLAY_SPEC.md` and `NARRATION_SCRIPT.md`.

## Who does what

| Who | Does |
|---|---|
| Analysis session (wrote this) | Chose the game, extracted its build order, wrote the script and this brief. Does no recording. |
| Recording PC (Starlight) | Records the replay, builds the intro sequence, the panel and the callouts, voices the script, assembles the video. |
| Owner | Approves the script wording before any voice is made, reviews the sample, approves the final video, decides on any upload. |

## What the owner asked for

In the owner's words, from the two requests behind this brief:

- "a build order guide for [men-at-arms] opening with Ethiopians, just until … after you click feudal age, and then the [men-at-arms] reach the enemy, and you have archery range up, and then you make like 10 units on the archery range"
- "the tracker of the build order on the right side … use a timeline as villager build, and … whatever town center is being used, that is your timeline"
- "hints on what you should be doing … while the camera is panning and moving across the board"
- "voice over using a local model … You don't have to keep talking all the time, but you have to give commentary … like okay, so now send a villager here"
- On the first script draft: "I don't have to say … most people have it down a minute earlier … this is a pretty good replay. So I just use these numbers for it"; "people don't really know … times that way … most of our relationship should be based on the number of villager, like the villager 15 or the seventh villager, because that's very easy to track on the top"; "You can say count for when the feudal age is clicked"; "don't go for villager number after you click feudal age … don't be too specific on those things".
- On tone: "don't be very academic … more marketing, more fun, interesting flavor … and build the whole thing out that way".
- "we need like an intro sequence as well. That's got to be built by that agent over there."
- "make sure you have emotions … and the overlay kind of points out things that's being talked about in the narration, so that everything kind of blends together in a very nice way."

What follows from that, for everything on screen and in the voice:

1. **Villager numbers, not clock times.** Before the Feudal click every instruction hangs on a villager number, and the panel shows the villager count large.
2. **This game is the recipe.** Nothing spoken or shown compares it with what other players usually do. `data/benchmarks_225_games.json` is background for you only.
3. **After the Feudal click, loosen up.** No villager numbers, no running totals; what to do and why.
4. **Fun, not a lecture.** A coach talking to a friend, with real emotion at the big moments.
5. **One thing at a time, everywhere at once.** When the voice talks about something, the panel row for it lights up and a marker sits on it in the picture.

## What to make

One landscape video that teaches the opening by following a single real game.

| Part | Content | Length |
|---|---|---|
| Intro sequence | A built intro: hook, fast cuts from this game, title. Lines I1 to I4. See "Intro sequence". | about 30 seconds |
| The game | Game time 0:00 to 16:45, at the speed it was played. Panel on the right, callouts, spoken hints, hint captions | about 9 minutes 50 seconds |
| Optional tail | Game time 16:45 to 17:15, to show the Castle Age click at 17:10 | about 18 seconds |
| Ending | Lines O1 to O3 (recap, "go and try it", "stay tuned for more hints"), then the channel's usual ending | about 22 seconds plus the ending |

- **Speed.** The game section keeps the speed the game was played at: 1.7 game seconds for each second of video. Do not speed up or slow down any part of it.
- **Frame.** 1920×1080 or larger, at the frame rate the long-form videos already use. The panel takes the right 440 pixels; the game picture fills the left 1480×1080.

## The game

| | Primary | Alternate (only if the primary cannot be used) |
|---|---|---|
| Match id | 516981613 | 520347060 |
| File | `replay/516981613.aoe2record` | `replay/520347060.aoe2record` |
| SHA-256 | `438f4fd9816c6e6388bd75795a681f2f716e95dfc07860dcfe363343b211e2fc` | `d369b2c7a3b93ae58827721fb9b18621be3042045b058b532b706e05b0c8e8cf` |
| Map, date | Dry Arabia (`rm_arabian_desert`), 2026-10-28 | Dry Arabia, 2026-11-11 |
| Ethiopian player | Player 2, rated 2240, won. Town Center at tile [88, 64] | Player 1, rated 2065, won. Town Center at [85, 55] |
| Opponent | Player 1, Saracens, rated 2174, opened straight archers. Town Center at [26, 49] | Player 2, Berbers, rated 2162, opened men-at-arms. Town Center at [34, 61] |
| Tenth range unit | 16:31 | 18:31 |
| Data | `data/build_order_516981613.json` | `data/build_order_520347060.json` (no script or camera plan written for it) |

**Why the primary.** Of 225 recorded games, seven met the recipe: three militia, a villager kill by 12:00, archers afterwards, some of the group alive at 13:00, ahead in resources gathered at 18:00. This one has step times closest to the middle of the 225. It lost no villagers by 17:00.

**The build in one look** (villager numbers count the three starting villagers as 1 to 3):

| Villager | Does |
|---|---|
| 1 to 3 | Two houses (two on one, one on the other), then sheep |
| 4 to 6 | Sheep |
| 7 | Lumber camp, then wood |
| 8, 9 | Wood |
| 10 | Lures the first elk; the six on sheep switch to it |
| 11 | Elk |
| 12 | House, then wood |
| 13, 14 | Elk |
| 15 | Mining camp, then gold; later builds the barracks and two houses |
| a villager from the Town Center (number 6) | Lures the second elk |
| 16, 17 | Elk |
| Loom | After villager 17 |
| 18 | Wood |
| Feudal Age click | 18 villagers: 12 on food, 5 on wood, 1 building. 6:51 |

**For your information only (not spoken, not shown):** the own scout dies at 8:48 in the enemy base, and the first four archers are sent forward and lost by 15:16. The script mentions the archers as a lesson (G24) and leaves the scout out. Keep the scout's death out of the picture if the cut allows.

**Game version.** A replay only plays on the game build it was recorded on. Both files are from build 188329 (live since 2026-10-27). Before anything else, read the running game's build (`Info` on the game API returns `gameVersion`). If it is not 188329, stop and report: both replays are dead and the analysis session must pick a newer game.

**Player names.** These are real ranked games. The owner asked that player names are not shown. They are left out of every file in this folder on purpose; the panel says "Ethiopians". The replay file itself contains them, so the game will draw them unless hidden (see below).

## Recording requirements

The recording PC already has the no-UI mod, enhanced graphics and capture set up; use that setup. What the picture must satisfy:

1. **Nothing but the game world.** No HUD, score list, mini-map, replay control bar, cursor, selection circle or menu. The owner named the mod as the "no UI mod" (heard as "Spreezy"); the name is not verified here, so use the one already installed.
2. **No chat or notification text.** The game prints "<player> advanced to the Feudal Age" with the player's name at 8:25 (opponent) and 9:00 (Ethiopians). Check those two moments in the capture. If any text shows, hide it in the game settings or blur that region.
3. **No player names anywhere**, including hover text, the end-of-game screen and the replay browser. Start capturing after the replay has loaded and stop before the game ends.
4. **Spectator view.** Fog of war off, perspective "all" (`SetFogOfWar(false)`, `SetPerspective(0)`). This is the analysis session's call, for a clear picture of both bases; say so if the owner prefers the Ethiopian player's own view.
5. **As-played speed** from 0:00 to at least 17:20 game time (`SetGameSpeed` value 1; see the reference script).
6. **Telemetry with every pass.** Record the game's `Frames` stream next to the video, as the existing capture stack does. The panel, the callouts and the voice cues are placed by game time, and game time must come from the stream, not from the wall clock. The callout markers also need unit positions from it.
7. **Two views of the same game** (`data/camera_plan_516981613.json`): the home base for the whole game, and the three militia from 8:20 to 13:30. A replay plays the same way every time, so this can be two passes, or one wide capture per area with a moving crop. Capture larger than the final frame if the crop needs it.
8. **Raw files** go where `docs/video-production/MEDIA_STORAGE_RULE.md` says. No video or audio in git.

**Loading the replay without clicks.** The analysis PC loaded these files through the game's API (`aoe2x/grpc`, service `/cade_api.rpc.CadeRemote/` on `[::1]:4341`). `tools/reference/record_replay.py` and `rec_one.py` are the scripts it used, copied as they were; `pyenv.py` holds that PC's paths and must be changed. What they do:

| Call | Request | Note |
|---|---|---|
| `LoadGame` | `loadReplay` (field 2) holding `filePath` (field 1): the absolute path of the `.aoe2record` | Layout found by trial on API version 22; it is not in the repo's `cade_api.proto`. An empty reply means it loaded. The file was first copied into the profile's `savegame` folder. |
| `SetGameSpeed` | `speed` (field 1): 1 = as played, 2 = 4×, 3 = 8× | Also found by trial. |
| `SetFogOfWar`, `SetPerspective`, `Pause`, `Info`, `Frames` | As in `cade_api.proto` | |

**Camera.** No camera call is known in this API. The analysis PC never moved the camera or captured video of a replay; it only read the data stream. Three ways to get the shots, none tested: a wide fixed capture per area with a moving crop worked out from tile positions (the project already does this for battles: `apps/video/overlay/battle_camera.py`, `apps/video/SHORTS_CAMERA.md`); moving the in-game camera by keyboard or mini-map input before hiding the UI; or following a selected unit. Whichever is used, the test is the shot list: each `show` in the camera plan is in the picture two to three seconds of video before its time. The picture should pan and travel, not jump, except for the cuts to the militia.

## Intro sequence

The owner wants a proper intro sequence, built on the recording PC, with a marketing flavour: fun and fast, not a lecture. The design is yours, in the channel's style. This is what it has to do.

| Beat | Video time | Picture | Voice |
|---|---|---|---|
| Cold open | 0 to 6 s | Start on the best moment, tight: the men-at-arms running down a villager (first kill, game time 9:52). No title yet. | I1 |
| The plan in three cuts | 6 to 16 s | Cut on the words: three militia leaving the barracks (8:30); arriving at the enemy berries (9:40); a villager going down. Then a hard cut home: the archery range and the first archers (10:44 onward). | I2 |
| Title | 16 to 23 s | Title card: "ETHIOPIANS" and "Men-at-arms into archers", "Build order guide" beneath, with the civilization's emblem. Music hits here. | I3 |
| Hand-over | 23 to 30 s | Cut to game time 0:00: the Town Center and three villagers. The panel slides in from the right and its villager count lights up. | I4 |

- **Music and sound.** Energetic, in the style the channel's intros already use (see `apps/video/build_campaign_intro.py` and `apps/video/extract_intro_music.py` for how earlier intros were built). A hit on each cut, and one on the title.
- **Pace.** Six to eight cuts in the first 16 seconds. Each clip plays at the speed it was recorded; the energy comes from the cutting, not from speeding footage up.
- **Clean.** The same rules as the game section: no UI, no player names, no notification text.
- **Emotion.** I1 ends on an excited line; let the picture land its hardest cut on that sentence.
- Show the intro to the owner together with the sample.

## The panel and the callouts

`OVERLAY_SPEC.md` describes both. In short:

- **The panel.** The villager count is the biggest number. The Town Center queue is the spine: each villager by number and where it goes, Loom, the age-up with its progress. Everything else (buildings and who builds them, militia, upgrades, archers, villagers moved between resources) appears beside it at its time. Underneath, villagers per resource.
- **The callouts.** Each spoken line names the panel rows to light up and the things to mark in the picture (`panel`, `world` and `stamp` in the narration file). Voice, hint caption, lit rows and markers start together and end together.

## The voice

- **Script:** `NARRATION_SCRIPT.md` (readable) and `data/narration_516981613.json` (the source: cues in game time, emotion tags, the hint and callouts for each line, and the fact each line rests on).
- **Approval.** This is the second draft, rewritten to the owner's notes. `docs/video-production/LONG_FORM_APPROVED_WORKFLOW.md` says to review the wording with the owner before synthesizing narration. Voice nothing until the owner tells you this wording is approved. If the owner changes a line, edit the JSON and run `python tools/narration_table.py data/narration_516981613.json NARRATION_SCRIPT.md`; it checks timing, the emotion tags and the owner's wording rules.
- **Engines:** the local setup already decided in `docs/video-production/RANKING_NARRATION_AND_KITING.md`. Chatterbox speaks the lines (`apps/video/tts_local.py`, the reference voice and settings recorded there). Names that Chatterbox gets wrong go through Kokoro with phoneme overrides and are re-voiced onto the same reference with `ChatterboxVC`.
- **Emotion is required.** The script uses the chunk markup from section 2 of the narration notes: `{excited}…{/}`, `{surprised}…{/}`, `{serious}…{/}`. That markup is listed there as still to implement in `tts_local.py`; implement it for this video. Tagged sentences in this script: I1, G10, G12, G13, G16, G17, G19 (two), G23, G27, O2. Untagged text should still sound like a person enjoying the game, not a reader; if the plain setting sounds flat, raise it and tell the owner what you used.
- **Which voice:** not decided by the owner for this series. The default assumed here is the narrator already chosen for the ranking videos. Ask the owner if in doubt, and do not use a retired voice or swap narrators silently.
- **Pronunciation reel first.** None of this script's words are in `apps/video/pronunciations.json`. Voice a short reel of: Ethiopians, Ethiopian, men-at-arms, militia, Loom, Feudal Age, Castle Age, Double-Bit Axe, Fletching, palisade, lumber camp, elk, skirmishers. Listen, and add only the ones that fail.
- **Hyphens.** The narration notes say Chatterbox can read a hyphen as a pause. If the reel shows that, voice a copy of each line with hyphens replaced by spaces ("men at arms", "Double Bit Axe", "high level"). The on-screen text keeps the hyphens.
- **The animal.** On this map the two animals lured to the Town Center are elk (unit type 2737 in the stream). Check what is on screen before voicing G02, G04, G05, G07 and G11.
- **Placement.** A game line starts when the game clock reaches its cue. If a voiced line turns out longer than estimated and would run into the next cue, shorten the pause, not the footage.
- **Mix.** Game sound stays, quiet under the voice, as the long-form videos already do.

## Ending

Lines O1 to O3 over the last picture of the base with the ten archers, then the channel's usual ending card. O3 is the "stay tuned for more hints" line the owner asked for. The approved long-form sequence in `LONG_FORM_APPROVED_WORKFLOW.md` is written for unit battles (campaign page, box reveal, battle); this video does not have those parts. Keep the rules that still apply: original speed, wording approved before voice, the usual ending.

## Files in this folder

| File | What it holds |
|---|---|
| `replay/*.aoe2record` | The two replay files. |
| `data/build_order_516981613.json` | Everything the panel draws. Keys below. |
| `data/camera_plan_516981613.json` | Landmarks in tiles, the two views, the shot list and which view is on screen when. |
| `data/narration_516981613.json` | Spoken lines with cues, emotion tags, on-screen hints, callouts and the fact behind each line. |
| `data/benchmarks_225_games.json` | Background only: what 225 games usually do at each step. Not spoken, not shown. |
| `NARRATION_SCRIPT.md` | The script as a table, with its checks. Generated. |
| `OVERLAY_SPEC.md` | The panel and the callouts. |
| `STATUS.md` | Progress and questions, kept by the recording PC. |
| `tools/extract_build_order.py` | Wrote the build-order files from the analysis PC's per-game recordings. Those recordings are not in git, so it cannot be rerun on the recording PC. |
| `tools/narration_table.py` | Rebuilds `NARRATION_SCRIPT.md` and checks the script. |
| `tools/reference/` | The analysis PC's replay loader, for reference. |

**Keys in `build_order_<id>.json`.** Times are game seconds; positions are game tiles as the stream reports them; counts are sampled every 5 seconds.

| Key | Content |
|---|---|
| `pov`, `opponent`, `ages`, `game` | Player numbers, civilizations, Town Center tiles, Feudal click and arrival, Castle click. |
| `tc_queue` | Each Town Center item in order: villagers with their number `n`, `start_s`, `done_s`, `first_job`, and `first_build` with `then_job` when the villager's first act is a building; Loom and the age-ups with `clicked_s`. |
| `tc_idle` | Every gap of a second or more in the Town Center queue. |
| `production` | The other buildings' queues: militia and the Man-at-Arms upgrade, archers, Double-Bit Axe, Fletching. |
| `range_units` | Archers in order, 1 to 13, with paid, start and done times and which range made them. |
| `buildings` | Name, tile, `placed_s`, `built_s` and `built_by` (villager numbers). `walls` lists wall and gate pieces. |
| `villagers` | Number, unit id, birth, first job, first building, death. |
| `lures` | The two elk: where they stood, first hit, death, and which villager lured each. |
| `villager_moves` | Villagers changing resource, grouped: time, how many, from, to, which villagers, where. `kind` is `move` for a real re-tasking and `town_centre_food` for switches between sheep and elk. |
| `villager_jobs` | Each villager's job changes, for anything the grouped list does not answer. |
| `counts` | Every 5 seconds: villagers, military, population, farms, villagers per job, bank, villagers and military lost, and the opponent's villagers and military. Job names: `herd` is sheep, `hunt` is elk, `none` is idle or walking. |
| `army` | The three militia: when they set off, left, arrived; first hits and kills with tiles; deaths; position and hit points every 5 seconds. |
| `other_military` | The scout and each archer: birth, death, path. |

## Order of work

1. **Check the build** (188329) and that the primary replay loads and plays to 17:20. If it does not, stop and report.
2. **Confirm with the owner that the script wording is approved.** Recording, panel and intro picture work do not wait for this; voice does.
3. **Sample first: the intro sequence, then game time 6:30 to 9:40** (about 110 seconds of video). The stretch covers the Feudal click, the villager moves, the militia leaving, Feudal Age, both upgrades and the range, so it exercises the home view, the cut to the militia, the panel in its busiest stretch, three excited lines and the callouts for G10 to G15. Show it to the owner before recording the rest.
4. **Record both views** for the whole range, with telemetry.
5. **Build the panel and the callouts** from the data and lay them over the picture by game time.
6. **Voice** the approved lines with their emotion tags, place them by cue, add the hint captions.
7. **Ending, assemble.** Give the owner the file. Do not upload.

## Checks before calling it done

| Check | Expected |
|---|---|
| Panel at 6:51 | 18 villagers: 12 food, 5 wood, 1 building. Stamp "FEUDAL AGE CLICK: 18 VILLAGERS". |
| Panel at 9:01 | Feudal Age, reached 9:01. 18 villagers: 8 food, 8 wood, 2 gold. |
| Panel at 12:00 | 25 villagers: 6 food, 11 wood, 6 gold, 2 building. 1 farm. |
| Panel at 16:31 | Archer 10 of 10. 34 villagers, 9 farms. |
| Every spoken line | Its panel rows are lit and its markers are on the right things while it plays, and its hint caption is up. |
| Picture at 9:52 | The first villager kill is on screen. |
| Picture at 8:25 and 9:00 | No notification text, no player name. |
| Whole video | No player name, no HUD, no cursor. No "usual", "median" or other comparison on screen or in the voice. Panel clock equals game time from the stream. |
| Voice | Every line starts within one second of video of its cue; no two lines overlap; the tagged sentences sound different from the plain ones. |

## Rules that apply

- **No AI-made label.** Do not add an "AI-made" or "AI-generated" designation or enable the altered-content setting on this video unless the owner asks for it for this video (`docs/video-production/YOUTUBE_DESIGNATION_RULE.md`).
- **No upload or publishing** without the owner asking.
- **Branches.** Work on this branch, `build-order-analysis`. Never commit to or push `main`; do not push `staging` for this work.
- **Storage.** Follow `docs/video-production/MEDIA_STORAGE_RULE.md`. Delete nothing that is not yours.
- **This repository is public.** Keep player names, account ids and local user paths out of anything committed.

## Reporting back

- Keep `STATUS.md` current and push it with your commits to `build-order-analysis`. The analysis session reads it by fetching.
- Questions about the data, the script or the choice of game go under "Questions for the analysis session" in `STATUS.md`. The analysis session answers by committing to the same branch, so pull before each push.
- If something in the data looks wrong against the picture (a time, a villager's job), trust the picture, note the difference in `STATUS.md`, and carry on.

## Not verified by the analysis session

- Moving the camera during a replay, and capturing replay video at all on a Windows PC.
- That the no-UI mod hides the age-up notifications and every player name.
- That the replay's normal speed gives exactly 1.7 game seconds per second on the recording PC (the stream will show it).
- Chatterbox and Kokoro on the recording PC, how they say this script's words, and the emotion markup, which is not implemented yet.
- The alternate game beyond its data file: it has no script and no camera plan.
