"""Check the narration timing and write NARRATION_SCRIPT.md from data/narration_<id>.json.

    python narration_table.py data/narration_516981613.json NARRATION_SCRIPT.md

A game line starts when the game clock reaches its cue. The check estimates how long each line
takes to say and flags a line that would still be running when the next one is due.
"""
import json
import sys


def secs(mmss):
    m, s = mmss.split(":")
    return int(m) * 60 + int(s)


def mmss(s):
    return "%d:%02d" % (int(s) // 60, int(s) % 60)


def main():
    src, out = sys.argv[1], sys.argv[2]
    d = json.load(open(src, encoding="utf-8"))
    rate = d["timing"]["assumed_words_per_second"]
    speed = d["timing"]["game_seconds_per_video_second"]
    L = ["# Narration script: Ethiopian men-at-arms build order (match %d)" % d["match_id"], "",
         "**Status: draft. Not approved. No line is to be voiced until the owner approves the wording.**", "",
         "This file is written by `tools/narration_table.py` from `data/narration_%d.json`. Edit the JSON, then run the tool again." % d["match_id"], "",
         "Game lines start when the game clock reaches the cue. The footage runs at the speed the game was played, "
         "%.1f game seconds for each second of video, so a line of 26 words (about 10 seconds of speech) covers about 17 seconds of game time." % speed, "",
         d["word_note"], "", "## Intro (before the game clock starts)", ""]
    for x in d["intro"]:
        L.append("- **%s** %s" % (x["id"], x["text"]))
    L += ["", "## During the game", "", "| Line | Cue (game time) | Ends about | On-screen hint | Spoken words | What it is based on |", "|---|---|---|---|---|---|"]
    total_words, problems = 0, []
    game = d["game"]
    for i, x in enumerate(game):
        words = len(x["text"].split())
        total_words += words
        start = secs(x["cue_game"])
        end = start + words / rate * speed
        if i + 1 < len(game) and end > secs(game[i + 1]["cue_game"]):
            problems.append("%s runs to %s, but %s is due at %s" % (x["id"], mmss(end), game[i + 1]["id"], game[i + 1]["cue_game"]))
        L.append("| %s | %s | %s | %s | %s | %s |" % (x["id"], x["cue_game"], mmss(end), x["hint"], x["text"], x["fact"]))
    L += ["", "## Ending (after the game footage)", ""]
    for x in d["outro"]:
        L.append("- **%s** %s" % (x["id"], x["text"]))
    last = secs(game[-1]["cue_game"])
    talk_video = total_words / rate
    L += ["", "## Timing check", "",
          "- %d game lines, %d words: about %d seconds of speech over about %d seconds of footage (%d%% of the time)." % (
              len(game), total_words, round(talk_video), round(last / speed), round(100 * talk_video / (last / speed))),
          "- Intro: %d words, about %d seconds. Ending: %d words, about %d seconds." % (
              sum(len(x["text"].split()) for x in d["intro"]), round(sum(len(x["text"].split()) for x in d["intro"]) / rate),
              sum(len(x["text"].split()) for x in d["outro"]), round(sum(len(x["text"].split()) for x in d["outro"]) / rate)),
          "- Lines that would overlap the next one at %.1f words per second: %s" % (rate, "; ".join(problems) if problems else "none.")]
    open(out, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("wrote", out, "| lines", len(game), "| words", total_words, "| overlaps:", problems or "none")


if __name__ == "__main__":
    main()
