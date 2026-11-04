#!/usr/bin/env python3
"""对 `rscl_channel echo` 导出的 scene_navi_map 做普查，可单包也可两包对比。

用法:
    python3 -I map_census.py <dump.txt>               单个包
    python3 -I map_census.py <旧.txt> <新.txt>         新旧对比

dumps 由下面命令产生（800 帧约 260 MB，够统计用）:
    rscl_channel echo -b <包> /maplesslm/scene_navi_map -n 800 -o /tmp/map_x.txt

输出的是 L0 级硬指标：地图类型、车道/车道线/红绿灯数量、自车所在车道有没有匹配上。
不做几何比对（那是 compare_maps.py 的事）。
"""
import json
import sys
from collections import Counter


def iter_msgs(path):
    """从 rscl_channel 的文本输出里流式抠出 JSON 消息。"""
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


def census(path):
    n = 0
    stamps = []
    map_type = Counter()
    map_quality = Counter()
    lanes = []
    lines = []
    lights = []
    light_status = Counter()
    lights_bound = 0          # 有 laneIdVector 的灯（绑上车道的）
    ego_ok = 0                # curLaneId 非空且能在 lanes 里找到
    ego_zero = 0              # curLaneId 为 0
    ego_dangling = 0          # curLaneId 非 0 但 lanes 里没有
    cur_lane_changes = 0
    last_cur_lane = None
    map_type_runs = []        # [(起始帧号, 连续帧数, mapType)]，用来看什么时候降级

    for msg in iter_msgs(path):
        rs = msg.get("roadStructure") or {}
        mh = rs.get("mapHeader") or {}
        mt = mh.get("mapType", -1)
        n += 1
        stamps.append(mh.get("timestampNs", 0))
        map_type[mt] += 1
        map_quality[rs.get("mapQuality", -1)] += 1
        if map_type_runs and map_type_runs[-1][2] == mt:
            map_type_runs[-1][1] += 1
        else:
            map_type_runs.append([n, 1, mt])

        lane_list = rs.get("lanes") or []
        lanes.append(len(lane_list))
        lines.append(len(rs.get("lines") or []))
        light_list = rs.get("trafficLights") or []
        lights.append(len(light_list))
        for tl in light_list:
            # 颜色不在 light 上，在 signals[] 里；一个灯可以有多个箭头
            for sig in (tl.get("signals") or []):
                light_status[sig.get("status", -1)] += 1
            if tl.get("laneIdVector") or tl.get("laneId"):
                lights_bound += 1

        # 自车所在车道在 vehicleState.curLaneId；roadStructure.curStatus 通常没填
        vs = msg.get("vehicleState") or {}
        cur = vs.get("curLaneId", 0)
        if cur == 0:
            ego_zero += 1
        elif any(l.get("id") == cur for l in lane_list):
            ego_ok += 1
        else:
            ego_dangling += 1
        if last_cur_lane is not None and cur != last_cur_lane and cur != 0 and last_cur_lane != 0:
            cur_lane_changes += 1
        last_cur_lane = cur

    def stat(v):
        if not v:
            return (0, 0, 0)
        return (sum(v) / len(v), min(v), max(v))

    span = (max(stamps) - min(stamps)) / 1e9 if len(stamps) > 1 else 0
    res = {
        "frames": n,
        "span_s": span,
        "freq_hz": (n / span) if span > 0 else 0,
        "map_type": map_type,
        "map_quality": map_quality,
        "lanes": stat(lanes),
        "lines": stat(lines),
        "lights": stat(lights),
        "light_status": light_status,
        "lights_bound": lights_bound,
        "ego_ok": ego_ok,
        "ego_zero": ego_zero,
        "ego_dangling": ego_dangling,
        "cur_lane_changes": cur_lane_changes,
        "map_type_runs": map_type_runs,
    }
    return res


TYPE_NAME = {
    -1: "缺失", 0: "UNKNOWN", 1: "HDMAP", 2: "HQMAP", 3: "SDMAP", 4: "MemMap",
    5: "OLMAP", 6: "Fusion", 7: "UNFRESH_HDMAP", 8: "LDMAP",
    9: "UNFRESH_LDMAP", 10: "NOT_ROUTE_LDMAP", 11: "LDMAP_FUSION",
}

LIGHT_NAME = {-1: "缺失", 0: "Unknown", 1: "Invalid", 2: "Off", 3: "Green",
              4: "Yellow", 5: "Red", 6: "GreenFlash", 7: "YellowFlash"}


def fmt_counter(c, names=None):
    parts = []
    for k, v in sorted(c.items(), key=lambda kv: -kv[1]):
        name = names.get(k, str(k)) if names else str(k)
        parts.append(f"{name}×{v}")
    return " ".join(parts) if parts else "-"


def show(tag, r):
    print(f"--- {tag} ---")
    print(f"帧数            {r['frames']}")
    print(f"时长            {r['span_s']:.2f} s")
    print(f"频率            {r['freq_hz']:.2f} Hz")
    print(f"mapType         {fmt_counter(r['map_type'], TYPE_NAME)}")
    print(f"mapQuality      {fmt_counter(r['map_quality'])}")
    m, lo, hi = r["lanes"]
    print(f"lanes/帧        均值 {m:.1f}  min {lo}  max {hi}")
    m, lo, hi = r["lines"]
    print(f"lines/帧        均值 {m:.1f}  min {lo}  max {hi}")
    m, lo, hi = r["lights"]
    print(f"红绿灯/帧       均值 {m:.2f}  min {lo}  max {hi}")
    print(f"灯状态           {fmt_counter(r['light_status'], LIGHT_NAME)}")
    print(f"灯绑了车道       {r['lights_bound']} 个灯次")
    print(f"curLaneId 有效   {r['ego_ok']} 帧")
    print(f"curLaneId 为 0   {r['ego_zero']} 帧")
    print(f"curLaneId 悬空   {r['ego_dangling']} 帧  ← 非 0 但在 lanes 里找不到")
    print(f"自车道切换次数   {r['cur_lane_changes']}")
    runs = r["map_type_runs"]
    if len(runs) > 1:
        seg = " ".join(f"#{a}({b}帧){TYPE_NAME.get(t, t)}" for a, b, t in runs)
        print(f"mapType 分段     {seg}")


def main():
    if len(sys.argv) not in (2, 3):
        print(__doc__)
        return 2
    a = census(sys.argv[1])
    show(sys.argv[1], a)
    if len(sys.argv) == 3:
        b = census(sys.argv[2])
        print()
        show(sys.argv[2], b)
        print()
        print("=== 变化 ===")
        for key, label, unit in [("frames", "帧数", ""), ("freq_hz", "频率", " Hz"),
                                 ("ego_ok", "有效自车道帧", ""),
                                 ("ego_zero", "自车道为 0 帧", ""),
                                 ("ego_dangling", "自车道悬空帧", ""),
                                 ("lights_bound", "灯-车道绑定数", "")]:
            va, vb = a[key], b[key]
            if isinstance(va, float):
                print(f"{label:14s} {va:.2f}{unit} → {vb:.2f}{unit}")
            else:
                print(f"{label:14s} {va}{unit} → {vb}{unit}")
        print(f"{'lanes 均值':14s} {a['lanes'][0]:.1f} → {b['lanes'][0]:.1f}")
        print(f"{'lights 均值':14s} {a['lights'][0]:.2f} → {b['lights'][0]:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
