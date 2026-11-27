#!/usr/bin/env python3
"""中心线几何口径库（纯 numpy，不 import 任何 ROS 消息类型）。

为什么单独一层：同一个口径有两个使用场景——RViz 里的功能节点（有 ROS，用
`viz_common.py`）和离线报告工具（`python3 -I` 读包，拿不到 PYTHONPATH）。
以前离线脚本只能把 `gcj2wgs / ego_lane_y / pair_perception` 复制一份，
口径一改就是两处改。现在两边都 import 本文件，只有一份实现。

口径（2026-11-09 在 00205 上定下来的）：
  1. `/ehr/ldmap` 的 lane.centerPoints 是 GCJ-02 经纬度（x=lon, y=lat），
     先转 WGS84，再按自车 INS 的经纬度 + yaw 做局部 ENU 差，得到自车系 (x 前, y 左)。
     不要用 odom↔ENU 相似变换——拟合比例 1.0086，几百米外带几米误差。
  2. mapless / 感知的点已经是 base_link 自车系，直接用。
  3. 自车车道 = x 区间跨 0 且 |y| 最小的那条。
  4. 感知中心线有自己的 trackId，和 lane.id 不是一套编号，只能按几何配。
  5. 横向偏差 = 同 x 处 y 线性插值后相减，不是最近点距离。

`lane_arrays` / `pair_perception` 只读消息对象的属性（`p.x/p.y`、`cl.pointsBv`、
`cl.trackId`），所以传 ROS 消息进来也不会触发 import，纯离线下同样可用。
"""
import math

import numpy as np

# ---------------------------------------------------------------- 经纬度
_A = 6378245.0
_EE = 0.00669342162296594323


def _tf_lat(x, y):
    r = -100.0 + 2.0 * x + 3.0 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(y * math.pi) + 40.0 * math.sin(y / 3.0 * math.pi)) * 2.0 / 3.0
    r += (160.0 * math.sin(y / 12.0 * math.pi) + 320 * math.sin(y * math.pi / 30.0)) * 2.0 / 3.0
    return r


def _tf_lon(x, y):
    r = 300.0 + x + 2.0 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * math.sqrt(abs(x))
    r += (20.0 * math.sin(6.0 * x * math.pi) + 20.0 * math.sin(2.0 * x * math.pi)) * 2.0 / 3.0
    r += (20.0 * math.sin(x * math.pi) + 40.0 * math.sin(x / 3.0 * math.pi)) * 2.0 / 3.0
    r += (150.0 * math.sin(x / 12.0 * math.pi) + 300.0 * math.sin(x / 30.0 * math.pi)) * 2.0 / 3.0
    return r


def wgs2gcj(lat, lon):
    dlat = _tf_lat(lon - 105.0, lat - 35.0)
    dlon = _tf_lon(lon - 105.0, lat - 35.0)
    rad = lat / 180.0 * math.pi
    magic = 1 - _EE * math.sin(rad) ** 2
    sq = math.sqrt(magic)
    dlat = (dlat * 180.0) / ((_A * (1 - _EE)) / (magic * sq) * math.pi)
    dlon = (dlon * 180.0) / (_A / sq * math.cos(rad) * math.pi)
    return lat + dlat, lon + dlon


def gcj2wgs(lat, lon):
    wlat, wlon = lat, lon
    for _ in range(5):
        glat, glon = wgs2gcj(wlat, wlon)
        wlat -= glat - lat
        wlon -= glon - lon
    return wlat, wlon


def lonlat_to_ego(points_lonlat, lat0, lon0, yaw):
    """GCJ-02 经纬度 -> 自车系 (x 前, y 左)。points_lonlat 是 [(lon, lat), ...]"""
    pts = np.asarray(points_lonlat, dtype=np.float64)
    if pts.size == 0:
        return np.zeros((0, 2))
    la = np.empty(len(pts))
    lo = np.empty(len(pts))
    for i in range(len(pts)):
        la[i], lo[i] = gcj2wgs(pts[i, 1], pts[i, 0])
    dE = (lo - lon0) * math.cos(math.radians(lat0)) * 111320.0
    dN = (la - lat0) * 110540.0
    return np.stack([dE * math.sin(yaw) + dN * math.cos(yaw),
                     -dE * math.cos(yaw) + dN * math.sin(yaw)], axis=-1)


def replan(pts, yaw_src, pos_src, yaw_ref, pos_ref):
    """自车系(src 时刻) -> 自车系(ref 时刻)，纯刚体，pos 是 (E, N)。

    旋转约定必须与 `lonlat_to_ego` 一致（yaw 从正北顺时针，x 前 / y 左）：
        ego→ENU:  dE = sin(yaw)·x − cos(yaw)·y,  dN = cos(yaw)·x + sin(yaw)·y
        ENU→ego:  x = sin(yaw)·dE + cos(yaw)·dN,  y = −cos(yaw)·dE + sin(yaw)·dN
    2026-11-11 修：原来按标准数学转角写（cos/−sin），和 `lonlat_to_ego` 差了
    90°−yaw，yaw≈90° 时能把 1 m 的前向点搬到 9 m 外。此前没有调用方，所以没暴露。
    """
    if len(pts) == 0:
        return pts
    s, c = math.sin(yaw_src), math.cos(yaw_src)
    E = s * pts[:, 0] - c * pts[:, 1] + pos_src[0]
    N = c * pts[:, 0] + s * pts[:, 1] + pos_src[1]
    dE = E - pos_ref[0]
    dN = N - pos_ref[1]
    sr, cr = math.sin(yaw_ref), math.cos(yaw_ref)
    return np.stack([sr * dE + cr * dN, -cr * dE + sr * dN], axis=-1)


def enu_of(lat, lon, lat0, lon0):
    """经纬度 → 局部 (E, N)，与 `lonlat_to_ego` 用同一套平面近似。"""
    dE = (lon - lon0) * math.cos(math.radians(lat0)) * 111320.0
    dN = (lat - lat0) * 110540.0
    return (dE, dN)


# ---------------------------------------------------------------- 车道
def lane_arrays(centerpoints):
    """centerPoints（Point 列表，x=lon/y=lat 或 x/y 自车系）-> Nx2"""
    if not centerpoints:
        return np.zeros((0, 2))
    return np.array([(p.x, p.y) for p in centerpoints], dtype=np.float64)


def ego_lane_y(lanes, x=0.0):
    """lanes: {id: Nx2 自车系}；返回跨 x 且 |y| 最小的那条 (id, y)"""
    cand = []
    for lid, p in lanes.items():
        if len(p) < 2 or p[:, 0].min() > x or p[:, 0].max() < x:
            continue
        order = np.argsort(p[:, 0])
        cand.append((lid, float(np.interp(x, p[order, 0], p[order, 1]))))
    if not cand:
        return None, None
    return min(cand, key=lambda kv: abs(kv[1]))


def pair_perception(lane_xy, centerlines, x0=-20.0, x1=20.0, step=2.0, want_x=0.0):
    """给自车车道配一条感知中心线（感知有自己的 trackId，但不是 lane id，只能按几何配）。

    在自车车道覆盖的 x 区间（两侧截到 [x0, x1]）上每 step 米插值 y，取平均 |Δy| 最小的。
    返回 (trackId, y@want_x, 平均|Δy|, 配对裕度, 参与点数)；配不上返回 None。
    """
    if lane_xy is None or len(lane_xy) < 2 or not centerlines:
        return None
    lane = lane_xy[np.argsort(lane_xy[:, 0])]
    lo = max(x0, float(lane[:, 0].min()))
    hi = min(x1, float(lane[:, 0].max()))
    if hi - lo < 5.0:
        return None
    xs = np.arange(lo, hi + 1e-9, step)

    scored = []
    for cl in centerlines:
        p = lane_arrays(getattr(cl, 'pointsBv', None))
        if len(p) < 2:
            continue
        p = p[np.argsort(p[:, 0])]
        xs_ok = xs[(xs >= p[:, 0].min()) & (xs <= p[:, 0].max())]
        if xs_ok.size < 3 or xs_ok[-1] - xs_ok[0] < 5.0:
            continue
        dy = np.interp(xs_ok, p[:, 0], p[:, 1]) - np.interp(xs_ok, lane[:, 0], lane[:, 1])
        y0 = (float(np.interp(want_x, p[:, 0], p[:, 1]))
              if p[:, 0].min() <= want_x <= p[:, 0].max() else None)
        scored.append((float(np.mean(np.abs(dy))), getattr(cl, 'trackId', -1), y0, p))
    if not scored:
        return None
    scored.sort(key=lambda r: r[0])
    best, second = scored[0], (scored[1] if len(scored) > 1 else None)
    margin = (second[0] - best[0]) if second else float('inf')
    return best[1], best[2], best[0], margin, best[3]


def point_at_x(points, x=0.0):
    if len(points) < 2:
        return None
    p = points[np.argsort(points[:, 0])]
    if p[:, 0].min() > x or p[:, 0].max() < x:
        return None
    return float(np.interp(x, p[:, 0], p[:, 1]))


def window_diffs(lane_xy, other_xy, half=10.0, step=2.0):
    """两条中心线在 x∈[-half, half] 上每 step 米插值相减 → (xs, Δ)。

    Δ = 本车道 y − 对方 y，正数表示本车道在左。重叠不足 2 m 返回 None。
    连续性问题（②-C）要用逐站 Δ 来分解"整体平移"和"形状变化"，所以单独留一个
    返回原始序列的版本；`window_delta` 只是它的聚合。
    """
    if lane_xy is None or other_xy is None or len(lane_xy) < 2 or len(other_xy) < 2:
        return None
    a = lane_xy[np.argsort(lane_xy[:, 0])]
    b = other_xy[np.argsort(other_xy[:, 0])]
    lo = max(-half, float(a[:, 0].min()), float(b[:, 0].min()))
    hi = min(half, float(a[:, 0].max()), float(b[:, 0].max()))
    if hi - lo < 2.0:
        return None
    xs = np.arange(lo, hi + 1e-9, step)
    if xs.size < 2:
        xs = np.array([lo, hi])
    return xs, np.interp(xs, a[:, 0], a[:, 1]) - np.interp(xs, b[:, 0], b[:, 1])


def window_delta(lane_xy, other_xy, half=10.0, step=2.0):
    """两条中心线在 x∈[-half, half] 上逐站插值相减（功能② 的口径）。

    Δ = 本车道 y − 对方 y，正数表示本车道在左。
    返回 (平均Δ, 平均|Δ|, 最大|Δ|, 站数)；两条线在窗口里重叠不足 2 m 返回 None。

    2026-11-10 改口径：原来只比 x=0 一个断面，插值噪声和车头抖动都会直接进读数；
    功能② 要回答的是"整段贴谁"，所以取窗口内各站点的平均，同时把最大差一起报出来。
    """
    r = window_diffs(lane_xy, other_xy, half, step)
    if r is None:
        return None
    xs, d = r
    return (float(np.mean(d)), float(np.mean(np.abs(d))), float(np.max(np.abs(d))),
            int(xs.size))


def group_by_lane(xy, ids):
    """按 lane_id 切成 {id: Nx2}；没有 id 时整包当一条线，key 为 -1"""
    if ids is None or len(ids) == 0:
        return {-1: xy} if len(xy) else {}
    out = {}
    for lid in np.unique(ids):
        out[int(lid)] = xy[ids == lid]
    return out
