#!/usr/bin/env python3
"""检查 mapless 输出里车道中心线（lanes[].centerPoints）点序是否自洽。

常见缺陷（见 docs/06-工作日志/第15天.md）：后接的那段中心线不是从车道终点
继续生长，而是从车道中段重新起头，拼在已有完整段后面。表现是接缝处一个
180° 折返 + 一个远超正常点距的跳变，点数比几何需要多。

判据（对每条车道）：
  A) 左右线侧别：沿中心线方向，leftLineId 应在左侧（叉积>0），rightLineId 在右侧（<0）。
     符号反了 → 中心线点序与左右线相反。
  B) 折返：相邻段方向夹角 >120° → 方向掉头（反向走）。
  C) 长段：某段长度 >5×中位段长且 >3 m → 这条车道点距不均（采样稀疏/缺点）。
     长段单独出现时**不是点序问题**（轨迹方向没变，只是中间没打点）；只有和折返同时
     出现才是真跳变——后一个点落在轨迹延续方向之外，点序在接缝处断裂。
  D) 自车车道朝向：vehicleStateMnop.curLaneId（自车所在车道，注意不是
     vehicleState.curLaneId）中心线首→尾方向与自车 yaw 夹角 >100°。

gap 后缀 @k 表示长段落在第 k 个点之前（第 k-1 点与第 k 点之间）。
左右线判据只在中心点取中点算一次，接缝本身不参与，所以 side 正常不代表点序正常。

用法：
  rscl_channel echo -b <bag> /maplesslm/scene_navi_map 2>/dev/null \
    | python3 -I scripts/retest/check_centerline_order.py > hits.csv
输出列：t_ns,lane_id,cur,left_cross,right_cross,lane_yaw_deg,ego_yaw_deg,flag,rev_m,retrace_m
  cur        1 = 该车道是自车所在车道（vehicleStateMnop.curLaneId）
  left_cross 左线相对中心线方向的叉积，正常为正
  right_cross 右线叉积，正常为负
  rev_m      折返段长度：倒着走的那一段有多长（无折返时留空）
  retrace_m  重走长度：折返之后继续画的线里，有多少米压在折返前已经画过的位置上（无折返时留空）

rev_m 和 retrace_m 一起看，才分得清两种折返：
  25.54 / 25.71 —— 后半个车身副本接在中段，同一段路画了两遍（几何重复）
  0.52 / 0.00   —— 一个点往回挪了半米，后面继续走新路（只是抖了一下）
"""
import json
import math
import statistics
import sys

# rscl_channel echo 会把自身日志刷到 stdout（/tmp/logs 不可写时尤其密），
# 这些行会插在 JSON 里，解析前先按行剔掉。
NOISE = ("write /tmp/logs", "begin_time:", "end_time:", "topic:", "bag_path:")


def denoise(stream):
    for line in stream:
        if line.startswith(NOISE):
            continue
        yield line


def messages(lines):
    """从 rscl_channel echo 的文本流里切出一个个消息对象。

    每条消息是 "Header:\\n  stamp:...\\n\\n" 的文本块，接一个从行首 '{' 开始、
    到行首 '}' 结束的 pretty-print JSON。缩进的 '}' 都是内层对象，不会误判。
    """
    buf = ""
    for line in lines:
        stripped = line.rstrip()
        if not buf:
            if not line.startswith("{"):
                continue
            buf = line
        else:
            buf += line
        if stripped != "}":
            continue
        try:
            obj = json.JSONDecoder().raw_decode(buf)[0]
        except ValueError:
            if len(buf) > 8 << 20:  # 卡住了，丢掉到下一个对象起点
                buf = ""
            continue
        buf = ""
        yield obj


def polylines(lines):
    out = {}
    for ln in lines or []:
        pts = []
        for seg in ln.get("lineSegments") or []:
            for p in seg.get("points") or []:
                pts.append((p["x"], p["y"]))
        if pts:
            out[ln.get("id")] = pts
    return out


def nearest(pts, x, y, maxd=12.0):
    best = None
    bd = maxd * maxd
    for px, py in pts:
        d = (px - x) ** 2 + (py - y) ** 2
        if d < bd:
            bd = d
            best = (px, py)
    return best


def side(ax, ay, bx, by):
    return ax * by - ay * bx


def seg_info(c):
    segs = []
    for a, b in zip(c, c[1:]):
        dx, dy = b["x"] - a["x"], b["y"] - a["y"]
        n = math.hypot(dx, dy)
        segs.append((n, math.atan2(dy, dx)))
    return segs


def angle_diff(a, b):
    return abs(math.degrees((a - b + math.pi) % (2 * math.pi) - math.pi))


def foldback(segs):
    """返回 (最大折返角, 折返段长度 rev_m, 折返段起点索引 k)。

    相邻两段夹角最大处就是方向翻转的位置；这两段里方向偏离车道整体走向更远的那一段
    就是「倒着走」的那一段，它的长度就是后撤距离 rev_m。k 是这一段的起点（c[k]→c[k+1]）。
    整体走向用长度加权平均方向，单条 180° 折返改不了它。
    """
    if len(segs) < 2:
        return 0.0, 0.0, -1
    sx = sum(n * math.cos(a) for n, a in segs)
    sy = sum(n * math.sin(a) for n, a in segs)
    dom = math.atan2(sy, sx)
    best_t, best_len, best_k = 0.0, 0.0, -1
    for j in range(len(segs) - 1):
        t = angle_diff(segs[j][1], segs[j + 1][1])
        if t <= best_t:
            continue
        k = j if angle_diff(segs[j][1], dom) > angle_diff(segs[j + 1][1], dom) else j + 1
        best_t, best_len, best_k = t, segs[k][0], k
    return best_t, best_len, best_k


def pt_seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    if L < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def retrace(c, k, tol=0.5):
    """折返段之后继续画的那一段里，有多少米落在折返前已经画过的位置上。

    先画的那半条线当参考折线，从折返段终点往后逐段取中点，落在参考线 tol 米以内
    就算「重走」。k 是折返段起点索引，参考线是 c[0]..c[k] 这 k 段。
    """
    ref = [(c[i]["x"], c[i]["y"], c[i + 1]["x"], c[i + 1]["y"]) for i in range(k)]
    if not ref:
        return 0.0
    total = 0.0
    for i in range(k + 1, len(c) - 1):
        mx = (c[i]["x"] + c[i + 1]["x"]) / 2
        my = (c[i]["y"] + c[i + 1]["y"]) / 2
        if any(pt_seg_dist(mx, my, *s) < tol for s in ref):
            total += math.hypot(c[i + 1]["x"] - c[i]["x"], c[i + 1]["y"] - c[i]["y"])
    return total


def zigzag(c):
    """返回 (最大折返角, 最大越级跳变倍数, 跳变距离, 跳变落在第几点之后)。"""
    segs = seg_info(c)
    if len(segs) < 4:
        return 0.0, 0.0, 0.0, -1
    med = statistics.median(s[0] for s in segs) or 1e-6
    max_turn = 0.0
    for (_, a1), (_, a2) in zip(segs, segs[1:]):
        d = abs(math.degrees((a2 - a1 + math.pi) % (2 * math.pi) - math.pi))
        max_turn = max(max_turn, d)
    idx = max(range(len(segs)), key=lambda k: segs[k][0])
    return max_turn, segs[idx][0] / med, segs[idx][0], idx


def main():
    out = sys.stdout.write
    out("t_ns,lane_id,cur,left_cross,right_cross,lane_yaw_deg,ego_yaw_deg,flag,rev_m,retrace_m\n")
    nmsg = 0
    for msg in messages(denoise(sys.stdin)):
        nmsg += 1
        rs = msg.get("roadStructure") or {}
        mh = rs.get("mapHeader") or {}
        vs = msg.get("vehicleState") or {}
        # 自车车道在 vehicleStateMnop.curLaneId；vehicleState.curLaneId 不一定是自车所在车道。
        mnop = msg.get("vehicleStateMnop") or {}
        t = mh.get("timestampNs", 0)
        cur = mnop.get("curLaneId", 0) or 0
        ego_yaw = math.degrees(vs.get("yaw", 0.0))
        lmap = polylines(rs.get("lines"))
        lanes = rs.get("lanes") or []

        for lane in lanes:
            c = lane.get("centerPoints") or []
            if len(c) < 4:
                continue
            i = len(c) // 2
            dx = c[i + 1]["x"] - c[i - 1]["x"]
            dy = c[i + 1]["y"] - c[i - 1]["y"]
            n = math.hypot(dx, dy)
            if n < 1e-6:
                continue
            dx, dy = dx / n, dy / n
            x, y = c[i]["x"], c[i]["y"]
            flags = []
            lc = rc = ""
            lp = lmap.get(lane.get("leftLineId"))
            rp = lmap.get(lane.get("rightLineId"))
            if lp:
                q = nearest(lp, x, y)
                if q:
                    lc = side(dx, dy, q[0] - x, q[1] - y)
                    if lc < -0.3:
                        flags.append("left_on_right")
            if rp:
                q = nearest(rp, x, y)
                if q:
                    rc = side(dx, dy, q[0] - x, q[1] - y)
                    if rc > 0.3:
                        flags.append("right_on_left")
            turn, ratio, mx, at = zigzag(c)
            rev = rt = ""
            if turn > 120:
                flags.append("turn_%.0f" % turn)
                _, revm, k = foldback(seg_info(c))
                rev = "%.2f" % revm
                rt = "%.2f" % retrace(c, k)
            if ratio > 5 and mx > 3:
                # 长段本身不代表点序错：方向没变就是采样稀疏。只有和折返同时出现才是真跳变。
                flags.append("gap_%.1fm@%d" % (mx, at + 1))
            lane_yaw = ""
            if lane.get("id") == cur:
                ey = math.atan2(c[-1]["y"] - c[0]["y"], c[-1]["x"] - c[0]["x"])
                lane_yaw = math.degrees(ey)
                d = abs((lane_yaw - ego_yaw + 180) % 360 - 180)
                if d > 100:
                    flags.append("lane_vs_ego_%.0f" % d)
            if flags:
                out("%d,%d,%d,%s,%s,%s,%.1f,%s,%s,%s\n" % (
                    t, lane.get("id"), 1 if lane.get("id") == cur else 0,
                    ("%.2f" % lc) if lc != "" else "", ("%.2f" % rc) if rc != "" else "",
                    ("%.1f" % lane_yaw) if lane_yaw != "" else "", ego_yaw,
                    "|".join(flags), rev, rt))
    # 分片并行时用来核对帧数，正常使用只是一行 stderr。
    print("frames=%d" % nmsg, file=sys.stderr)


if __name__ == "__main__":
    main()
