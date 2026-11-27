#!/usr/bin/env python3
"""对比旧输出包与新跑 fix 包的自车上下文，给出"这次重跑能不能用"的判定。

用法：
  rscl_channel echo -b <原包>      /maplesslm/scene_navi_map | python3 -I extract_lane_context.py > old.csv
  rscl_channel echo -b <fix 包>    /maplesslm/scene_navi_map | python3 -I extract_lane_context.py > new.csv
  python3 -I compare_retest.py old.csv new.csv

判据（前两条是硬伤，命中说明车参或时间轴选错了，结果不可用）：
  - 航向差中位 |Δyaw| > 10°      → 车参轴系不匹配（90° 错位会直接顶到 90）
  - 位置差中位 > 5 m             → 自车被放到了别的路上
  - curLaneId 有效率大幅下降      → 先验/定位没吃上
  - mapType 里 LDMAP 占比下降     → 同上
"""
import csv
import math
import statistics
import sys
from collections import Counter, defaultdict

NAME = {0: "UNKNOWN", 1: "HDMAP", 3: "SDMAP", 5: "OLMAP", 8: "LDMAP"}


def load(p):
    rows = []
    with open(p) as f:
        for r in csv.DictReader(f):
            try:
                rows.append({
                    "t": int(r["t_ns"]),
                    "lon": float(r["lon"]),
                    "lat": float(r["lat"]),
                    "yaw": float(r["yaw"]),
                    "mt": int(r["mapType"]),
                    "cur": int(r["curLaneId"]),
                    "nl": int(r["n_lane_lights"]),
                    "ns": int(r["lane_stop_ids"] != ""),
                    "n_lanes": int(r["n_lanes"]),
                    "n_lights": int(r["n_lights"]),
                    "nb": int(r["n_lights_bound"]),
                })
            except (KeyError, ValueError):
                continue
    return rows


def summary(tag, rows):
    span = (rows[-1]["t"] - rows[0]["t"]) / 1e9
    valid = sum(1 for r in rows if r["cur"])
    ld = sum(1 for r in rows if r["mt"] == 8)
    print("%s: %d 帧 / %.1f s / %.2f Hz | curLaneId 有效 %d (%.1f%%) | LDMAP %d (%.1f%%) "
          "| 车道自带灯 %d | 灯绑定 %d/%d | lanes 中位 %d" % (
              tag, len(rows), span, len(rows) / span if span else 0,
              valid, 100.0 * valid / len(rows), ld, 100.0 * ld / len(rows),
              sum(1 for r in rows if r["nl"]), sum(r["nb"] for r in rows),
              sum(r["n_lights"] for r in rows),
              statistics.median(r["n_lanes"] for r in rows)))
    print("  mapType:", dict(Counter(NAME.get(r["mt"], r["mt"]) for r in rows).most_common()))


def wrap(x):
    while x > math.pi:
        x -= 2 * math.pi
    while x < -math.pi:
        x += 2 * math.pi
    return x


def main():
    a, b = load(sys.argv[1]), load(sys.argv[2])
    if not a or not b:
        print("ERROR: CSV 为空")
        return 2
    summary("旧输出", a)
    summary("新跑  ", b)

    # 用消息内 timestampNs 对齐；新版比旧版晚起几秒，不能按"第几条"对
    am = {r["t"]: r for r in a}
    pairs = []
    for r in b:
        best = min(am, key=lambda k: abs(k - r["t"]))
        if abs(best - r["t"]) <= 50_000_000:
            pairs.append((am[best], r))
    print("\n时间对齐（容差 50 ms）: %d 对" % len(pairs))
    if not pairs:
        print("判定: 无法对齐，时间轴有问题")
        return 2

    def diff(u, v):
        dn = (v["lat"] - u["lat"]) * 111320.0
        de = (v["lon"] - u["lon"]) * 111320.0 * math.cos(math.radians(u["lat"]))
        return math.hypot(dn, de), math.degrees(wrap(v["yaw"] - u["yaw"]))

    d = [diff(u, v)[0] for u, v in pairs]
    y = [diff(u, v)[1] for u, v in pairs]
    dyaw = statistics.median(y)
    dpos = statistics.median(d)
    print("位置差 中位 %.2f m  max %.2f m" % (dpos, max(d)))
    print("航向差 中位 %.2f°  max|·| %.2f°" % (dyaw, max(abs(v) for v in y)))
    by = defaultdict(list)
    for u, v in pairs:
        by[v["mt"]].append(diff(u, v)[0])
    for mt, vals in sorted(by.items(), key=lambda kv: -len(kv[1])):
        print("  %-6s %5d 帧  位置差中位 %.2f m" %
              (NAME.get(mt, mt), len(vals), statistics.median(vals)))

    va = sum(1 for r in a if r["cur"]) / len(a)
    vb = sum(1 for r in b if r["cur"]) / len(b)
    la = sum(1 for r in a if r["mt"] == 8) / len(a)
    lb = sum(1 for r in b if r["mt"] == 8) / len(b)

    bad = []
    if abs(dyaw) > 10:
        bad.append("航向差中位 %.1f°，疑似车参轴系不匹配（90° 错位 ≈ 车参选错）" % dyaw)
    if dpos > 5:
        bad.append("位置差中位 %.1f m，自车不在原路上" % dpos)
    if vb < va * 0.8:
        bad.append("curLaneId 有效率 %.1f%% → %.1f%%，明显下降" % (100 * va, 100 * vb))
    if lb < la * 0.8:
        bad.append("LDMAP 占比 %.1f%% → %.1f%%，先验丢得多" % (100 * la, 100 * lb))
    print("\n判定:", "检查 VEHICLE_ID / 时间轴" if bad else "可用（几何对齐，先验正常）")
    for b_ in bad:
        print("  -", b_)
    return 0


if __name__ == "__main__":
    sys.exit(main())
