"""Build-order timeline for one recorded game, for the build-order guide overlay.

Input: the per-game files written by the replay analysis (a game replayed in the client and
recorded over gRPC): <id>.econ.json.gz, <id>.detail.json, <id>.events.json, <id>.timeline.json,
<id>.branch.json.gz and <id>.summary.json, all in one folder.

Output: one JSON file with the Town Center queue, every other production queue, buildings,
villagers per job every 5 seconds, each villager's first job, moves between resources, the
opening army's path and fights, and the range units in order. Player names are left out on purpose.

    python extract_build_order.py <game_dir> <match_id> <out.json> [--end 1020]

All times are game seconds. All positions are game tiles, as the gRPC stream reports them.
"""
import argparse
import bisect
import gzip
import json
import os
from collections import defaultdict

START_VILLAGERS = 3
VILLAGER_TYPES = (83, 293)
# A villager's unit type changes with its task.
VILLAGER_JOB = {
    83: "idle", 293: "idle", 118: "build", 212: "build", 156: "repair", 222: "repair",
    120: "berries", 354: "berries", 122: "hunt", 216: "hunt", 123: "wood", 218: "wood",
    124: "stone", 220: "stone", 259: "farm", 214: "farm", 579: "gold", 581: "gold",
    592: "sheep", 590: "sheep", 56: "fish", 57: "fish",
}
RESOURCE_JOBS = ("sheep", "hunt", "berries", "farm", "wood", "gold", "stone", "fish")
TC_FOOD = ("sheep", "hunt")  # food eaten under the Town Center; moves between them are not re-tasking
UNIT = {83: ("Villager", 25), 293: ("Villager", 25), 74: ("Militia", 21), 75: ("Man-at-Arms", 21),
        4: ("Archer", 35), 7: ("Skirmisher", 22), 24: ("Crossbowman", 27), 93: ("Spearman", 22),
        448: ("Scout Cavalry", 30)}
TECH = {22: ("Loom", 25), 101: ("Feudal Age", 130), 102: ("Castle Age", 160), 202: ("Double-Bit Axe", 25),
        222: ("Man-at-Arms", 40), 199: ("Fletching", 30), 14: ("Horse Collar", 20), 55: ("Gold Mining", 30),
        100: ("Crossbowman", 35), 200: ("Bodkin Arrow", 35), 203: ("Bow Saw", 50), 211: ("Padded Archer Armor", 40),
        213: ("Wheelbarrow", 75), 67: ("Forging", 50), 74: ("Scale Mail Armor", 40), 197: ("Pikeman", 45)}
BUILDING = {"tc": "Town Center", "house": "House", "lumber_camp": "Lumber Camp", "mining_camp": "Mining Camp",
            "mill": "Mill", "barracks": "Barracks", "range": "Archery Range", "blacksmith": "Blacksmith",
            "stable": "Stable", "market": "Market", "farm": "Farm", "outpost": "Outpost", "tower": "Watch Tower",
            "gate": "Palisade Gate", "wall": "Palisade Wall", "dock": "Dock", "monastery": "Monastery",
            "siege_workshop": "Siege Workshop", "university": "University", "castle": "Castle"}
RANGE_UNITS = (4, 7, 24)


def load(folder, mid, name):
    path = os.path.join(folder, str(mid) + name)
    if name.endswith(".gz"):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            return json.load(fh)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def r1(x):
    return None if x is None else round(float(x), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("game_dir")
    ap.add_argument("match_id")
    ap.add_argument("out")
    ap.add_argument("--end", type=float, default=1020.0, help="last game second to include")
    a = ap.parse_args()
    mid, end = a.match_id, a.end

    econ = load(a.game_dir, mid, ".econ.json.gz")
    detail_all = load(a.game_dir, mid, ".detail.json")
    events = load(a.game_dir, mid, ".events.json")
    timeline = load(a.game_dir, mid, ".timeline.json")["timeline"]
    branch = load(a.game_dir, mid, ".branch.json.gz")
    summ = load(a.game_dir, mid, ".summary.json")["summaries"][0]

    me = str(summ["player"])
    opp = [k for k in econ["players"] if k != me][0]
    me_i, opp_i = int(me), int(opp)
    detail = detail_all[me]
    series = econ["p"][me]
    t_bins = econ["t"]
    n_bins = bisect.bisect_right(t_bins, end)
    first_seen = events["first_seen"]  # id -> [t_ms, type, player, class, x, y]

    def owner(uid):
        v = first_seen.get(str(uid))
        return None if v is None else v[2]

    builds = {b["id"]: b for b in econ["buildings"]}
    tc = next(b for b in econ["buildings"] if b["pl"] == me_i and b["kind"] == "tc")
    opp_tc = next(b for b in econ["buildings"] if b["pl"] == opp_i and b["kind"] == "tc")

    # ---- purchases (the ledger): [t_ms, player, kind, name, id, count, food, wood, stone, gold, paid, how]
    paid_units, paid_techs = defaultdict(list), {}
    for row in econ["ledger"]:
        if row[1] != me_i or row[10] is not True:
            continue
        if row[2] == "unit":
            for _ in range(int(row[5])):
                paid_units[row[4]].append(row[0] / 1000.0)
        elif row[2] == "tech":
            paid_techs.setdefault(row[4], row[0] / 1000.0)

    # ---- production queues, by building
    queues = defaultdict(list)
    for t_ms, pl, utype, bid, uid in econ["trained"]:
        if pl != me_i:
            continue
        name, dur = UNIT.get(utype, ("unit %d" % utype, None))
        done = t_ms / 1000.0
        queues[bid].append({"kind": "unit", "name": name, "unit_type": utype, "unit_id": uid,
                            "start_s": r1(done - dur) if dur else None, "done_s": r1(done)})
    for t_ms, pl, tech, bid in econ["researched"]:
        if pl != me_i:
            continue
        name, dur = TECH.get(tech, ("tech %d" % tech, None))
        done = t_ms / 1000.0
        queues[bid].append({"kind": "age" if tech in (101, 102, 103) else "tech", "name": name, "tech_id": tech,
                            "clicked_s": r1(paid_techs.get(tech)), "start_s": r1(done - dur) if dur else None,
                            "done_s": r1(done)})
    # an age-up or upgrade still in progress at the cut-off has no "researched" row yet
    for row in econ["ledger"]:
        if row[1] == me_i and row[2] == "tech" and row[10] is True:
            known = any(i.get("tech_id") == row[4] for q in queues.values() for i in q)
            if not known and row[4] in TECH:
                name, dur = TECH[row[4]]
                bid = tc["id"] if row[4] in (22, 101, 102, 213) else None
                if bid is not None:
                    queues[bid].append({"kind": "age" if row[4] in (101, 102) else "tech", "name": name, "tech_id": row[4],
                                        "clicked_s": r1(row[0] / 1000.0), "start_s": r1(row[0] / 1000.0),
                                        "done_s": r1(row[0] / 1000.0 + dur)})
    for q in queues.values():
        q.sort(key=lambda i: i["done_s"])

    # ---- villagers: number, birth, first job
    bo = {row[0]: row for row in detail.get("bo_villagers", [])}  # n -> [n, born_s, first_state, first_job, t_job]
    my_units = {u[0]: u for u in branch["units"] if u[1] == me_i}  # id -> [id, pl, kind, type, born_s, gone_s, ...]
    vil_ids = sorted((u[0] for u in my_units.values() if u[2] == "vil"), key=lambda i: (my_units[i][4], i))
    vil_no = {uid: n + 1 for n, uid in enumerate(vil_ids)}

    tracks = defaultdict(list)  # id -> [(t, job, x, y)]
    army_tracks = defaultdict(list)
    group = branch.get("group", {}).get(me, {})
    army_ids = list(group.get("ids", []))
    unknown_types = set()
    other_mil = {u[0]: u[2] for u in my_units.values() if u[2] != "vil" and u[0] not in army_ids}
    other_tracks = defaultdict(list)
    for s in timeline:
        t = s["t"] / 1000.0
        if t > end + 30:
            break
        for uid_s, u in s["units"].items():
            uid = int(uid_s)
            if uid in vil_no:
                job = VILLAGER_JOB.get(u[0])
                if job is None:
                    unknown_types.add(u[0])
                    job = "other"
                tracks[uid].append((t, job, u[2], u[3]))
            elif uid in army_ids:
                army_tracks[uid].append([r1(t), r1(u[2]), r1(u[3]), r1(u[4])])
            elif uid in other_mil and t <= end:
                other_tracks[uid].append([r1(t), r1(u[2]), r1(u[3]), r1(u[4])])

    first_job, moves = {}, []
    for uid, tr in tracks.items():
        cur = None
        for i, (t, job, x, y) in enumerate(tr):
            if job not in RESOURCE_JOBS or job == cur:
                continue
            if i + 1 < len(tr) and tr[i + 1][1] != job:
                continue  # a one-sample blip
            j = min(i + 2, len(tr) - 1)
            if cur is None:
                first_job[uid] = (t, job)
            elif t <= end:
                moves.append({"t_s": r1(t), "from": cur, "to": job, "unit_id": uid, "villager": vil_no[uid],
                              "x": r1(tr[j][2]), "y": r1(tr[j][3])})
            cur = job

    villagers = []
    for uid in vil_ids:
        n = vil_no[uid]
        born = my_units[uid][4]
        if born is not None and born > end:
            continue
        row = bo.get(n)
        job = row[3] if row and row[3] else (first_job.get(uid, (None, None))[1])
        villagers.append({"n": n, "unit_id": uid, "born_s": r1(born if born and born > 1 else 0.0),
                          "first_job": job, "first_job_s": r1(row[4]) if row and row[4] is not None else r1(first_job.get(uid, (None,))[0]),
                          "died_s": r1(my_units[uid][5])})

    # group moves made at about the same time from the same job to the same job
    moves.sort(key=lambda m: (m["from"], m["to"], m["t_s"]))
    grouped = []
    for m in moves:
        g = grouped[-1] if grouped else None
        if g and g["from"] == m["from"] and g["to"] == m["to"] and m["t_s"] - g["t_s"] <= 20:
            g["villagers"].append(m["villager"])
            g["_x"].append(m["x"])
            g["_y"].append(m["y"])
        else:
            grouped.append({"t_s": m["t_s"], "from": m["from"], "to": m["to"], "villagers": [m["villager"]],
                            "_x": [m["x"]], "_y": [m["y"]]})
    for g in grouped:
        g["n"] = len(g["villagers"])
        g["x"] = r1(sum(g.pop("_x")) / g["n"])
        g["y"] = r1(sum(g.pop("_y")) / g["n"])
        g["kind"] = "town_centre_food" if g["from"] in TC_FOOD and g["to"] in TC_FOOD else "move"
    grouped.sort(key=lambda g: g["t_s"])

    # ---- Town Center queue, with villager numbers and first jobs
    by_unit = {v["unit_id"]: v for v in villagers}
    tc_queue = []
    for item in queues.get(tc["id"], []):
        if item["start_s"] is not None and item["start_s"] > end:
            continue
        item = dict(item)
        if item["kind"] == "unit" and item["unit_type"] in VILLAGER_TYPES:
            v = by_unit.get(item["unit_id"])
            item = {"kind": "villager", "n": v["n"] if v else None, "start_s": item["start_s"], "done_s": item["done_s"],
                    "first_job": v["first_job"] if v else None, "unit_id": item["unit_id"]}
        tc_queue.append(item)
    tc_queue.sort(key=lambda i: i["start_s"])
    idle, prev = [], 0.0
    for item in tc_queue:
        if item["start_s"] - prev >= 1.0:
            idle.append({"start_s": r1(prev), "end_s": item["start_s"], "seconds": r1(item["start_s"] - prev)})
        prev = max(prev, item["done_s"])
    if end - prev >= 1.0:
        idle.append({"start_s": r1(prev), "end_s": r1(end), "seconds": r1(end - prev)})

    production = []
    for bid, q in queues.items():
        if bid == tc["id"]:
            continue
        b = builds.get(bid, {})
        items = [i for i in q if i["start_s"] is None or i["start_s"] <= end]
        if items:
            production.append({"building": BUILDING.get(b.get("kind"), b.get("kind")), "building_id": bid,
                               "built_s": r1((b.get("built_t") or 0) / 1000.0), "x": b.get("x"), "y": b.get("y"), "items": items})
    production.sort(key=lambda p: p["built_s"])

    range_units, k = [], 0
    for t_ms, pl, utype, bid, uid in sorted(econ["trained"]):
        if pl == me_i and utype in RANGE_UNITS:
            k += 1
            name, dur = UNIT[utype]
            paid = paid_units.get(utype, [])
            range_units.append({"n": k, "name": name, "paid_s": r1(paid[k - 1]) if utype == 4 and k <= len(paid) else None,
                                "start_s": r1(t_ms / 1000.0 - dur), "done_s": r1(t_ms / 1000.0), "range_id": bid, "unit_id": uid})
    range_units = [u for u in range_units if u["done_s"] <= end + 60]

    # ---- buildings (walls are counted, not listed)
    builders = {(row[1], row[2][0], row[2][1]): row[3] for row in detail.get("build_order", [])}
    buildings, walls = [], []
    for b in econ["buildings"]:
        placed = (b["placed_t"] or 0) / 1000.0
        if b["pl"] != me_i or placed > end or b["kind"] in ("tc", "tc_part", "other_building"):
            continue
        if b["kind"] in ("wall", "gate"):
            if placed > 1 and b["built_t"] is not None:
                walls.append({"kind": b["kind"], "placed_s": r1(placed), "built_s": r1(b["built_t"] / 1000.0), "x": b["x"], "y": b["y"]})
            continue
        name = BUILDING.get(b["kind"], b["kind"])
        buildings.append({"name": name, "building_id": b["id"], "placed_s": r1(placed),
                          "built_s": r1(b["built_t"] / 1000.0) if b["built_t"] is not None else None,
                          "x": b["x"], "y": b["y"], "builders": builders.get((name, b["x"], b["y"]))})
    buildings.sort(key=lambda b: b["placed_s"])
    # who built it: villagers in the builder state next to the site while it was going up
    for b in buildings:
        if b["built_s"] is None:
            b["built_by"] = []
            continue
        who = set()
        for uid, tr in tracks.items():
            for t, job, x, y in tr:
                if b["placed_s"] - 2 <= t <= b["built_s"] + 2 and job == "build" and ((x - b["x"]) ** 2 + (y - b["y"]) ** 2) ** 0.5 <= 3.5:
                    who.add(vil_no[uid])
                    break
        b["built_by"] = sorted(who)

    # a villager whose first act is a building: "builds the lumber camp, then wood"
    for v in villagers:
        mine = [b for b in buildings if v["n"] in b.get("built_by", []) and 0 <= b["placed_s"] - v["born_s"] <= 45 and v["born_s"] > 1]
        v["first_build"] = mine[0]["name"] if mine else None
        if mine:
            after = [j for t, j in ((t, j) for t, j, x, y in tracks[v["unit_id"]]) if t > (mine[0]["built_s"] or mine[0]["placed_s"]) and j in RESOURCE_JOBS]
            v["then_job"] = {"hunt": "boar"}.get(after[0], after[0]) if after else None
        else:
            v["then_job"] = None
    for item in tc_queue:
        if item["kind"] == "villager":
            v = by_unit.get(item["unit_id"])
            item["first_build"] = v["first_build"] if v else None
            item["then_job"] = v["then_job"] if v else None

    # the boar-like animals lured to the Town Center: who made the first hit
    lures = []
    for row in branch.get("boars", []):  # [id, kind, player, first_hit_s, dead_s, dist_to_tc, lured]
        if row[2] != me_i:
            continue
        first = next((e for e in events["events"] if e[1] == "damage" and e[2] == row[0]), None)
        fs = first_seen.get(str(row[0]))
        lures.append({"animal_id": row[0], "animal": str(row[1]).lower(), "from": [fs[4], fs[5]] if fs else None,
                      "first_hit_s": r1(row[3]), "dead_s": r1(row[4]), "lured_by_villager": vil_no.get(first[3]) if first else None})

    # ---- the opening army: damage events are [t_ms, "damage", victim, attacker, amount, _, killed]
    hits, deaths = [], []
    unit_kind = {u[0]: (u[1], u[2]) for u in branch["units"]}
    for e in events["events"]:
        if e[1] != "damage" or e[0] / 1000.0 > end:
            continue
        t, victim, attacker, amount, killed = e[0] / 1000.0, e[2], e[3], e[4], e[6]
        if attacker in army_ids:
            vk = unit_kind.get(victim)
            fs = first_seen.get(str(victim))
            kind = vk[1] if vk else ("building" if fs and fs[3] == 14 else "other")
            hits.append([r1(t), attacker, kind, r1(amount), 1 if killed else 0])
        if victim in army_ids and killed:
            ak = unit_kind.get(attacker)
            fs = first_seen.get(str(attacker))
            deaths.append({"t_s": r1(t), "unit_id": victim,
                           "killed_by": ak[1] if ak else ("building" if fs and fs[3] == 14 else "other")})
    def where(uid, t):
        tr = army_tracks.get(uid) or []
        if not tr:
            return [None, None]
        p = min(tr, key=lambda q: abs(q[0] - t))
        return [p[1], p[2]]

    kills = [{"t_s": h[0], "by": h[1], "victim": h[2], "at": where(h[1], h[0])} for h in hits if h[4]]
    first_hit = {}
    for h in hits:
        first_hit.setdefault(h[2], {"t_s": h[0], "at": where(h[1], h[0])})

    def dist(x, y, b):
        return ((x - b["x"]) ** 2 + (y - b["y"]) ** 2) ** 0.5

    # "left" follows the analysis tables: the first unit more than 30 tiles from the own Town Center.
    # "set off" is the first unit more than 5 tiles from where it was trained.
    left = set_off = None
    for uid in army_ids:
        tr = army_tracks.get(uid, [])
        for t, x, y, hp in tr:
            if dist(x, y, tc) > 30:
                left = t if left is None else min(left, t)
                break
        for t, x, y, hp in tr:
            if ((x - tr[0][1]) ** 2 + (y - tr[0][2]) ** 2) ** 0.5 > 5:
                set_off = t if set_off is None else min(set_off, t)
                break

    job_keys = sorted(k for k in series if k.startswith("job_"))
    out = {
        "schema": 1,
        "match_id": int(mid),
        "note": "Times are game seconds. Positions are game tiles from the gRPC stream. Counts are sampled every 5 seconds. "
                "Player names are left out on purpose.",
        "game": {"map": summ.get("map"), "date": summ.get("date"), "game_build": 188329,
                 "recorded_to_s": r1(econ["end_ms"] / 1000.0), "scope_end_s": end},
        "pov": {"player": me_i, "civ": econ["players"][me]["civ"], "rating": summ.get("rating"), "won": summ.get("won"),
                "tc": [tc["x"], tc["y"]]},
        "opponent": {"player": opp_i, "civ": econ["players"][opp]["civ"], "rating": summ.get("opp_rating"),
                     "opening": summ.get("opp_opening"), "tc": [opp_tc["x"], opp_tc["y"]]},
        "ages": {"feudal_click_s": r1(paid_techs.get(101)), "feudal_reached_s": r1(econ["age_t"][me].get("1", 0) / 1000.0) or None,
                 "castle_click_s": r1(paid_techs.get(102))},
        "tc_queue": tc_queue,
        "tc_idle": idle,
        "production": production,
        "range_units": range_units,
        "buildings": buildings,
        "walls": walls,
        "villagers": villagers,
        "lures": lures,
        "villager_moves": grouped,
        "villager_jobs": {"note": "each villager's job at every 5-second sample: [t_s, job]; only changes are listed",
                          "by_villager": {str(vil_no[uid]): [[r1(t), job] for i, (t, job, x, y) in enumerate(tr)
                                                             if t <= end and (i == 0 or tr[i - 1][1] != job)]
                                          for uid, tr in sorted(tracks.items(), key=lambda kv: vil_no[kv[0]])}},
        "counts": {
            "t": t_bins[:n_bins],
            "villagers": series["vil_n"][:n_bins],
            "military": series["mil_n"][:n_bins],
            "population": series["pop"][:n_bins],
            "pop_room": series["room"][:n_bins],
            "farms": series["farms"][:n_bins],
            "jobs": {k[4:]: series[k][:n_bins] for k in job_keys},
            "bank": {"food": [round(x) for x in series["stock_F"][:n_bins]], "wood": [round(x) for x in series["stock_W"][:n_bins]],
                     "gold": [round(x) for x in series["stock_G"][:n_bins]], "stone": [round(x) for x in series["stock_S"][:n_bins]]},
            "villagers_lost": series["lost_vil"][:n_bins],
            "military_lost": series["lost_mil"][:n_bins],
            "opponent_villagers": econ["p"][opp]["vil_n"][:n_bins],
            "opponent_military": econ["p"][opp]["mil_n"][:n_bins],
            "opponent_villagers_lost": econ["p"][opp]["lost_vil"][:n_bins],
        },
        "army": {"unit_ids": army_ids, "set_off_s": r1(set_off), "left_base_s": r1(left), "near_enemy_base_first_s": r1(group.get("near_first_s")),
                 "near_enemy_base_last_s": r1(group.get("near_last_s")), "first_hit_by_target": first_hit,
                 "kills": kills, "deaths": deaths, "hits": hits, "tracks": {str(k): v for k, v in army_tracks.items()}},
        "other_military": [{"unit_id": k, "kind": other_mil[k], "born_s": r1(my_units[k][4]), "died_s": r1(my_units[k][5]),
                            "killed_by": my_units[k][7], "track": v} for k, v in sorted(other_tracks.items())],
        "lead": {"gathered_minus_opponent": {str(T): round(sum(series[k][bisect.bisect_right(t_bins, T) - 1] for k in ("gath_F", "gath_W", "gath_G"))
                                                          - sum(econ["p"][opp][k][bisect.bisect_right(t_bins, T) - 1] for k in ("gath_F", "gath_W", "gath_G")))
                                             for T in (600, 720, 900, 1020) if T <= t_bins[-1]}},
        "checks": {"villager_types_not_mapped": sorted(unknown_types)},
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(out, fh, ensure_ascii=True, separators=(",", ":"))
    print("wrote", a.out, os.path.getsize(a.out), "bytes;", len(tc_queue), "Town Center items,", len(villagers), "villagers,",
          len(grouped), "moves,", len(range_units), "range units; unmapped villager types:", sorted(unknown_types))


if __name__ == "__main__":
    main()
