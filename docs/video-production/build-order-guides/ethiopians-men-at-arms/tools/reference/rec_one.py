"""Overnight run: record ONE replay over CadeRemote gRPC, unattended.

Stop rule (user decision 2026-11-29): 15 game-minutes after BOTH players reach Castle Age, or
the end of the game, whichever comes first; hard cap --cap-min. Castle arrival is read live
from the stream's "research done" events (tech 102), so it is exact.

Exit status is always 0; the outcome is in <prefix>.manifest.json ("status").
  ok            recorded to the stop point
  build_mismatch / load_refused / no_frames / stale_stream / stall / rpc_error
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pyenv  # noqa: F401,E402
import grpc  # noqa: E402
import cade_api_pb2 as pb  # noqa: E402
from record_replay import channel, raw_unary, SVC, _vi  # noqa: E402

T_CASTLE = 102
T_FEUDAL = 101


def _decode_flat(data: bytes) -> dict:
    """field -> varint value for a flat message of varints (enough for event #9)."""
    out = {}
    p = 0
    n = len(data)
    try:
        while p < n:
            tag = 0
            sh = 0
            while True:
                b = data[p]; p += 1
                tag |= (b & 0x7F) << sh; sh += 7
                if not b & 0x80:
                    break
            fn, wt = tag >> 3, tag & 7
            if wt == 0:
                v = 0; sh = 0
                while True:
                    b = data[p]; p += 1
                    v |= (b & 0x7F) << sh; sh += 7
                    if not b & 0x80:
                        break
                out[fn] = v
            elif wt == 5:
                p += 4
            elif wt == 1:
                p += 8
            elif wt == 2:
                ln = 0; sh = 0
                while True:
                    b = data[p]; p += 1
                    ln |= (b & 0x7F) << sh; sh += 7
                    if not b & 0x80:
                        break
                p += ln
            else:
                break
    except IndexError:
        pass
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix")
    ap.add_argument("--load", required=True)
    ap.add_argument("--duration-ms", type=int, required=True, help="game length from the rec")
    ap.add_argument("--build", type=int, required=True, help="rec build; must equal the running game's")
    ap.add_argument("--players", default="1,2")
    ap.add_argument("--after-castle-min", type=float, default=15.0)
    ap.add_argument("--cap-min", type=float, default=50.0)
    ap.add_argument("--speed", type=int, default=3)
    ap.add_argument("--stall-s", type=float, default=30.0)
    ap.add_argument("--first-frame-s", type=float, default=90.0)
    ap.add_argument("--wall-s", type=float, default=900.0)
    a = ap.parse_args()

    prefix = Path(a.prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    frames_path = Path(str(prefix) + ".frames.bin")
    man_path = Path(str(prefix) + ".manifest.json")
    players = [int(x) for x in a.players.split(",")]
    end_ms = max(0, a.duration_ms - 4000)       # never run into the post-game screen
    cap_ms = int(a.cap_min * 60000)
    man = {"started_at": time.strftime("%Y-%m-%d %H:%M:%S"), "rec": a.load, "duration_ms": a.duration_ms,
           "status": None, "stop_reason": None, "castle_ms": {}, "feudal_ms": {}}
    st = {"frames": 0, "bytes": 0, "first_gt": None, "last_gt": None, "t_first": None, "t_last": None,
          "first_patch": 0, "err": None, "ended": False, "configured": False}
    stop_ms = [min(end_ms, cap_ms)]
    stop_reason = ["game_end" if end_ms <= cap_ms else "cap"]

    def finish(status):
        man["status"] = status
        man.update({"frames": st["frames"], "bytes": st["bytes"], "size_mb": round(st["bytes"] / 1048576, 1),
                    "first_gametime_ms": st["first_gt"], "last_gametime_ms": st["last_gt"],
                    "game_minutes": round((st["last_gt"] or 0) / 60000, 2),
                    "finished_at": time.strftime("%Y-%m-%d %H:%M:%S")})
        man_path.write_text(json.dumps(man, indent=1), encoding="utf-8")
        print("DONE " + json.dumps(man), flush=True)

    try:
        ch = channel()
        grpc.channel_ready_future(ch).result(timeout=8)
        info = pb.InfoResponse.FromString(raw_unary(ch, "Info", b""))
    except Exception as e:  # noqa
        man["error"] = f"{type(e).__name__}: {str(e)[:200]}"
        return finish("rpc_error")
    man["gameVersion"] = info.gameVersion
    if info.gameVersion != a.build:
        return finish("build_mismatch")

    t_load = time.time()
    try:
        fp = a.load.encode("utf-8")
        inner = bytes([0x0A]) + _vi(len(fp)) + fp
        resp = raw_unary(ch, "LoadGame", bytes([0x12]) + _vi(len(inner)) + inner, timeout=60)
    except Exception as e:  # noqa
        man["error"] = f"LoadGame {type(e).__name__}: {str(e)[:200]}"
        return finish("rpc_error")
    man["load_response_hex"] = resp.hex()
    if resp:
        return finish("load_refused")

    out = open(frames_path, "wb")
    call = ch.unary_stream(SVC + "Frames", request_serializer=lambda b: b, response_deserializer=lambda b: b)(
        pb.FramesRequest(disableParticles=True, disableParticleCulling=True).SerializeToString())

    def reader():
        try:
            for raw in call:
                now = time.time()
                sq = pb.FrameSequence.FromString(raw)
                for fr in sq.frame:
                    if st["t_first"] is None:
                        st["t_first"] = now
                        st["first_patch"] = len(fr.patch)
                        st["first_gt"] = fr.time
                    st["frames"] += 1
                    if fr.time:
                        st["last_gt"] = fr.time
                    if fr.event:
                        for ev in fr.event:
                            if ev.WhichOneof("event"):
                                continue
                            try:
                                from google.protobuf import unknown_fields as uf
                                for u in uf.UnknownFieldSet(ev):
                                    if u.field_number == 9 and isinstance(u.data, bytes):
                                        d = _decode_flat(u.data)
                                        if d.get(2) == T_CASTLE:
                                            man["castle_ms"][str(d.get(1))] = fr.time
                                        elif d.get(2) == T_FEUDAL:
                                            man["feudal_ms"][str(d.get(1))] = fr.time
                            except Exception:
                                pass
                out.write(struct.pack("<I", len(raw)))
                out.write(raw)
                st["bytes"] += 4 + len(raw)
                st["t_last"] = now
        except grpc.RpcError as e:
            if not st["ended"]:
                st["err"] = str(e.code())
        except Exception as e:  # noqa
            st["err"] = f"{type(e).__name__}: {str(e)[:120]}"
        finally:
            st["ended"] = True

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    status = None
    last_log = 0.0
    while True:
        time.sleep(0.25)
        now = time.time()
        if st["t_first"] is None:
            if now - t_load > a.first_frame_s:
                status = "no_frames"
                break
            if st["ended"]:
                status = "rpc_error"
                break
            continue
        if not st["configured"]:
            st["configured"] = True
            man["wall_load_to_first_frame_s"] = round(st["t_first"] - t_load, 1)
            if (st["first_gt"] or 0) > 15000 or st["first_patch"] < 400_000:
                man["first_frame"] = {"gametime_ms": st["first_gt"], "patch_bytes": st["first_patch"]}
                status = "stale_stream"
                break
            try:
                r1 = pb.SetFogOfWarResponse.FromString(raw_unary(ch, "SetFogOfWar", pb.SetFogOfWarRequest(fogOfWar=False).SerializeToString()))
                r2 = pb.SetPerspectiveResponse.FromString(raw_unary(ch, "SetPerspective", pb.SetPerspectiveRequest(playerId=0).SerializeToString()))
                raw_unary(ch, "Pause", pb.PauseRequest(paused=False).SerializeToString())
                sr = raw_unary(ch, "SetGameSpeed", bytes([0x08]) + _vi(a.speed))
                man["configure"] = {"fog_off": [r1.success, r1.changed], "perspective": [r2.success, r2.playerId],
                                    "speed": [a.speed, sr.hex()]}
            except Exception as e:  # noqa
                man["configure_error"] = f"{type(e).__name__}: {str(e)[:160]}"
        # both players in Castle Age -> stop 15 game-minutes later
        if stop_reason[0] != "castle+15" and all(str(p) in man["castle_ms"] for p in players):
            both = max(man["castle_ms"][str(p)] for p in players)
            cand = both + int(a.after_castle_min * 60000)
            if cand < stop_ms[0]:
                stop_ms[0] = cand
                stop_reason[0] = "castle+15"
        gt = st["last_gt"] or 0
        if gt >= stop_ms[0]:
            status = "ok"
            break
        if now - (st["t_last"] or now) > a.stall_s:
            status = "stall"
            break
        if st["ended"]:
            status = "rpc_error" if st["err"] else "stream_ended"
            break
        if now - st["t_first"] > a.wall_s:
            status = "wall_cap"
            break
        if now - last_log > 20:
            last_log = now
            print(f"  game {gt / 60000:.2f} min / {st['bytes'] / 1048576:.0f} MB / wall {now - st['t_first']:.0f}s / "
                  f"stop at {stop_ms[0] / 60000:.1f} ({stop_reason[0]})", flush=True)
    man["stop_reason"] = stop_reason[0] if status == "ok" else status
    man["stop_target_ms"] = stop_ms[0]
    man["stream_error"] = st["err"]
    if st["t_first"]:
        man["wall_record_s"] = round(time.time() - st["t_first"], 1)
        gt = st["last_gt"] or 0
        man["pace_game_s_per_wall_s"] = round(gt / 1000 / max(time.time() - st["t_first"], 0.1), 2)
    try:
        pr = pb.PauseResponse.FromString(raw_unary(ch, "Pause", pb.PauseRequest(paused=True).SerializeToString()))
        man["paused_after"] = [pr.success, pr.changed]
    except Exception as e:  # noqa
        man["pause_error"] = f"{type(e).__name__}"
    st["ended"] = True
    try:
        call.cancel()
    except Exception:
        pass
    th.join(timeout=5)
    try:
        out.flush()
        out.close()
    except Exception:
        pass
    # a stalled recording that already covers the stop point minus a few seconds is still usable
    finish(status)


if __name__ == "__main__":
    main()
