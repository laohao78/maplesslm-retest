#!/usr/bin/env python3
"""分析 /maplesslm/scene_navi_map 里车道线的帧间跳动，以及线是否横穿自车轨迹。

用法（需在 ROS Noetic + visualizer_ws/devel 环境下）:
    python3 analyze_laneline_jumps.py <rosbag> [--topic TOPIC] [--start S] [--end S] [--csv OUT]

判定口径：
  - 实线：style ∈ {1,3,5,6}（单实线/双实线/左实右虚/右实左虚）
  - 横穿自车：线段在自车前方 x∈[-3,60] m 内跨过 y=0（自车坐标系的纵轴）
  - 帧间跳动：同一个 line id 在相邻两帧，当前帧每个点到上一帧点集的最近距离的最大值
"""
import argparse
import csv
import math
import sys

import rosbag
from scene_navimap.msg import SceneNaviMap

SOLID_STYLES = {1, 3, 5, 6}


def segs_of_line(line):
    """返回 [(style, color, [(x,y,style,color), ...]), ...]，每个 LineSegment 单独一组。"""
    out = []
    for seg in line.lineSegments:
        pts = [(p.x, p.y, seg.style, seg.color) for p in seg.points]
        if pts:
            out.append((seg.style, seg.color, pts))
    return out


def pts_of_line(line):
    """把一个 LaneLine 的所有 LineSegment 点按 x 排序拼起来（仅用于帧间最近点距离）。"""
    pts = []
    for seg in line.lineSegments:
        pts.extend((p.x, p.y, seg.style, seg.color) for p in seg.points)
    pts.sort(key=lambda v: v[0])
    return pts


def nearest_dist(p, prev_pts):
    if not prev_pts:
        return 0.0
    return min(math.hypot(p[0] - q[0], p[1] - q[1]) for q in prev_pts)


def crossing_x(pts, x_lo=-3.0, x_hi=60.0):
    """返回线段跨 y=0 的 x 位置列表（仅限自车前方窗口）。"""
    out = []
    for (x1, y1, _, _), (x2, y2, _, _) in zip(pts, pts[1:]):
        if y1 == y2:
            continue
        if y1 * y2 > 0:
            continue
        if not (x_lo <= min(x1, x2) and max(x1, x2) <= x_hi):
            continue
        t = -y1 / (y2 - y1)
        out.append(x1 + t * (x2 - x1))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bag")
    ap.add_argument("--topic", default="/maplesslm/scene_navi_map")
    ap.add_argument("--start", type=float, default=None, help="只看这个相对时间之后（秒）")
    ap.add_argument("--end", type=float, default=None, help="只看这个相对时间之前（秒）")
    ap.add_argument("--csv", default=None)
    args = ap.parse_args()

    rows = []
    prev = {}  # line id -> [(x,y), ...]
    t0 = None
    events = []  # 大跳变 / 横穿

    with rosbag.Bag(args.bag) as bag:
        for _, msg, t in bag.read_messages(topics=[args.topic]):
            ts = t.to_sec()
            if t0 is None:
                t0 = ts
            rel = ts - t0
            if args.start is not None and rel < args.start:
                continue
            if args.end is not None and rel > args.end:
                continue

            lines = msg.roadStructure.lines
            cur = {}
            solid = 0
            max_jump = 0.0
            max_jump_id = None
            cross = []
            for line in lines:
                segs = segs_of_line(line)
                pts = pts_of_line(line)
                if len(pts) < 2:
                    continue
                styles = {s for s, _, _ in segs}
                is_solid = bool(styles & SOLID_STYLES)
                if is_solid:
                    solid += 1
                    cx = []
                    for st, _, spts in segs:
                        if st in SOLID_STYLES:
                            cx.extend(crossing_x(spts))
                    if cx:
                        cross.append((line.id, sorted(styles), min(cx), max(cx)))
                cur[line.id] = [(p[0], p[1]) for p in pts]
                if line.id in prev:
                    jump = max(nearest_dist((p[0], p[1]), prev[line.id]) for p in pts)
                    if jump > max_jump:
                        max_jump, max_jump_id = jump, line.id

            # 只保留有实线的帧做帧间比较，避免虚线帧干扰
            prev = cur

            if cross:
                events.append(("cross", ts, rel, cross))
            if max_jump >= 0.5:
                events.append(("jump", ts, rel, max_jump, max_jump_id))

            rows.append(
                dict(rel=round(rel, 3), ts=round(ts, 3), n_lines=len(lines),
                     n_solid=solid, max_jump=round(max_jump, 3),
                     max_jump_id=max_jump_id if max_jump_id is not None else "",
                     n_cross=len(cross),
                     cross_detail=";".join(f"{i}:{s}:{a:.1f}~{b:.1f}"
                                           for i, s, a, b in cross))
            )

    print(f"bag: {args.bag}")
    print(f"topic: {args.topic}")
    print(f"frames: {len(rows)}")
    if not rows:
        return 1

    solid_rows = [r for r in rows if r["n_solid"]]
    print(f"有实线的帧: {len(solid_rows)}")
    if solid_rows:
        print(f"实线帧 max_jump: max={max(r['max_jump'] for r in solid_rows):.3f} m, "
              f"中位数={sorted(r['max_jump'] for r in solid_rows)[len(solid_rows) // 2]:.3f} m")

    print("\n=== 帧间跳动最大的 15 帧 ===")
    for r in sorted(solid_rows, key=lambda x: -x["max_jump"])[:15]:
        print(f"  t={r['rel']:8.3f}s lines={r['n_lines']:3d} solid={r['n_solid']:2d} "
              f"jump={r['max_jump']:6.3f}m line={r['max_jump_id']} cross={r['n_cross']}")

    cross_rows = [r for r in rows if r["n_cross"]]
    print(f"\n=== 实线横穿自车轨迹: {len(cross_rows)} 帧 ===")
    for r in cross_rows[:30]:
        print(f"  t={r['rel']:8.3f}s solid={r['n_solid']} cross={r['n_cross']} {r['cross_detail']}")

    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        print(f"\nCSV -> {args.csv}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
