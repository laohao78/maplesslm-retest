#!/usr/bin/env python3
"""对比两个 bag 的 scene_navi_map 几何。

关键前提（已用数据验证）：
  scene_navi_map 的 points 本身就是自车坐标系（x 向前、y 向左、原点在车），
  所以不需要再减 odom 位置，直接逐帧比即可。

两包时间戳最多差几十毫秒，期间车在动，因此用 odom 速度做纵向补偿：
  把较早一帧的点沿 x 平移 -v*dt，映射到较晚一帧的自车系。
"""
import json
import math
import sys
from collections import defaultdict

import numpy as np

ORIG_MAP = "/tmp/map_orig.txt"
NEW_MAP = "/tmp/map_new.txt"
ORIG_ODOM = "/tmp/orig_odom.txt"
NEW_ODOM = "/tmp/new_odom.txt"
SAMPLE_EVERY = 5
MAX_DIST = 5.0
CELL = 1.0
MATCH_TOL_NS = 60_000_000


def iter_json(path):
    in_json = False
    depth = 0
    buf = []
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not in_json:
                if line.startswith("{"):
                    in_json = True
                    depth = 0
                    buf = []
                else:
                    continue
            buf.append(line)
            depth += line.count("{") - line.count("}")
            if depth == 0:
                in_json = False
                try:
                    yield json.loads("".join(buf))
                except json.JSONDecodeError:
                    pass


def load_odom(path):
    out = {}
    for m in iter_json(path):
        t = m.get("measurementTimeNs")
        if t is None:
            continue
        out[t] = m["linearVelocity"]["x"]
    return out


def load_maps(path):
    out = {}
    for msg in iter_json(path):
        rs = msg.get("roadStructure")
        if not rs:
            continue
        ts = rs.get("mapHeader", {}).get("timestampNs")
        if ts is None:
            continue
        pts = [(p["x"], p["y"]) for l in rs.get("lines", [])
               for s in l.get("lineSegments", []) for p in s.get("points", [])]
        if pts:
            out[ts] = np.asarray(pts, dtype=np.float64)
    return out


def speed_at(keys, odom, t):
    if not keys:
        return 0.0
    k = min(keys, key=lambda x: abs(x - t))
    return odom[k]


def nn_dists(src, dst):
    grid = defaultdict(list)
    for x, y in dst:
        grid[(int(math.floor(x / CELL)), int(math.floor(y / CELL)))].append((x, y))
    reach = int(math.ceil(MAX_DIST / CELL))
    out = np.empty(len(src), dtype=np.float64)
    for i, (x, y) in enumerate(src):
        cx, cy = int(math.floor(x / CELL)), int(math.floor(y / CELL))
        best = MAX_DIST
        for gx in range(cx - reach, cx + reach + 1):
            for gy in range(cy - reach, cy + reach + 1):
                for px, py in grid.get((gx, gy), ()):
                    d = math.hypot(px - x, py - y)
                    if d < best:
                        best = d
        out[i] = best
    return out


def pct(a, q):
    return float(np.percentile(np.asarray(a), q))


def main():
    print("加载数据 ...")
    o_odom, n_odom = load_odom(ORIG_ODOM), load_odom(NEW_ODOM)
    o_map, n_map = load_maps(ORIG_MAP), load_maps(NEW_MAP)
    print(f"  原始地图 {len(o_map)} 帧，新地图 {len(n_map)} 帧")

    o_keys = sorted(o_map)
    o_odom_keys, n_odom_keys = sorted(o_odom), sorted(n_odom)

    pairs = []
    for ts, pts in sorted(n_map.items()):
        k = min(o_keys, key=lambda x: abs(x - ts))
        dt = abs(k - ts)
        if dt > MATCH_TOL_NS:
            continue
        # 把较早一帧的点平移到较晚一帧的自车系
        if k < ts:
            v = speed_at(o_odom_keys, o_odom, k)
            shift = v * (ts - k) / 1e9
            src = o_map[k] - np.array([shift, 0.0])
        else:
            v = speed_at(n_odom_keys, n_odom, ts)
            shift = v * (k - ts) / 1e9
            src = pts - np.array([shift, 0.0])
            pts = src
            src = o_map[k]
        pairs.append((ts, k, pts, src))

    print(f"  时间戳匹配帧数: {len(pairs)}")
    sel = pairs[::SAMPLE_EVERY]
    print(f"  参与对比帧数: {len(sel)}\n")

    med_n2o, med_o2n, all_n2o, all_o2n = [], [], [], []
    for i, (ts, k, pn, po) in enumerate(sel):
        d1 = nn_dists(pn, po)
        d2 = nn_dists(po, pn)
        med_n2o.append(float(np.median(d1)))
        med_o2n.append(float(np.median(d2)))
        all_n2o.append(d1)
        all_o2n.append(d2)
        if (i + 1) % 30 == 0:
            print(f"  已处理 {i + 1}/{len(sel)} 帧")

    a1, a2 = np.concatenate(all_n2o), np.concatenate(all_o2n)

    print("\n=== 逐帧中位距离（帧内典型偏差）===")
    for name, vals in [("新→原", med_n2o), ("原→新", med_o2n)]:
        print(f"  {name}: 中位={np.median(vals):.3f}m 均值={np.mean(vals):.3f}m "
              f"P90={pct(vals, 90):.3f}m 最大={max(vals):.3f}m")

    print("\n=== 全部点的最近邻距离分布 ===")
    for name, a in [("新→原", a1), ("原→新", a2)]:
        print(f"  {name}: P50={pct(a, 50):.3f} P75={pct(a, 75):.3f} "
              f"P90={pct(a, 90):.3f} P99={pct(a, 99):.3f} 均值={a.mean():.3f} (m)")
        for th in (0.2, 0.5, 1.0, 2.0):
            print(f"      ≤{th:>3.1f}m: {float((a <= th).mean() * 100):5.1f}%")

    print("\n=== 逐帧中位距离的时间分布 ===")
    n = len(med_n2o)
    seg = max(1, n // 6)
    for i in range(6):
        chunk = med_n2o[i * seg:(i + 1) * seg]
        if not chunk:
            continue
        print(f"  第 {i + 1}/6 段: 中位={np.median(chunk):.3f}m 最大={max(chunk):.3f}m")


if __name__ == "__main__":
    sys.exit(main())
