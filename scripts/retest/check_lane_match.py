#!/usr/bin/env python3
"""错车道检测（流 D，独立工具）：LD 同 id 车道 vs mapless 自车车道，逐帧横向差。

输入：
    stdin        /maplesslm/scene_navi_map 的 echo 文本流
    LD_DUMP      /ehr/ldmap 的 echo 输出文件
    INS_DUMP     /sensor/ins_location 的 echo 输出文件

口径：
    - 自车车道：roadStructure.lanes 中 x 跨 0 且 |y| 最小者；
    - LD 车道按 lane.id 取（LD 的 mapHeader 时间戳不可信）；
    - LD 是 GCJ-02 经纬度，用该帧之前最近的 INS 位姿（lat/lon/yaw）转到自车系；
    - 偏差：两条中心线在 x∈[-10,10] 每 2 m 插值相减，取平均 |Δy|。

输出：
    stdout        持续段表：start_s / end_s / dur_s / mean / max / frames / lane
    SERIES_OUT    逐帧序列（可选）：t_s, dy_mean, lane
环境变量：TH（默认 1.5 m）、MIN_S（默认 2 s）、HALF（默认 10）、STEP（默认 2）
"""
import bisect
import json
import math
import os
import sys

import numpy as np

TH = float(os.environ.get("TH", "1.5"))
MIN_S = float(os.environ.get("MIN_S", "2.0"))
HALF = float(os.environ.get("HALF", "10"))
STEP = float(os.environ.get("STEP", "2"))
NOISE = ("write /tmp/logs", "begin_time:", "end_time:", "Header:", "topic:", "bag_path:")

# ---------------------------------------------------------------- GCJ-02 -> 自车系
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
    """points_lonlat = [(lon, lat), ...] -> 自车系 (x 前, y 左)。"""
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


def window_mean_abs(a, b, half=HALF, step=STEP):
    """两条折线在 x∈[-half, half] 插值相减，返回平均 |Δy|；重叠 <2 m 返回 None。"""
    if a is None or b is None or len(a) < 2 or len(b) < 2:
        return None
    a = a[np.argsort(a[:, 0])]
    b = b[np.argsort(b[:, 0])]
    lo = max(-half, float(a[:, 0].min()), float(b[:, 0].min()))
    hi = min(half, float(a[:, 0].max()), float(b[:, 0].max()))
    if hi - lo < 2.0:
        return None
    xs = np.arange(lo, hi + 1e-9, step)
    if xs.size < 2:
        xs = np.array([lo, hi])
    return float(np.mean(np.abs(np.interp(xs, a[:, 0], a[:, 1]) -
                                np.interp(xs, b[:, 0], b[:, 1]))))


# ---------------------------------------------------------------- 读包
def msgs(path_or_stream):
    buf = ""
    for line in path_or_stream:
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
            o = json.JSONDecoder().raw_decode(buf)[0]
        except ValueError:
            if len(buf) > 8 << 20:
                buf = ""
            continue
        buf = ""
        yield o


def load_ins(path):
    rows = []
    for o in msgs(open(path)):
        t = (o.get("header") or {}).get("time", {}).get("nanoSec") or 0
        if t:
            rows.append((t, o.get("latitude"), o.get("longitude"), o.get("yaw")))
    rows.sort()
    return rows, [r[0] for r in rows]


def load_ld(path):
    """按 lane.id 建库；同一 id 用最后出现的一条。"""
    by_id = {}
    n = 0
    for o in msgs(open(path)):
        rs = o.get("roadStructure") or o
        n += 1
        for l in rs.get("lanes") or []:
            p = [(q["x"], q["y"]) for q in (l.get("centerPoints") or [])]
            if len(p) >= 2:
                by_id[l["id"]] = p
    return by_id, n


def ego_lane(lanes, x=0.0):
    """x 跨 0 且 |y| 最小的车道 id。"""
    best = None
    for lid, p in lanes.items():
        if p[:, 0].min() > x or p[:, 0].max() < x:
            continue
        y = float(np.interp(x, p[np.argsort(p[:, 0]), 0], p[np.argsort(p[:, 0]), 1]))
        if best is None or abs(y) < best[1]:
            best = (lid, abs(y))
    return best[0] if best else None


def wait_file(path, flag, timeout=600):
    """等后台导出结束（标志文件出现），最多 timeout 秒。"""
    import time
    t0 = time.time()
    while not os.path.exists(flag):
        if time.time() - t0 > timeout:
            print(f"ERROR: 等 {path} 超时", file=sys.stderr)
            sys.exit(1)
        time.sleep(0.5)


def main():
    ld, n_ld = load_ld(os.environ["LD_DUMP"])
    ins, ins_t = load_ins(os.environ["INS_DUMP"])
    if not ins:
        print("ERROR: 没有 INS 数据", file=sys.stderr)
        return 1
    series_path = os.environ.get("SERIES_OUT", "")

    t0 = None
    seg = None
    rows = []
    for o in msgs(sys.stdin):
        rs = o.get("roadStructure") or o
        tns = (rs.get("mapHeader") or {}).get("timestampNs") or 0
        if not tns:
            continue
        if t0 is None:
            t0 = tns
        rel = (tns - t0) / 1e9

        lanes = {}
        for l in rs.get("lanes") or []:
            p = np.array([(q["x"], q["y"]) for q in (l.get("centerPoints") or [])], dtype=float)
            if len(p) >= 2:
                lanes[l["id"]] = p
        eid = ego_lane(lanes)
        dy = None
        if eid is not None and eid in ld:
            i = max(0, min(bisect.bisect_right(ins_t, tns) - 1, len(ins) - 1))
            _, lat0, lon0, yaw = ins[i]
            if None not in (lat0, lon0, yaw):
                dy = window_mean_abs(lanes[eid], lonlat_to_ego(ld[eid], lat0, lon0, yaw))
        rows.append((rel, dy, eid))

        if dy is not None and dy > TH:
            if seg is None:
                seg = [rel, rel, [], eid]
            else:
                seg[1] = rel
                seg[3] = eid
            seg[2].append(dy)
        elif seg is not None:
            seg[1] = rel
            if seg[1] - seg[0] >= MIN_S:
                print("\t".join(f"{v}" for v in (
                    f"{seg[0]:.2f}", f"{seg[1]:.2f}", f"{seg[1]-seg[0]:.2f}",
                    f"{sum(seg[2])/len(seg[2]):.2f}", f"{max(seg[2]):.2f}",
                    len(seg[2]), seg[3])))
            seg = None
    if seg is not None and seg[1] - seg[0] >= MIN_S:
        print("\t".join(f"{v}" for v in (
            f"{seg[0]:.2f}", f"{seg[1]:.2f}", f"{seg[1]-seg[0]:.2f}",
            f"{sum(seg[2])/len(seg[2]):.2f}", f"{max(seg[2]):.2f}",
            len(seg[2]), seg[3])))

    if series_path:
        with open(series_path, "w") as f:
            f.write("t_s,dy_mean,lane\n")
            for rel, dy, eid in rows:
                f.write(f"{rel:.3f},{'' if dy is None else f'{dy:.3f}'},{'' if eid is None else eid}\n")
    print(f"# frames={len(rows)} LD_msgs={n_ld} TH={TH} MIN_S={MIN_S}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
