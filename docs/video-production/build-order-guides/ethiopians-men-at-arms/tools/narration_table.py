"""Check the narration and write NARRATION_SCRIPT.md from data/narration_<id>.json.

    python narration_table.py data/narration_516981613.json NARRATION_SCRIPT.md

A game line starts when the game clock reaches its cue. The check estimates how long each line
takes to say and flags a line that would still be running when the next one is due. It also
checks the emotion markup and the owner's wording rules.
"""
import json
import re
import sys

TAG = re.compile(r"\{(excited|surprised|serious)\}(.*?)\{/\}")
ANY_BRACE = re.compile(r"[{}]")
BANNED = ("most players", "usual", "usually", "on pace", "median", "average")


def secs(mmss):
    m, s = mmss.split(":")
    return int(m) * 60 + int(s)


def mmss(s):
    return "%d:%02d" % (int(s) // 60, int(s) % 60)


def plain(text):
    return TAG.sub(lambda m: m.group(2), text)


def shown(text):
    """Emotion tags as readable marks for the table."""
    return TAG.sub(lambda m: "*[%s]* %s" % (m.group(1), m.group(2)), text)


def check_line(x, after_click, problems):
    text = x["text"]
    spoken = plain(text)
    if ANY_BRACE.search(spoken):
        problems.append("%s: broken emotion tag" % x["id"])
    for m in TAG.finditer(text):
        if len(m.group(2).split()) < 4:
            problems.append("%s: tagged chunk under four words" % x["id"])
    if re.search(r"[:;]|\.\.\.", spoken):
        problems.append("%s: colon, semicolon or ellipsis in spoken text" % x["id"])
    low = spoken.lower()
    for b in BANNED:
        if b in low:
            problems.append("%s: compares with other players ('%s')" % (x["id"], b))
    if after_click and re.search(r"\bvillager (one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty)", low):
        problems.append("%s: villager number after the Feudal click" % x["id"])
    return spoken


def main():
    src, out = sys.argv[1], sys.argv[2]
    d = json.load(open(src, encoding="utf-8"))
    rate = d["timing"]["assumed_words_per_second"]
    speed = d["timing"]["game_seconds_per_video_second"]
    problems = []
    L = ["# Narration script: Ethiopian men-at-arms build order (match %d)" % d["match_id"], "",
         "**Status:** " + d["status"], "",
         "This file is written by `tools/narration_table.py` from `data/narration_%d.json`. Edit the JSON, then run the tool again." % d["match_id"], "",
         "## How it is written", ""]
    L += ["- " + s for s in d["style"]]
    L += ["", "Words in *[excited]*, *[surprised]* or *[serious]* mark the sentence that carries that emotion; in the JSON they are `{excited}...{/}` tags. "
          "Everything else is spoken plainly.", "",
          "Game lines start when the game clock reaches the cue. The footage runs at the speed the game was played, "
          "%.1f game seconds for each second of video." % speed, "", d["word_note"], "", "## Intro (over the intro sequence)", ""]
    for x in d["intro"]:
        check_line(x, False, problems)
        L.append("- **%s** %s" % (x["id"], shown(x["text"])))
    L += ["", "## During the game", "",
          "| Line | Cue | Ends about | Spoken words | On-screen hint | The overlay points at | Based on |", "|---|---|---|---|---|---|---|"]
    total_words = 0
    game = d["game"]
    click = secs("6:51")
    for i, x in enumerate(game):
        start = secs(x["cue_game"])
        spoken = check_line(x, start > click, problems)
        words = len(spoken.split())
        total_words += words
        end = start + words / rate * speed
        if i + 1 < len(game) and end > secs(game[i + 1]["cue_game"]):
            problems.append("%s runs to %s, but %s is due at %s" % (x["id"], mmss(end), game[i + 1]["id"], game[i + 1]["cue_game"]))
        marks = []
        for w in x.get("world", []):
            if "tile" in w:
                marks.append("%s at [%s, %s]" % (w.get("label", "marker"), w["tile"][0], w["tile"][1]))
            elif "villager" in w:
                marks.append("villager %s" % w["villager"])
            elif "units" in w:
                marks.append(w.get("label", "units"))
        points = "Panel: " + ", ".join("`%s`" % p for p in x.get("panel", []))
        if marks:
            points += ". Picture: " + "; ".join(marks)
        if x.get("stamp"):
            points += ". Stamp: " + x["stamp"]
        L.append("| %s | %s | %s | %s | %s | %s | %s |" % (x["id"], x["cue_game"], mmss(end), shown(x["text"]), x["hint"], points, x["fact"]))
    L += ["", "## Ending (after the game footage)", ""]
    for x in d["outro"]:
        check_line(x, False, problems)
        L.append("- **%s** %s" % (x["id"], shown(x["text"])))
    last = secs(game[-1]["cue_game"])
    talk_video = total_words / rate
    n_intro = sum(len(plain(x["text"]).split()) for x in d["intro"])
    n_outro = sum(len(plain(x["text"]).split()) for x in d["outro"])
    L += ["", "## Checks", "",
          "- %d game lines, %d words: about %d seconds of speech over about %d seconds of footage (%d%% of the time)." % (
              len(game), total_words, round(talk_video), round(last / speed), round(100 * talk_video / (last / speed))),
          "- Intro: %d words, about %d seconds. Ending: %d words, about %d seconds." % (n_intro, round(n_intro / rate), n_outro, round(n_outro / rate)),
          "- Checked: no line runs into the next at %.1f words per second; emotion tags are well formed; no comparison with other players; "
          "no villager number after the Feudal click; no colon, semicolon or ellipsis in spoken text." % rate,
          "- Problems found: %s" % ("; ".join(problems) if problems else "none.")]
    open(out, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    print("wrote", out, "| lines", len(game), "| words", total_words, "| problems:", problems or "none")


if __name__ == "__main__":
    main()
