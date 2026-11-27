#!/usr/bin/env python3
"""扫 scene_navi_map，找出「车道存在但 centerPoints 为空」的帧。

判据（结论级）：lane 在 roadStructure.lanes 里，但 centerPoints 长度 == 0。
只输出命中行，格式：
    t_ns,lane_id,lanes,cp_total,cur_lane

注：centerPoints 只有 1–2 个点的短桩、左右边界线为空、整帧 lanes=0 都**不算**命中，
这些形态进明细由调用方另行统计（本脚本只负责第一类）。
"""
import json
import sys

NOISE = ("write /tmp/logs", "begin_time:", "end_time:", "Header:", "topic:", "bag_path:")


def messages(stream):
    buf = ""
    for line in stream:
        if line.startswith(NOISE):
            continue
        if not buf:
            if not line.startswith("{"):
                continue
            buf = line
        else:
            buf += line
        if line.rstrip() != "}":
            continue
        try:
            obj = json.JSONDecoder().raw_decode(buf)[0]
        except ValueError:
            if len(buf) > 8 << 20:
                buf = ""
            continue
        buf = ""
        yield obj


frames = 0
for obj in messages(sys.stdin):
    rs = obj.get("roadStructure") or obj
    hdr = rs.get("mapHeader") or {}
    t = hdr.get("timestampNs") or hdr.get("timestampns") or 0
    if not t:
        continue
    frames += 1
    lanes = rs.get("lanes") or []
    cur = (rs.get("vehicleState") or {}).get("curLaneId")
    cp_total = 0
    empties = []
    for ln in lanes:
        n = len(ln.get("centerPoints") or [])
        cp_total += n
        if n == 0:
            empties.append(ln.get("id"))
    for lid in empties:
        print(f"{t},{lid},{len(lanes)},{cp_total},{'' if cur is None else cur}")
print(f"frames={frames}", file=sys.stderr)
