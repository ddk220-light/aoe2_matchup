"""Spike recorder: dump the CadeRemote Frames() stream of a replay for the first N game-minutes.

Based on lab/record_games.py (fog OFF + perspective ALL, length-delimited FrameSequence dump),
with three differences:
  * the response is kept as RAW bytes (the running game's proto is newer than our 2024 stubs,
    so nothing the stubs do not know about can be dropped);
  * it stops by itself once game time reaches --minutes, then pauses the replay;
  * it writes a manifest with wall-clock timings so per-game cost can be measured.

Usage: python record_replay.py <out_prefix> [--minutes 20] [--wall 3600] [--wait 900]
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pyenv  # noqa: F401,E402

import grpc  # noqa: E402
import cade_api_pb2 as pb  # noqa: E402

GRPC_DIR = Path(pyenv.GRPC_DIR)
TARGET = "ipv6:[::1]:4341"
SVC = "/cade_api.rpc.CadeRemote/"


def channel():
    ca = (GRPC_DIR / "certificate-authority.pem").read_bytes()
    cert = (GRPC_DIR / "cade-client.pem").read_bytes()
    key = (GRPC_DIR / "cade-client.key").read_bytes()
    creds = grpc.ssl_channel_credentials(ca, key, cert)
    return grpc.secure_channel(TARGET, creds, options=[
        ("grpc.ssl_target_name_override", "ca-game-api"),
        ("grpc.max_receive_message_length", 512 * 1024 * 1024),
    ])


def raw_unary(ch, method: str, payload: bytes, timeout: float = 8.0) -> bytes:
    fn = ch.unary_unary(SVC + method, request_serializer=lambda b: b, response_deserializer=lambda b: b)
    return fn(payload, timeout=timeout)


def _vi(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("prefix")
    ap.add_argument("--minutes", type=float, default=20.0)
    ap.add_argument("--wall", type=float, default=3600.0, help="max wall seconds once frames flow")
    ap.add_argument("--wait", type=float, default=900.0, help="max wall seconds to wait for the first frame")
    ap.add_argument("--no-pause", action="store_true")
    ap.add_argument("--load", default=None, help="absolute path of a .aoe2record to load via LoadGame before recording")
    ap.add_argument("--speed", type=int, default=None, help="SetGameSpeed value once frames flow (1=normal 1.7x, 2=4x, 3=8x)")
    a = ap.parse_args()

    prefix = Path(a.prefix)
    prefix.parent.mkdir(parents=True, exist_ok=True)
    out_path = Path(str(prefix) + ".frames.bin")
    man_path = Path(str(prefix) + ".manifest.json")
    max_ms = int(a.minutes * 60_000)
    t_armed = time.time()
    man = {"armed_at": time.strftime("%Y-%m-%d %H:%M:%S"), "target_minutes": a.minutes, "segments": []}
    out = open(out_path, "wb")
    n_seq = n_frames = n_bytes = 0
    first_gt = last_gt = None
    t_first = None
    last_log = 0.0
    done = False
    print(f"armed -> {out_path} (stop at game time {a.minutes} min)", flush=True)

    while not done:
        if t_first is None and time.time() - t_armed > a.wait:
            print("gave up waiting for frames", flush=True)
            break
        try:
            ch = channel()
            grpc.channel_ready_future(ch).result(timeout=5)
            info = pb.InfoResponse.FromString(raw_unary(ch, "Info", b""))
            seg = {"connected_at": time.strftime("%H:%M:%S"), "gameVersion": info.gameVersion,
                   "apiVersion": info.apiVersion, "baseDirectory": info.baseDirectory}
            try:
                r1 = pb.SetFogOfWarResponse.FromString(raw_unary(ch, "SetFogOfWar", pb.SetFogOfWarRequest(fogOfWar=False).SerializeToString()))
                r2 = pb.SetPerspectiveResponse.FromString(raw_unary(ch, "SetPerspective", pb.SetPerspectiveRequest(playerId=0).SerializeToString()))
                seg["fog_off"] = [r1.success, r1.changed]
                seg["perspective_all"] = [r2.success, r2.playerId]
            except grpc.RpcError as e:
                seg["configure_error"] = f"{e.code()} {e.details()}"
            man["segments"].append(seg)
            print(f"connected {seg}", flush=True)
            if a.load and not man.get("load_called"):
                # LoadGameRequest { LoadReplay loadReplay = 2 { string filePath = 1 } }  (found by trial, API v22)
                fp = a.load.encode("utf-8")
                inner = bytes([0x0A]) + _vi(len(fp)) + fp  # LoadReplay.filePath = 1
                resp = raw_unary(ch, "LoadGame", bytes([0x12]) + _vi(len(inner)) + inner, timeout=60)  # loadReplay = 2
                man["load_called"] = time.strftime("%H:%M:%S")
                man["load_response_hex"] = resp.hex()
                man["t_load_call"] = time.time()
                print(f"LoadGame -> {resp.hex() or '(empty = OK)'}", flush=True)
            frames = ch.unary_stream(SVC + "Frames", request_serializer=lambda b: b, response_deserializer=lambda b: b)
            req = pb.FramesRequest(disableParticles=True, disableParticleCulling=True).SerializeToString()
            configured_in_game = False
            for raw in frames(req, timeout=None):
                if t_first is None:
                    t_first = time.time()
                if not configured_in_game:
                    # the settings above may have been applied at the main menu; re-apply now
                    # that a game is actually streaming
                    configured_in_game = True
                    try:
                        r1 = pb.SetFogOfWarResponse.FromString(raw_unary(ch, "SetFogOfWar", pb.SetFogOfWarRequest(fogOfWar=False).SerializeToString()))
                        r2 = pb.SetPerspectiveResponse.FromString(raw_unary(ch, "SetPerspective", pb.SetPerspectiveRequest(playerId=0).SerializeToString()))
                        seg["in_game_fog_off"] = [r1.success, r1.changed]
                        seg["in_game_perspective_all"] = [r2.success, r2.playerId]
                        print(f"  in-game configure: fog_off={seg['in_game_fog_off']} perspective={seg['in_game_perspective_all']}", flush=True)
                        if a.speed is not None:
                            sr = raw_unary(ch, "SetGameSpeed", bytes([0x08]) + _vi(a.speed))  # speed = 1 (varint)
                            seg["set_speed"] = [a.speed, sr.hex()]
                            print(f"  SetGameSpeed({a.speed}) -> {sr.hex()}", flush=True)
                    except grpc.RpcError as e:
                        seg["in_game_configure_error"] = f"{e.code()} {e.details()}"
                        print(f"  in-game configure failed: {seg['in_game_configure_error']}", flush=True)
                out.write(struct.pack("<I", len(raw)))
                out.write(raw)
                n_bytes += 4 + len(raw)
                n_seq += 1
                sq = pb.FrameSequence.FromString(raw)
                for fr in sq.frame:
                    n_frames += 1
                    if fr.time:
                        if first_gt is None:
                            first_gt = fr.time
                        last_gt = fr.time
                now = time.time()
                if now - last_log > 15:
                    last_log = now
                    out.flush()
                    print(f"  {n_seq} seqs / {n_frames} frames / game {(last_gt or 0)/60000:.2f} min / "
                          f"{n_bytes/1048576:.0f} MB / wall {now - t_first:.0f}s", flush=True)
                if last_gt is not None and last_gt >= max_ms:
                    done = True
                    break
                if now - t_first > a.wall:
                    print("wall cap hit", flush=True)
                    done = True
                    break
            if done and not a.no_pause:
                try:
                    pr = pb.PauseResponse.FromString(raw_unary(ch, "Pause", pb.PauseRequest(paused=True).SerializeToString()))
                    man["paused_after"] = [pr.success, pr.changed]
                except grpc.RpcError as e:
                    man["pause_error"] = f"{e.code()} {e.details()}"
            if not done and t_first is not None:
                print("  stream ended before target; reconnecting", flush=True)
                time.sleep(1.0)
        except grpc.FutureTimeoutError:
            time.sleep(2.0)
        except grpc.RpcError as e:
            code = e.code() if hasattr(e, "code") else e
            if t_first is not None:
                print(f"  rpc error {code}; reconnecting", flush=True)
            time.sleep(2.0)
        except KeyboardInterrupt:
            break

    out.flush()
    out.close()
    t_end = time.time()
    man.update({
        "file": out_path.name, "bytes": n_bytes, "size_mb": round(n_bytes / 1048576, 1),
        "seqs": n_seq, "frames": n_frames, "first_gametime_ms": first_gt, "last_gametime_ms": last_gt,
        "game_minutes": round((last_gt or 0) / 60000, 2),
        "wall_wait_for_first_frame_s": round((t_first - t_armed), 1) if t_first else None,
        "wall_load_to_first_frame_s": round((t_first - man["t_load_call"]), 1) if (t_first and man.get("t_load_call")) else None,
        "wall_record_s": round((t_end - t_first), 1) if t_first else None,
        "reached_target": bool(last_gt and last_gt >= max_ms),
    })
    man_path.write_text(json.dumps(man, indent=1), encoding="utf-8")
    print("DONE " + json.dumps(man), flush=True)


if __name__ == "__main__":
    main()
