#!/usr/bin/env python3
"""把命中行合并成「空中心线事件」：同一条车道连续为空算一个事件。

用法：
    python3 summarize_empty_centerline.py <命中csv> [事件tsv]

环境变量：
    GAP_NS      两帧间隔超过它就算事件断开，默认 500 ms
    MIN_FRAMES  少于这么多帧的事件只统计、不进结论，默认 3
    B0_NS       包的 BeginTime(ns)，用来换算墙钟；缺省时墙钟列为空
    FRAMES      扫描到的消息帧数（仅用于 STATS 行）
"""
import os
import sys
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))
GAP = int(os.environ.get("GAP_NS", "500000000"))
MIN_FRAMES = int(os.environ.get("MIN_FRAMES", "3"))
B0 = int(os.environ.get("B0_NS", "0"))
FRAMES = os.environ.get("FRAMES", "?")


def wall(t_ns):
    if not B0:
        return ""
    return datetime.fromtimestamp(t_ns / 1e9, CST).strftime("%H:%M:%S.%f")[:-3]


def main():
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else None
    rows = []
    with open(src) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            p = line.split(",")
            if len(p) < 5:
                continue
            try:
                rows.append((int(p[0]), int(p[1]), int(p[2]), int(p[3]), p[4]))
            except ValueError:
                continue
    rows.sort()
    uniq, last = [], None
    for r in rows:
        key = (r[0], r[1])
        if key != last:
            uniq.append(r)
            last = key

    events, cur = [], None
    for t, lid, nlanes, cp, cur_lane in uniq:
        if cur and cur["lane"] == lid and t - cur["end"] <= GAP:
            cur["end"] = t
            cur["frames"] += 1
            continue
        if cur:
            events.append(cur)
        cur = {"lane": lid, "start": t, "end": t, "frames": 1, "cur_lane": cur_lane}
    if cur:
        events.append(cur)

    t0 = B0 if B0 else (uniq[0][0] if uniq else 0)
    big = [e for e in events if e["frames"] >= MIN_FRAMES]
    small = len(events) - len(big)
    longest = max(big, key=lambda e: e["end"] - e["start"]) if big else None

    print(f"命中行 {len(rows)}（去重后 {len(uniq)}），事件 {len(events)} 个"
          f"（≥{MIN_FRAMES} 帧 {len(big)} 个，短命 {small} 个）")
    print(f"{'lane_id':>10}  {'起(相对)':>9}  {'止(相对)':>9}  {'时长':>6}  {'帧数':>5}  "
          f"{'起(墙钟)':>12}  {'止(墙钟)':>12}  curLane")
    out = []
    for e in big:
        s, en = e["start"], e["end"]
        dur = (en - s) / 1e9
        print(f"{e['lane']:>10}  {(s-t0)/1e9:9.2f}  {(en-t0)/1e9:9.2f}  {dur:6.1f}  "
              f"{e['frames']:5d}  {wall(s):>12}  {wall(en):>12}  {e['cur_lane']}")
        out.append(f"{e['lane']}\t{s-t0}\t{en-t0}\t{dur:.3f}\t{e['frames']}\t"
                   f"{wall(s)}\t{wall(en)}")
    if dst:
        with open(dst, "w") as f:
            f.write("lane_id\tstart_rel_ns\tend_rel_ns\tduration_s\tframes\tstart_wall\tend_wall\n")
            for line in out:
                f.write(line + "\n")
    if longest:
        l = (longest["end"] - longest["start"]) / 1e9
        print(f"STATS frames={FRAMES} events={len(big)} longest={l:.1f} lane={longest['lane']}")
    else:
        print(f"STATS frames={FRAMES} events=0 longest=0 lane=-")


if __name__ == "__main__":
    main()
