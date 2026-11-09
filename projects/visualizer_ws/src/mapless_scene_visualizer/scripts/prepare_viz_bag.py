#!/usr/bin/env python3
"""把一个 rsclbag 转成 rviz 直接能放的「可视化包」。

为什么要这一步：
  - `/ehr/ldmap` 是 roadstruct/RoadStruct，本地没这个消息包，而且它的 centerPoints
    是 GCJ-02 经纬度，rviz 画不出来；
  - 这里把它按**每一个 mapless 帧**转成 base_link 自车系点云，
    发到 `/ehr/ldmap/centerline`（和 C++ 节点、设备侧派生话题同名），
    并多带一个 `lane_id` 字段，下游要按车道 id 配对时用得上；
  - 输出包只含三个话题，都是工作区里有的消息类型，rosbag play 不需要额外消息包。

用法:
    python3 prepare_viz_bag.py <源 bag> <输出 bag> [--topics ...]

输出:
    /maplesslm/scene_navi_map                 原样拷贝
    /perception/nv_cameras/road_geometry      原样拷贝（没有就不写）
    /ehr/ldmap/centerline                     PointCloud2（base_link, x/y/z + lane_id）
                                              header.stamp 保留 LD 自己的时间，便于算延迟
"""
import argparse
import bisect
import os
import sys

import genpy.dynamic
import numpy as np
import rosbag  # noqa: E402
from rospy import Time

# 同 feature2_centerline_offsets.py：从 devel/lib 的 wrapper 启动时补上脚本真实目录
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import viz_common as vc  # noqa: E402


class BagReader(object):
    """按 bag 自带的定义动态生成消息类，不需要事先编译消息包。"""

    def __init__(self, path):
        self.bag = rosbag.Bag(path)
        self._cls = {}

    def has(self, topic):
        return bool(next(iter(self.bag._get_connections(topic)), None))

    def cls(self, topic):
        conn = next(iter(self.bag._get_connections(topic)))
        if conn.datatype not in self._cls:
            self._cls.update(genpy.dynamic.generate_dynamic(conn.datatype, conn.msg_def))
        return self._cls[conn.datatype]

    def collect(self, topic):
        if not self.has(topic):
            return []
        C = self.cls(topic)
        out = []
        for _, raw, t in self.bag.read_messages(topics=[topic], raw=True):
            m = C()
            m.deserialize(raw[1])
            out.append((t.to_sec(), m))
        out.sort(key=lambda x: x[0])
        return out


def near(seq, t):
    if not seq:
        return None
    ts = [s for s, _ in seq]
    i = bisect.bisect_left(ts, t)
    cand = [k for k in (i - 1, i) if 0 <= k < len(seq)]
    return seq[min(cand, key=lambda k: abs(ts[k] - t))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('out')
    ap.add_argument('--mapless-topic', default='/maplesslm/scene_navi_map')
    ap.add_argument('--perception-topic', default='/perception/nv_cameras/road_geometry')
    ap.add_argument('--ldmap-topic', default='/ehr/ldmap')
    ap.add_argument('--ins-topic', default='/sensor/ins_location')
    ap.add_argument('--out-topic', default='/ehr/ldmap/centerline')
    args = ap.parse_args()

    R = BagReader(args.src)
    mapless = R.collect(args.mapless_topic)
    if not mapless:
        sys.exit('源包里没有 %s' % args.mapless_topic)
    ldmap = R.collect(args.ldmap_topic)
    ins = R.collect(args.ins_topic)
    if ldmap and not ins:
        sys.exit('源包里有 LD 但没有 %s，无法把经纬度转到自车系' % args.ins_topic)
    perception = R.collect(args.perception_topic)

    n_ld = 0
    with rosbag.Bag(args.out, 'w') as wb:
        for t, m in mapless:
            wb.write(args.mapless_topic, m, Time.from_sec(t))
        for t, m in perception:
            wb.write(args.perception_topic, m, Time.from_sec(t))

        # 每个 mapless 帧都按「最近的 LD 帧 + 该时刻的自车位姿」重算一遍坐标，
        # 这样车在动的时候 LD 青线不会粘在自车上。
        for t, _ in mapless:
            tl = near(ldmap, t)
            ti = near(ins, t)
            if tl is None or ti is None:
                continue
            _, lm = tl
            _, im = ti
            xs, ys, ids = [], [], []
            for ln in lm.lanes:
                pts = vc.lonlat_to_ego([(p.x, p.y) for p in ln.centerPoints],
                                       im.latitude, im.longitude, im.yaw)
                if len(pts) < 2:
                    continue
                xs.append(pts)
                ids.append([ln.id] * len(pts))
            if not xs:
                continue
            xy = np.vstack(xs)
            lid = np.concatenate([np.asarray(a, dtype=np.uint32) for a in ids])
            wb.write(args.out_topic,
                     vc.make_centerline_cloud(xy, lid, 'base_link', Time.from_sec(tl[0])),
                     Time.from_sec(t))
            n_ld += 1

    print('mapless %d 帧, 感知 %d 帧, LD 帧 %d 个, 生成 %s %d 帧'
          % (len(mapless), len(perception), len(ldmap), args.out_topic, n_ld))
    print('输出 %s' % args.out)
    R.bag.close()


if __name__ == '__main__':
    main()
