#!/usr/bin/env python3
"""对比两个 bag 的 odomstate：原始包 vs 新跑结果。"""
import json
import math
import sys


def parse(path):
    """从 rscl_channel echo 的文本输出里抠出 JSON 消息。"""
    msgs = []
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
                    msgs.append(json.loads("".join(buf)))
                except json.JSONDecodeError:
                    pass
    return msgs


def stats(vals):
    n = len(vals)
    if n == 0:
        return (0, 0, 0)
    mean = sum(vals) / n
    var = sum((v - mean) ** 2 for v in vals) / n
    return (mean, math.sqrt(var), max(abs(v) for v in vals))


def wrap(a):
    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return a


def main():
    orig = parse("/tmp/orig_odom.txt")
    new = parse("/tmp/new_odom.txt")
    print(f"原始包消息数: {len(orig)}   新结果消息数: {len(new)}")

    o = {}
    for m in orig:
        o[m["measurementTimeNs"]] = m

    pairs = []
    for m in new:
        t = m["measurementTimeNs"]
        # 最近邻时间匹配
        best = min(o.keys(), key=lambda k: abs(k - t), default=None)
        if best is None or abs(best - t) > 5_000_000:  # 5ms
            continue
        pairs.append((o[best], m))

    print(f"时间戳匹配上的帧数: {len(pairs)}")
    if not pairs:
        return

    dx, dy, dz, dyaw = [], [], [], []
    for a, b in pairs:
        dx.append(b["positionFlu"]["x"] - a["positionFlu"]["x"])
        dy.append(b["positionFlu"]["y"] - a["positionFlu"]["y"])
        dz.append(b["positionFlu"]["z"] - a["positionFlu"]["z"])
        dyaw.append(wrap(b["yaw"] - a["yaw"]))

    print("\n=== 1. 原始差值（含坐标系原点差异）===")
    for name, v, unit in [("dx", dx, "m"), ("dy", dy, "m"), ("dz", dz, "m"), ("dyaw", dyaw, "rad")]:
        mean, sd, mx = stats(v)
        print(f"  {name:5s} mean={mean:+9.4f} std={sd:8.4f} max|·|={mx:9.4f} {unit}")

    print("\n=== 2. 各自减去首帧位姿后的差值（消除原点偏移）===")
    ax0, ay0 = pairs[0][0]["positionFlu"]["x"], pairs[0][0]["positionFlu"]["y"]
    bx0, by0 = pairs[0][1]["positionFlu"]["x"], pairs[0][1]["positionFlu"]["y"]
    adx, ady = [], []
    for a, b in pairs:
        adx.append((b["positionFlu"]["x"] - bx0) - (a["positionFlu"]["x"] - ax0))
        ady.append((b["positionFlu"]["y"] - by0) - (a["positionFlu"]["y"] - ay0))
    for name, v in [("dx", adx), ("dy", ady)]:
        mean, sd, mx = stats(v)
        print(f"  {name:5s} mean={mean:+9.4f} std={sd:8.4f} max|·|={mx:9.4f} m")
    dist = [math.hypot(x, y) for x, y in zip(adx, ady)]
    mean, sd, mx = stats(dist)
    print(f"  2D 距离 mean={mean:8.4f} std={sd:8.4f} max={mx:9.4f} m")

    print("\n=== 3. 减去首帧 + 最优旋转（判断是否只是坐标系旋转）===")
    # 用最小二乘估一个 2D 旋转角
    num = sum(ax * by - ay * bx for ax, ay, bx, by in
              [(a["positionFlu"]["x"] - ax0, a["positionFlu"]["y"] - ay0,
                b["positionFlu"]["x"] - bx0, b["positionFlu"]["y"] - by0) for a, b in pairs])
    den = sum(ax * bx + ay * by for ax, ay, bx, by in
              [(a["positionFlu"]["x"] - ax0, a["positionFlu"]["y"] - ay0,
                b["positionFlu"]["x"] - bx0, b["positionFlu"]["y"] - by0) for a, b in pairs])
    theta = math.atan2(num, den)
    print(f"  最优旋转角 theta = {math.degrees(theta):+.3f} deg")

    c, s = math.cos(-theta), math.sin(-theta)
    rx, ry = [], []
    for a, b in pairs:
        ax, ay = a["positionFlu"]["x"] - ax0, a["positionFlu"]["y"] - ay0
        bx, by = b["positionFlu"]["x"] - bx0, b["positionFlu"]["y"] - by0
        rx_, ry_ = c * bx - s * by, s * bx + c * by
        rx.append(ax - rx_)
        ry.append(ay - ry_)
    for name, v in [("dx", rx), ("dy", ry)]:
        mean, sd, mx = stats(v)
        print(f"  {name:5s} mean={mean:+9.4f} std={sd:8.4f} max|·|={mx:9.4f} m")
    dist = [math.hypot(x, y) for x, y in zip(rx, ry)]
    mean, sd, mx = stats(dist)
    print(f"  2D 残差 mean={mean:8.4f} std={sd:8.4f} max={mx:9.4f} m")

    print("\n=== 4. 航向差 ===")
    mean, sd, mx = stats(dyaw)
    print(f"  dyaw mean={mean:+.4f} rad ({math.degrees(mean):+.2f} deg) "
          f"std={sd:.4f} rad  max|·|={mx:.4f} rad ({math.degrees(mx):.2f} deg)")

    statuses = {}
    for m in new:
        statuses[m.get("statusInfo", "?")] = statuses.get(m.get("statusInfo", "?"), 0) + 1
    print(f"\n新结果 statusInfo 分布: {statuses}")


if __name__ == "__main__":
    sys.exit(main())
