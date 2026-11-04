#!/usr/bin/env python3
"""三路中心线横向偏差对比：maplessLM / 感知 / LDMap。

用法（需 ROS Noetic + visualizer_ws/devel 环境）:
    python3 compare_centerlines.py <rosbag> [--start S] [--duration D]
                                   [--step 10] [--csv OUT] [--hold 1.5]

为什么能直接比：三路话题的 header.frame_id 都是 base_link（自车坐标），
所以不需要 TF，直接按"站点 x"取每条中心线的横向 y 即可。

判定口径：
  - 在站点 x = step, 2*step, ... 处，对每条中心线做线性插值得到 y；
  - 在 |y| <= 12 m 内取离 y = 0 最近的那条，也就是自车所在车道的中心线；
  - 某一帧某一路在该站点没有中心线，就记 NaN（覆盖不到，不等于画错）；
  - 三路速率不同（mapless 10 Hz、感知 9 Hz、LDMap 1 Hz），其他两路沿用
    最近一条不超过 --hold 秒的消息。

输出：
  - CSV：每行 = 一个 maplessLM 时刻 × 一个站点，三路 y 并列，给复测脚本当底表；
  - 终端：各站点覆盖率与两两偏差（中位数 / p95 / 最大），以及偏差最大的帧。

谁的问题怎么判（配合 docs/01-环境与工具/可视化数据归属-2026-11-04.md）：
  - 只有 maplessLM 偏 → 找 maplessLM（融合/建图）；
  - 只有感知偏 → 找感知（且通常先从远距离开始偏）；
  - 三路一起偏 → 先怀疑定位 / base_link 本身；
  - 只有 LDMap 偏或缺 → 先看覆盖，再怀疑 LDMap 或 rscl→ros 转换工具。
"""
import argparse
import csv
import math
import struct
import sys

import rosbag
import rospy
from road_geometry.msg import RoadGeometryFrame
from scene_navimap.msg import SceneNaviMap
from sensor_msgs.msg import PointCloud2

Y_MAX = 12.0        # 只在自车左右 12 m 内找中心线
JUMP = 3.0          # LDMap 点云相邻点超过 3 m 视为换线


def polyline(points, jump=None):
    """把点列转成 [(x,y), ...]；给了 jump 就按跳跃切段，返回多段。"""
    pts = [(float(p.x), float(p.y)) for p in points]
    if jump is None:
        return [pts] if len(pts) >= 2 else []
    runs, cur = [], []
    for p in pts:
        if cur and math.hypot(p[0] - cur[-1][0], p[1] - cur[-1][1]) > jump:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
        cur.append(p)
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def y_at(pts, x):
    """在折线 pts 上取 x 处的 y（线性插值），不在范围内返回 None。"""
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if min(x0, x1) <= x <= max(x0, x1):
            if abs(x1 - x0) < 1e-9:
                return (y0 + y1) / 2.0
            t = (x - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    return None


def pick(lanes, x):
    """在所有中心线里取 x 处离 y=0 最近的那条。"""
    best = None
    for pts in lanes:
        y = y_at(pts, x)
        if y is None or abs(y) > Y_MAX:
            continue
        if best is None or abs(y) < abs(best):
            best = y
    return best


def cloud_polylines(msg):
    ox = oy = None
    for f in msg.fields:
        if f.name == "x":
            ox = f.offset
        elif f.name == "y":
            oy = f.offset
    if ox is None or oy is None or msg.point_step == 0:
        return []
    step = msg.point_step
    fmt = "<" + "f" * (step // 4)
    pts = []
    for i in range(msg.width * msg.height):
        v = struct.unpack_from(fmt, msg.data, i * step)
        x, y = v[ox // 4], v[oy // 4]
        if math.isnan(x) or math.isnan(y):
            continue
        pts.append((x, y))
    runs, cur = [], []
    for p in pts:
        if cur and math.hypot(p[0] - cur[-1][0], p[1] - cur[-1][1]) > JUMP:
            if len(cur) >= 2:
                runs.append(cur)
            cur = []
        cur.append(p)
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def mapless_lanes(msg):
    out = []
    for lane in msg.roadStructure.lanes:
        pts = lane.centerLocalPoints if lane.centerLocalPoints else lane.centerPoints
        out.extend(polyline(pts))
    return out


def perception_lanes(msg):
    out = []
    for c in msg.roadGeometry.centerlineResults:
        out.extend(polyline(c.pointsBv))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bag")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--duration", type=float, default=30.0)
    ap.add_argument("--step", type=float, default=10.0)
    ap.add_argument("--hold", type=float, default=1.5)
    ap.add_argument("--csv", default="")
    args = ap.parse_args()

    stations = [args.step * i for i in range(1, int(120 / args.step) + 1)]

    latest = {"mapless": (None, []), "perception": (None, []), "ldmap": (None, [])}
    rows = []

    with rosbag.Bag(args.bag) as bag:
        t_start = bag.get_start_time() + args.start
        t_end = t_start + args.duration
        topics = ["/maplesslm/scene_navi_map", "/perception/nv_cameras/road_geometry",
                  "/ehr/ldmap/centerline"]
        for topic, msg, t in bag.read_messages(topics=topics,
                                              start_time=rospy.Time.from_sec(t_start),
                                              end_time=rospy.Time.from_sec(t_end)):
            ts = t.to_sec()
            # 用话题名分发：rosbag 给的消息类可能是动态类，
            # rosbag 自己反序列化出来的对象不一定 isinstance 我们 import 的类型。
            if topic == "/maplesslm/scene_navi_map":
                lanes = mapless_lanes(msg)
                latest["mapless"] = (ts, lanes)
                lane_id = msg.vehicleState.curLaneId
                for x in stations:
                    vals = {}
                    for k in ("mapless", "perception", "ldmap"):
                        tmsg, lanes_k = latest[k]
                        if tmsg is None or ts - tmsg > args.hold:
                            vals[k] = None
                        else:
                            vals[k] = pick(lanes_k, x)
                    rows.append([round(ts, 3), x, lane_id,
                                 vals["mapless"], vals["perception"], vals["ldmap"]])
            elif topic == "/perception/nv_cameras/road_geometry":
                latest["perception"] = (ts, perception_lanes(msg))
            elif topic == "/ehr/ldmap/centerline":
                latest["ldmap"] = (ts, cloud_polylines(msg))

    if not rows:
        print("没有读到数据，检查话题名或时间窗")
        return 1

    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["stamp", "x", "curLaneId", "mapless_y", "perception_y", "ldmap_y"])
            for r in rows:
                w.writerow(["" if v is None else (round(v, 3) if isinstance(v, float) else v)
                            for v in r])
        print("CSV 写入 %s（%d 行）" % (args.csv, len(rows)))

    print("\n三路中心线横向位置对比（站点 x = 自车前方米数）")
    print("%6s %8s %8s %8s %10s %10s %10s" %
          ("x(m)", "mapless", "感知", "LDMap", "|m-p|中位", "|m-p|p95", "|m-p|最大"))
    for x in stations:
        sel = [r for r in rows if r[1] == x]
        m = [r[3] for r in sel if r[3] is not None]
        p = [r[4] for r in sel if r[4] is not None]
        l = [r[5] for r in sel if r[5] is not None]
        both = [(r[3], r[4]) for r in sel if r[3] is not None and r[4] is not None]
        d = sorted(abs(a - b) for a, b in both)
        med = d[len(d) // 2] if d else float("nan")
        p95 = d[int(len(d) * 0.95)] if d else float("nan")
        mx = d[-1] if d else float("nan")
        print("%6.0f %8s %8s %8s %10.3f %10.3f %10.3f" % (
            x,
            "%.2f(%d%%)" % (sorted(m)[len(m) // 2], 100 * len(m) / len(sel)) if m else "-",
            "%.2f(%d%%)" % (sorted(p)[len(p) // 2], 100 * len(p) / len(sel)) if p else "-",
            "%.2f(%d%%)" % (sorted(l)[len(l) // 2], 100 * len(l) / len(sel)) if l else "-",
            med, p95, mx))

    worst = [(abs(r[3] - r[4]), r) for r in rows
             if r[3] is not None and r[4] is not None]
    worst.sort(key=lambda t: -t[0])
    print("\nmapless vs 感知 偏差最大的 5 个（时刻, 站点, mapless_y, 感知_y, LDMap_y, laneId）:")
    for d, r in worst[:5]:
        print("  %.3f  x=%.0f m  %.2f vs %.2f  (ldmap %s)  lane %s" %
              (r[0], r[1], r[3], r[4],
               "-" if r[5] is None else "%.2f" % r[5], r[2]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
