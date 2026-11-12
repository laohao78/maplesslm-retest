#!/usr/bin/env python3
"""可视化功能公共库（ROS 侧：Marker / PointCloud2 / 缓存）。

分两层：
  - `centerline_geom.py`：中心线几何口径（经纬度、自车系、配线），**纯 numpy、不碰 ROS**，
    离线报告工具（`python3 -I`）也 import 它；
  - 本文件：ROS 消息对象的读写和 Marker 生成，只有 RViz 里的功能节点用。

几何函数在这里 **re-export** 了一份，老的 `vc.ego_lane_y(...)` 写法不用改；
新写的离线脚本请直接 `import centerline_geom`，别 import 本文件（它要 ROS 消息包）。

新功能的写法（照 feature2_centerline_offsets.py 抄）：
  1. 订阅需要的话题，把最新消息塞进 TopicCache；
  2. 几何统一到 base_link（x 向前、y 向左），带 id 的数据用 id 配、没 id 的用几何配；
  3. 用 make_line_markers / make_text_marker 造 MarkerArray，发到本节点的私有话题；
  4. 在 rviz 的 visualize.rviz 里加一个「功能N」分组，launch 里加一个开关参数。
"""
import numpy as np
from geometry_msgs.msg import Point
from sensor_msgs.msg import PointCloud2, PointField
from visualization_msgs.msg import Marker, MarkerArray

# 几何口径只在 centerline_geom 里实现一份，这里原样转出，避免上层改两次。
from centerline_geom import (  # noqa: F401  (re-export)
    ego_lane_y, gcj2wgs, group_by_lane, lane_arrays, lonlat_to_ego, pair_perception,
    point_at_x, replan, wgs2gcj, window_delta)

# 三路来源统一配色，和 C++ 节点、rviz 分组保持一致
COLOR_MAPLESS = (0.10, 0.85, 0.30)
COLOR_PERCEPTION = (1.00, 0.55, 0.05)
COLOR_LDMAP = (0.00, 0.85, 1.00)
COLOR_TEXT = (1.00, 1.00, 1.00)
# 三路基本重合时读数/结论用绿色，差得较多时用红色（功能②）
COLOR_AGREE = (0.15, 1.00, 0.35)
COLOR_DIVERGE = (1.00, 0.25, 0.20)


# ---------------------------------------------------------------- 点云
def make_centerline_cloud(points_xy, lane_ids, frame_id, stamp):
    """LD 中心线点云：x/y/z float32 + lane_id uint32。

    lane_id 是本地约定（设备侧派生话题没有这个字段），下游按需读；
    没有这个字段的点云按“无 id”处理，只画不配。
    """
    pts = np.asarray(points_xy, dtype=np.float32).reshape(-1, 2)
    ids = np.asarray(lane_ids, dtype=np.uint32).reshape(-1)
    dt = np.dtype([('x', '<f4'), ('y', '<f4'), ('z', '<f4'), ('lane_id', '<u4')])
    arr = np.zeros(len(pts), dtype=dt)
    arr['x'], arr['y'] = pts[:, 0], pts[:, 1]
    arr['lane_id'] = ids[:len(pts)]
    msg = PointCloud2()
    msg.header.frame_id = frame_id
    msg.header.stamp = stamp
    msg.height = 1
    msg.width = len(arr)
    msg.fields = [PointField('x', 0, PointField.FLOAT32, 1),
                  PointField('y', 4, PointField.FLOAT32, 1),
                  PointField('z', 8, PointField.FLOAT32, 1),
                  PointField('lane_id', 12, PointField.UINT32, 1)]
    msg.is_bigendian = False
    msg.point_step = 16
    msg.row_step = 16 * len(arr)
    msg.is_dense = True
    msg.data = arr.tobytes()
    return msg


def read_cloud(msg):
    """PointCloud2 -> (Nx2 xy, N lane_id 或 None)。按 fields 的 offset/size 读，不假设布局。"""
    if msg.width * msg.height == 0:
        return np.zeros((0, 2)), None
    fields = {f.name: f for f in msg.fields}
    if 'x' not in fields or 'y' not in fields:
        return np.zeros((0, 2)), None
    n, step = msg.width * msg.height, msg.point_step
    buf = np.frombuffer(msg.data, dtype=np.uint8)[:n * step].reshape(n, step)

    _DT = {1: 'i1', 2: 'u1', 3: '<i2', 4: '<u2', 5: '<i4', 6: '<u4', 7: '<f4', 8: '<f8'}
    _SZ = {1: 1, 2: 1, 3: 2, 4: 2, 5: 4, 6: 4, 7: 4, 8: 8}

    def col(name):
        f = fields[name]
        size = _SZ[f.datatype]
        return buf[:, f.offset:f.offset + size].copy().view(np.dtype(_DT[f.datatype])).ravel()

    xy = np.stack([col('x'), col('y')], axis=1).astype(np.float64)
    ids = col('lane_id').astype(np.uint32) if 'lane_id' in fields else None
    ok = np.isfinite(xy).all(axis=1)
    return xy[ok], (ids[ok] if ids is not None else None)


# ---------------------------------------------------------------- marker
def _line_marker(ns, mid, pts, rgb, width, alpha, z, frame_id, stamp):
    m = Marker()
    m.header.frame_id = frame_id
    m.header.stamp = stamp
    m.ns = ns
    m.id = mid
    m.type = Marker.LINE_STRIP
    m.action = Marker.ADD
    m.pose.orientation.w = 1.0
    m.scale.x = width
    m.color.r, m.color.g, m.color.b, m.color.a = rgb[0], rgb[1], rgb[2], alpha
    m.points = [Point(float(x), float(y), float(z)) for x, y in pts]
    return m


def make_line_markers(items, frame_id, stamp):
    """items: [(ns, id, Nx2, rgb, width, alpha, z)]"""
    arr = MarkerArray()
    for ns, mid, pts, rgb, width, alpha, z in items:
        if len(pts) < 2:
            continue
        arr.markers.append(_line_marker(ns, mid, pts, rgb, width, alpha, z, frame_id, stamp))
    return arr


def make_delete_marker(ns, mid, frame_id, stamp):
    """通知 RViz 删掉某个 ns/id 的旧 marker。

    MarkerArray 里没有某个 ns 时 RViz 会留着上一帧的线（比如感知这一帧配不上，
    橙色旧线就还挂在画面上），所以缺数据时要显式 DELETE。
    """
    m = Marker()
    m.header.frame_id = frame_id
    m.header.stamp = stamp
    m.ns = ns
    m.id = mid
    m.action = Marker.DELETE
    return m


def make_text_marker(text, xy, frame_id, stamp, size=1.3, ns='text', mid=0, z=0.5,
                     color=None):
    m = Marker()
    m.header.frame_id = frame_id
    m.header.stamp = stamp
    m.ns = ns
    m.id = mid
    m.type = Marker.TEXT_VIEW_FACING
    m.action = Marker.ADD
    m.pose.position.x, m.pose.position.y, m.pose.position.z = float(xy[0]), float(xy[1]), z
    m.pose.orientation.w = 1.0
    m.scale.z = size
    rgb = COLOR_TEXT if color is None else color
    m.color.r, m.color.g, m.color.b, m.color.a = tuple(rgb) + (1.0,)
    m.text = text
    return m


def make_arrow(xy, frame_id, stamp, length=5.0, width=1.2, ns='ego', mid=0):
    m = Marker()
    m.header.frame_id = frame_id
    m.header.stamp = stamp
    m.ns = ns
    m.id = mid
    m.type = Marker.ARROW
    m.action = Marker.ADD
    m.pose.position.x, m.pose.position.y = float(xy[0]), float(xy[1])
    m.pose.orientation.w = 1.0
    m.scale.x, m.scale.y, m.scale.z = length, width, width
    m.color.r = m.color.g = m.color.b = m.color.a = 1.0
    return m


# ---------------------------------------------------------------- 缓存
class TopicCache(object):
    """只留最新一条（可视化不看历史），带时间戳和可选的历史窗口。"""

    def __init__(self):
        self.stamp = None
        self.msg = None

    def put(self, msg, stamp):
        # 只留最近收到的一条，**不按时间戳大小过滤**：回放器回拉时 /clock 会倒退，
        # 按 stamp 比较会把新收到的旧帧丢掉，读数就冻在上一次的位置（功能② 踩过）。
        self.stamp = stamp
        self.msg = msg

    def ok(self):
        return self.msg is not None
