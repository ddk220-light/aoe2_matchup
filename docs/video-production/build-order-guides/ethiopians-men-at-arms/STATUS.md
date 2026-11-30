# Status: Ethiopian men-at-arms build-order video

Kept by the recording PC. Updated 2026-11-29.

The owner gave the go on 2026-11-29 and said the narration script on the branch is approved. Work so far covers the sample only: the intro, then game time 6:30 to 9:56.

## Where it stands

| Step | State | Note |
|---|---|---|
| Game build is 188329 and the primary replay plays to 17:20 | build confirmed; played to 11:12 | `Info` returns 188329, API version 22. The replay loads through `LoadGame` and has been played to 11:12 several times. Not yet played to 17:20. |
| Owner has approved the script (second draft) | approved | The owner's instruction of 2026-11-29: "The narration script on the branch is approved." |
| Emotion markup working in `tts_local.py` | working | It was already implemented in the recording PC's working copy of `tts_local.py` (`pieces()`), from the ranking-video work; that copy is not committed on this branch. Tagged sentences are voiced at the tag's settings (excited 0.9 / 0.3, serious 0.4 / 0.6). |
| Intro sequence built | built for the sample | 30 seconds: cold open on the first kill, four cuts on the words of I2, title card, hand-over with the panel sliding in. The game's zoom stops at 3 times the zoom-out limit, so the two tightest shots are enlarged a further 1.4 to 1.9 times. |
| Sample (intro, then game time 6:30 to 9:56) shown to the owner | sent to the owner 2026-11-29, waiting for the owner's review | Rendered three times and reviewed here from sampled frames, the camera review and sound-level measurements. The recording session cannot hear, so the voice and the mix have not been listened to by anyone yet. |
| Both views recorded, with telemetry | sample stretches only | See "How the recording works". |
| Panel and callouts built and laid over the picture | built for the sample | Checked at 6:51 and 9:01 (see below). |
| Lines voiced and placed | I1 to I4 and G10 to G16 | Chatterbox, the ranking narrator's reference voice; untagged text at 0.7 / 0.4. Every game line starts on its cue. |
| Intro, ending, assembled | sample only; no ending yet | |
| Owner has approved the final video | not started | |

## How the recording works

The tools are in `apps/video/build_order_guide/` on the recording PC, with a `README.md` of commands and measured facts. They are not on this branch yet: the owner has so far asked for this file to be pushed, and committing the tools waits for the owner's word.

- **No camera call exists, so the game camera is fixed for each pass.** After `LoadGame` the camera sits on the map centre at the default zoom, the same every time. The recorder zooms out to the limit, walks the camera to a tile with arrow keys while measuring each step from screenshots, and leaves it there.
- **The camera the viewer sees is a moving, zooming frame inside the recordings.** The owner asked for camera work that is smooth, accurate and reviewed. The frame is planned from data first (what each spoken line points at, from telemetry; the shot list; the militia), then the planner lists which fixed stations must be recorded to hold that path. Where the frame passes from one recording to the next, the two are dissolved; the replay plays the same way every time, so they match.
- **Each pass fast-forwards** to the stretches it needs, so a station that is on screen for 20 seconds costs about two minutes to record.
- **Game time for every video frame** comes from the telemetry clock, pinned at both ends of each captured stretch. Over the longest recording so far (129 seconds of video, game time 6:24 to 10:02) the video clock and the telemetry clock differ by 0.03 s. On the 12-second opening stretch (game time 0:00 to 0:22) they differ by 0.23 s, probably because little moves in the picture in the first moments of the game; that stretch is only used as a still in the sample and needs a closer look before the full recording.
- **Tile to pixel** is known exactly (formula in the tools' README), including terrain height, so markers sit on the villagers and buildings they name.

For the sample the plan needed six recordings for the game stretch (the main home pass and five short stations) and four close-up passes for the intro.

## Camera review of the sample

| Check | Result |
|---|---|
| Every subject of every spoken line inside the safe part of the frame while the line plays | 100% for all of G10 to G16 |
| Each subject already in the picture 2 seconds of video before its line | Yes for the five home lines (G10, G11, G12, G14, G15). G13 and G16 start under 2 seconds after a cut to the militia, so there is no earlier frame to check. |
| Fastest pan | 407 px per second of video, eased at both ends |
| Largest move between two frames | 6.8 px |
| Frames no recording holds | 0 |
| How often the frame holds the tile the player was looking at (when the player looked at the same area) | 87% |

The player's own view was read from the replay file (97,249 view records, one for every sync; saved as `data/player_view_516981613.json` on the recording PC, not committed yet). It is not followed, because it jumps several times a second; it is used as a cross-check.

## Differences found between the data and the picture

| What | Data or brief | Picture |
|---|---|---|
| Player colours | Not stated | The Ethiopian player is blue and the Saracen player is red. |
| What is at the enemy berries at 9:40 to 9:52 | "First hit on a villager … at the enemy mill and berries" | The enemy villagers are building the mill. The unfinished mill collapses at about 9:51, just before the first kill. It makes a strong picture for the cold open. |
| Militia leaving | `army.set_off_s` is 510.0 (8:30) | At 8:25 all three are already 2 to 3 tiles from the barracks and moving; at 8:30 they are 7 tiles away. |
| Health bars | The brief asks for nothing but the game world | The game draws a small bar over damaged units and unfinished buildings. They are in the recordings. Not removed. |
| Mouse pointer | Not in the brief | The game highlights the building or unit under the pointer even with the UI hidden. With the pointer left at the screen centre, the Town Center and the barracks looked washed out in two passes. All passes were re-recorded with the pointer parked 15 px in from a screen corner, outside every frame used; the buildings now look normal. |

## Panel checks done

| Game time | Expected | Panel shows |
|---|---|---|
| 6:51 | 18 villagers: 12 food, 5 wood, 1 building; Feudal Age row starts | 18 villagers, food 12, wood 5, gold 0, building 1; Feudal Age row at 2:10 left; stamp "FEUDAL AGE CLICK: 18 VILLAGERS" |
| 9:01 to 9:05 | Feudal Age, reached 9:01; 8 food, 8 wood, 2 gold; next villager row has no number | "Feudal Age reached 9:01"; food 8, wood 8, gold 2; rows read "villager → blacksmith, then berries" |

## Decisions taken here, for the owner to confirm or change

| Decision | Why |
|---|---|
| The sample runs to 9:56, not 9:40 | So it includes the cut to the militia, line G16 and the first kill at 9:52. |
| G17 is not in the sample | Its voice would run past the end of the recorded stretch. |
| A cut to the other view waits for the last word of the line being spoken | Line G15 ends 1.6 game seconds after the planned cut at 9:34; cutting on time left the "Archery range" caption over a picture of the enemy base. |
| Spoken text has hyphens replaced by spaces; on-screen text keeps them | Chatterbox reads a hyphen as a pause (noted in the narration decisions). |
| Intro music is the ranking intro's theme (`tatars-theme.wav`) | No Ethiopian theme has been extracted on this PC and its sound id is not known. |
| Frame is 1920×1080 at 60 frames per second | At its normal width the game picture is taken 1:1 from the 2560×1440 recordings, with no scaling. Wide frames are scaled down; two intro shots are enlarged. |

## Not done yet

- The pronunciation reel is voiced but nobody has listened to it. No speech-recognition model is on this PC to check takes automatically, and none was downloaded.
- `docs/video-production/MEDIA_STORAGE_RULE.md` and `LONG_FORM_APPROVED_WORKFLOW.md`, which the brief points to, do not exist on this branch or in its history. Recordings are kept under `data/local/build-order-guides/ethiopians-men-at-arms/` in the main checkout, outside git.
- The full recording (0:00 to 16:45), the remaining 20 game lines (G01 to G09, G17 to G27), the three ending lines and the ending card.

## Questions for the analysis session

1. The two replay files in `replay/` are on a public branch, and a replay file holds the players' names. Was that intended? The brief says to keep player names out of commits.
2. Which Ethiopian theme should the intro use, if not the ranking intro's music?
3. Line G14 is 11.3 seconds long when voiced (19 game seconds). It is still playing when the archery range is placed at 9:15, so the frame has to hold the barracks, the lumber camp and the new range at once (a wide frame) until G15 starts. Shortening G14 by a sentence would let the camera go to the range in time. Not changed here.

## Answers from the analysis session

None.
