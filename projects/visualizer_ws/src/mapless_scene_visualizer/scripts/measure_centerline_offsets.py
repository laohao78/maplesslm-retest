#!/usr/bin/env python3
"""量"自车所在车道的中心线，几何跟的是 LD 还是感知"。

这是功能②的**离线量测**（②-B 的雏形）：先按秒打出一行行数，报告形态之后再套。
RViz 里的功能② 节点（`feature2_centerline_offsets.py`）用的是同一份几何口径
（`centerline_geom.py`），所以这里的数和画面上的读数应当一致。

用法（需要 source ROS，因为要 import rosbag）:
    source /opt/ros/noetic/setup.bash
    python3 <包>/scripts/measure_centerline_offsets.py <带 INS 的包> <epoch_sec> [--step 4 --span 16]

口径（2026-11-09 在 00205 上定下来的，实现在 centerline_geom.py，别在这里抄第二份）:
  1. /ehr/ldmap 的 lane.centerPoints 是 GCJ-02 经纬度（x=lon, y=lat），
     先转 WGS84，再按自车 INS 的经纬度 + yaw 做局部 ENU 差，得到自车系 (x 前, y 左)。
  2. mapless / 感知的点已经是 base_link 自车系，直接用。
  3. 自车车道 = mapless 里 x 区间跨 0 且 |y| 最小的那条；
     LD 取同 id 的车道（id 继承是实测规律，不是接口约定）。
  4. 感知中心线有自己的 trackId，不能按 id 配，只能按几何配；同时给出配对裕度，
     裕度 < 0.3 m 说明可能配到了隔壁车道，该行标 *。
  5. 报横向 y 差（同 x 处 y 相减），不报最近点距离。

输出每 --step 秒一行:
    t-T   车道 id   mapless_y   LD_y   mp-LD   mp-感知(trackId, 配对裕度)
"""
import argparse
import bisect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import centerline_geom as g  # noqa: E402
import rosbag  # noqa: E402


def collect(bag, topic):
    return sorted((s.to_sec(), m) for _, m, s in bag.read_messages(topics=[topic]))


def near(seq, t):
    if not seq:
        return None
    ts = [s for s, _ in seq]
    i = bisect.bisect_left(ts, t)
    cand = [k for k in (i - 1, i) if 0 <= k < len(seq)]
    return seq[min(cand, key=lambda k: abs(ts[k] - t))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('bag')
    ap.add_argument('epoch', type=float)
    ap.add_argument('--step', type=float, default=4.0)
    ap.add_argument('--span', type=float, default=16.0)
    args = ap.parse_args()

    bag = rosbag.Bag(args.bag)
    ins = collect(bag, '/sensor/ins_location')
    if not ins:
        sys.exit('包里没有 /sensor/ins_location，无法把 LD 的经纬度转到自车系')
    mp_seq = collect(bag, '/maplesslm/scene_navi_map')
    pc_seq = collect(bag, '/perception/nv_cameras/road_geometry')
    ld_seq = collect(bag, '/ehr/ldmap')

    print('t-T    车道 id        mapless_y    LD_y    mp-LD    mp-感知')
    t = args.epoch - args.span
    while t <= args.epoch + args.span + 1e-6:
        tm = near(mp_seq, t)
        if tm is None:
            break
        lanes = {ln.id: g.lane_arrays(ln.centerPoints)
                 for ln in tm[1].roadStructure.lanes if len(ln.centerPoints)}
        eid, my = g.ego_lane_y(lanes)
        if eid is None:
            print('%+6.1f  (此刻无跨自车的 mapless 车道)' % (t - args.epoch))
            t += args.step
            continue

        ldy = None
        tl = near(ld_seq, t)
        if tl is not None:
            ins_at = near(ins, tl[0])[1]      # LD 是 GCJ-02 经纬度，要用同一时刻的 INS 位姿转
            for ln in tl[1].lanes:
                if ln.id == eid and len(ln.centerPoints):
                    ego_xy = g.lonlat_to_ego([(q.x, q.y) for q in ln.centerPoints],
                                             ins_at.latitude, ins_at.longitude, ins_at.yaw)
                    _, ldy = g.ego_lane_y({0: ego_xy})
                    break

        py = pid = margin = None
        tp = near(pc_seq, t)
        if tp is not None:
            pr = g.pair_perception(lanes[eid], tp[1].roadGeometry.centerlineResults)
            if pr is not None:
                pid, py, _, margin, _ = pr

        fmt = lambda v: '%+7.2f' % v if v is not None else '   -   '
        if py is None:
            cs = '   -   '
        else:
            cs = fmt(my - py)
            flag = '*' if (margin is not None and margin < 0.3) else ' '
            cs += ' (id %d, 裕度 %.2f)%s' % (pid, margin, flag)
        print('%+6.1f  %-12d %s %s %s %s' % (
            t - args.epoch, eid, fmt(my), fmt(ldy),
            fmt(my - ldy if ldy is not None else None), cs))
        t += args.step

    bag.close()


if __name__ == '__main__':
    main()
