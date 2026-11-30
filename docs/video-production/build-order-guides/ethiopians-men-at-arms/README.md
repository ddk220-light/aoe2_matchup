# Ethiopian men-at-arms build-order guide: hand-off to the recording PC

Written 2026-11-29 by the analysis session. This folder is everything the recording PC (Starlight) needs to record one game, build a build-order panel over it, voice it and assemble the video. Read this file first, then `OVERLAY_SPEC.md` and `NARRATION_SCRIPT.md`.

## Who does what

| Who | Does |
|---|---|
| Analysis session (wrote this) | Chose the game, extracted its build order, wrote the script and this brief. Does no recording. |
| Recording PC (Starlight) | Records the replay, builds the panel, voices the script, assembles the video. |
| Owner | Approves the script wording before any voice is made, reviews the sample, approves the final video, decides on any upload. |

## What to make

One landscape video that teaches the opening by following a single real game.

| Part | Content | Length |
|---|---|---|
| Intro | Title and three spoken lines (I1 to I3) over highlights of this game | about 25 seconds |
| The game | Game time 0:00 to 16:45, at the speed it was played. Build-order panel on the right, spoken hints, short on-screen hint captions | about 9 minutes 50 seconds |
| Optional tail | Game time 16:45 to 17:15, to show the Castle Age click at 17:10 | about 18 seconds |
| Ending | Two spoken lines (O1, O2: recap, then "stay tuned for more hints"), then the channel's usual ending | about 20 seconds plus the ending |

- **Speed.** The footage keeps the speed the game was played at: 1.7 game seconds for each second of video. Do not speed up or slow down any part.
- **Frame.** 1920×1080 or larger, at the frame rate the long-form videos already use. The panel takes the right 440 pixels; the game picture fills the left 1480×1080.
- **The owner's own words for the brief:** "a build order guide for [men-at-arms] opening with Ethiopians, just until … after you click feudal age, and then the [men-at-arms] reach the enemy, and you have archery range up, and then you make like 10 units on the archery range"; "hints on what you should be doing … while the camera is panning and moving across the board"; "voice over using a local model"; "build an intro, and then say like stay tuned for more hints".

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

**Why the primary.** Of 225 recorded games, seven met the recipe: three militia, a villager kill by 12:00, archers afterwards, some of the group alive at 13:00, ahead in resources gathered at 18:00. This one has step times closest to the medians. Its lead over the opponent in resources gathered was +270 at 12:00, +570 at 15:00 and +892 at 18:00, and it lost no villagers by 17:00.

**Where it is not typical.** The script says so where it matters.

| Step | This game | Usual (median of 225) |
|---|---|---|
| Mining camp | 5:07 | 7:41 |
| Barracks | 6:24 | 5:29 |
| Blacksmith | 9:35 | 12:48 |
| Villagers on gold at 12:00 | 6 | 3 |
| Town Center idle, Dark Age / Feudal Age | 11 s / 65 s | 2 s / 41 s |
| Own scout | Lost at 8:48 in the enemy base | not measured |
| First four archers | Sent forward, all lost by 15:16 | not measured |

**Game version.** A replay only plays on the game build it was recorded on. Both files are from build 188329 (live since 2026-10-27). Before anything else, read the running game's build (`Info` on the game API returns `gameVersion`). If it is not 188329, stop and report: both replays are dead and the analysis session must pick a newer game.

**Player names.** These are real ranked games. The owner asked that player names are not shown. They are left out of every file in this folder on purpose; the panel says "Ethiopians" and "Saracens". The replay file itself contains them, so the game will draw them unless hidden (see below).

## Recording requirements

The recording PC already has the no-UI mod, enhanced graphics and capture set up; use that setup. What the picture must satisfy:

1. **Nothing but the game world.** No HUD, score list, mini-map, replay control bar, cursor, selection circle or menu. The owner named the mod as the "no UI mod" (heard as "Spreezy"); the name is not verified here, so use the one already installed.
2. **No chat or notification text.** The game prints "<player> advanced to the Feudal Age" with the player's name at 8:25 (opponent) and 9:01 (Ethiopians), and there is one more chat event later. Check those two moments in the capture. If any text shows, hide it in the game settings or blur that region.
3. **No player names anywhere**, including hover text, the end-of-game screen and the replay browser. Start capturing after the replay has loaded and stop before the game ends.
4. **Spectator view.** Fog of war off, perspective "all" (`SetFogOfWar(false)`, `SetPerspective(0)`). This is the analysis session's call, for a clear picture of both bases; say so if the owner prefers the Ethiopian player's own view.
5. **As-played speed** from 0:00 to at least 17:20 game time (`SetGameSpeed` value 1; see the reference script).
6. **Telemetry with every pass.** Record the game's `Frames` stream next to the video, as the existing capture stack does. The panel and the voice cues are placed by game time, and game time must come from the stream, not from the wall clock.
7. **Two views of the same game** (`data/camera_plan_516981613.json`): the home base for the whole game, and the three militia from 8:20 to 13:30. A replay plays the same way every time, so this can be two passes, or one wide capture per area with a moving crop. Capture larger than the final frame if the crop needs it.
8. **Raw files** go where `docs/video-production/MEDIA_STORAGE_RULE.md` says. No video or audio in git.

**Loading the replay without clicks.** The analysis PC loaded these files through the game's API (`aoe2x/grpc`, service `/cade_api.rpc.CadeRemote/` on `[::1]:4341`). `tools/reference/record_replay.py` and `rec_one.py` are the scripts it used, copied as they were; `pyenv.py` holds that PC's paths and must be changed. What they do:

| Call | Request | Note |
|---|---|---|
| `LoadGame` | `loadReplay` (field 2) holding `filePath` (field 1): the absolute path of the `.aoe2record` | Layout found by trial on API version 22; it is not in the repo's `cade_api.proto`. An empty reply means it loaded. The file was first copied into the profile's `savegame` folder. |
| `SetGameSpeed` | `speed` (field 1): 1 = as played, 2 = 4×, 3 = 8× | Also found by trial. |
| `SetFogOfWar`, `SetPerspective`, `Pause`, `Info`, `Frames` | As in `cade_api.proto` | |

**Camera.** No camera call is known in this API. The analysis PC never moved the camera or captured video of a replay; it only read the data stream. Three ways to get the shots, none tested: a wide fixed capture per area with a moving crop worked out from tile positions (the project already does this for battles: `apps/video/overlay/battle_camera.py`, `apps/video/SHORTS_CAMERA.md`); moving the in-game camera by keyboard or mini-map input before hiding the UI; or following a selected unit. Whichever is used, the test is the shot list: each `show` in the camera plan is in the picture two to three seconds of video before its time.

## The panel

`OVERLAY_SPEC.md` describes it. In one line: the Town Center queue is the spine (which villager, where it goes, Loom, the age-up, idle gaps); everything else (buildings and who builds them, militia, upgrades, archers, villagers moved between resources) appears beside it at its time; underneath, villagers per resource and this game's time for the step against the usual time.

## The voice

- **Script:** `NARRATION_SCRIPT.md` (readable) and `data/narration_516981613.json` (the source; cues in game time, a short on-screen hint for each line, and the fact each line rests on).
- **Approval first.** The script is a draft. `docs/video-production/LONG_FORM_APPROVED_WORKFLOW.md` says to review the wording with the owner before synthesizing narration. Voice nothing, not even for the sample, until the owner says the script is approved. If the owner changes a line, edit the JSON and run `python tools/narration_table.py data/narration_516981613.json NARRATION_SCRIPT.md`; it also checks that no line runs into the next.
- **Engines:** the local setup already decided in `docs/video-production/RANKING_NARRATION_AND_KITING.md`. Chatterbox speaks the lines (`apps/video/tts_local.py`, the reference voice and settings recorded there). Names that Chatterbox gets wrong go through Kokoro with phoneme overrides and are re-voiced onto the same reference with `ChatterboxVC`.
- **Which voice:** not decided by the owner for this series. The default assumed here is the narrator already chosen for the ranking videos. Ask the owner if in doubt, and do not use a retired voice or swap narrators silently.
- **Pronunciation reel first.** None of this script's words are in `apps/video/pronunciations.json`. Voice a short reel of: Ethiopians, Saracens, men-at-arms, Man-at-Arms, militia, Loom, Feudal Age, Castle Age, Double-Bit Axe, Fletching, palisade, lumber camp, elk, Arabia. Listen, and add only the ones that fail.
- **Hyphens.** The narration notes say Chatterbox can read a hyphen as a pause. If the reel shows that, voice a copy of each line with hyphens replaced by spaces ("men at arms", "Double Bit Axe", "nine fifteen", "twenty five"). The on-screen text keeps the hyphens.
- **Emotion tags.** If the `{excited}…{/}` markup from the narration notes is implemented, it suits G16 ("First villager down, at nine-fifty.") and G26 ("And that is the tenth archer, at sixteen-thirty."). Everything else is plain.
- **The animal.** On this map the two animals lured to the Town Center are elk (unit type 2737 in the stream). Check what is on screen before voicing G02, G04, G07 and G10.
- **Placement.** A game line starts when the game clock reaches its cue. If a voiced line turns out longer than estimated and would run into the next cue, shorten the pause, not the footage.
- **Mix.** Game sound stays, quiet under the voice, as the long-form videos already do.

## Intro and ending

- **Intro:** the title "Ethiopians: men-at-arms into archers" and lines I1 to I3. Picture: four or five short clips from this same capture (the Feudal click, the militia leaving, the first kill at 9:52, the range, the tenth archer). No panel during the intro.
- **Ending:** lines O1 and O2 over the last picture of the base, then the channel's usual ending card. O2 is the "stay tuned for more hints" line the owner asked for.
- The approved long-form sequence in `LONG_FORM_APPROVED_WORKFLOW.md` is written for unit battles (campaign page, box reveal, battle). This video does not have those parts; keep its rules that still apply (original speed, wording approved before voice, the usual ending).

## Files in this folder

| File | What it holds |
|---|---|
| `replay/*.aoe2record` | The two replay files. |
| `data/build_order_516981613.json` | Everything the panel draws. Keys below. |
| `data/camera_plan_516981613.json` | Landmarks in tiles, the two views, the shot list and which view is on screen when. |
| `data/narration_516981613.json` | Spoken lines with cues, on-screen hints and the fact behind each line. |
| `data/benchmarks_225_games.json` | The usual time or count for each step, from 225 games, next to this game's value. |
| `NARRATION_SCRIPT.md` | The script as a table, with a timing check. Generated. |
| `OVERLAY_SPEC.md` | The panel. |
| `STATUS.md` | Progress and questions, kept by the recording PC. |
| `tools/extract_build_order.py` | Wrote the build-order files from the analysis PC's per-game recordings. Those recordings are not in git, so it cannot be rerun on the recording PC. |
| `tools/narration_table.py` | Rebuilds `NARRATION_SCRIPT.md` and checks line timing. |
| `tools/reference/` | The analysis PC's replay loader, for reference. |

**Keys in `build_order_<id>.json`.** Times are game seconds; positions are game tiles as the stream reports them; counts are sampled every 5 seconds.

| Key | Content |
|---|---|
| `pov`, `opponent`, `ages`, `game` | Player numbers, civilizations, Town Center tiles, Feudal click and arrival, Castle click. |
| `tc_queue` | Each Town Center item in order: villagers with their number, `start_s`, `done_s` and `first_job`; Loom and the age-ups with `clicked_s`. Villager numbers count the three starting villagers as 1 to 3. |
| `tc_idle` | Every gap of a second or more in the Town Center queue. |
| `production` | The other buildings' queues: militia and the Man-at-Arms upgrade, archers, Double-Bit Axe, Fletching. |
| `range_units` | Archers in order, 1 to 13, with paid, start and done times and which range made them. |
| `buildings` | Name, tile, `placed_s`, `built_s` and `built_by` (villager numbers). `walls` lists wall and gate pieces. |
| `villagers` | Number, birth, first job, death. |
| `villager_moves` | Villagers changing resource, grouped: time, how many, from, to, which villagers, where. `kind` is `move` for a real re-tasking and `town_centre_food` for switches between sheep and the lured animal. |
| `villager_jobs` | Each villager's job changes, for anything the grouped list does not answer. |
| `counts` | Every 5 seconds: villagers, military, population, farms, villagers per job, bank, villagers and military lost, and the opponent's villagers and military. Job names: `herd` is sheep, `hunt` is the lured animal, `none` is idle or walking. |
| `army` | The three militia: when they set off, left, arrived; first hits and kills with tiles; deaths; position and hit points every 5 seconds. |
| `other_military` | The scout and each archer: birth, death, path. |
| `lead` | Resources gathered minus the opponent's at 10:00, 12:00, 15:00 and 17:00. |

## Order of work

1. **Check the build** (188329) and that the primary replay loads and plays to 17:20. If it does not, stop and report.
2. **Ask the owner whether the script is approved.** Recording and panel work do not wait for this; voice does.
3. **Sample first: game time 6:30 to 9:40** (about 110 seconds of video). It covers the Feudal click, the villager moves, the militia leaving, Feudal Age, both upgrades and the range, so it exercises the home view, the cut to the militia, the panel in its busiest stretch and, once approved, lines G09 to G14. Show it to the owner before recording the rest.
4. **Record both views** for the whole range, with telemetry.
5. **Build the panel** from the data and lay it over the picture by game time.
6. **Voice** the approved lines, place them by cue, add the hint captions.
7. **Intro, ending, assemble.** Give the owner the file. Do not upload.

## Checks before calling it done

| Check | Expected |
|---|---|
| Panel at 6:51 | 18 villagers: 12 food, 5 wood, 1 building. Feudal Age starts. |
| Panel at 9:01 | 18 villagers: 8 food, 8 wood, 2 gold. Villager 19 starts. |
| Panel at 12:00 | 25 villagers: 6 food, 11 wood, 6 gold, 2 building. 1 farm. |
| Panel at 16:31 | Archer 10 of 10. 34 villagers, 9 farms. |
| Picture at 9:52 | The first villager kill is on screen. |
| Picture at 8:25 and 9:01 | No notification text, no player name. |
| Whole video | No player name, no HUD, no cursor. Panel clock equals game time from the stream. |
| Voice | Every line starts within one second of video of its cue; no two lines overlap. |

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
- Chatterbox and Kokoro on the recording PC, and how they say this script's words.
- The alternate game beyond its data file: it has no script and no camera plan.
