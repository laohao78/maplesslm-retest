#!/usr/bin/env python3
"""把 rsclbag 里 mapless 的「绑定状态」逐帧读出来，排成时间线报告。

这个工具只做一件事：如实复述 mapless 每帧给出了什么绑定状态。
它**不判断对错、不归因、不推荐修哪边**——错误要看图像和车的行为，
报告的作用是告诉你该去看哪几个时刻。

用法：
  python3 -I binding_report.py <包.rsclbag> [--out 报告.md] [--csv 逐帧.csv]
  rscl_channel echo -b <包> /maplesslm/scene_navi_map | python3 -I binding_report.py

  可选：--start S --end E   只统计包内 S~E 秒

判定与 RViz 节点逐条同源（见需求说明书 BR-01～BR-05）：
  灯     lane.trafficLightIds 含它 且 灯侧 laneId/laneIdVector 回指本车道
  停止线  lane.stopLineIds 含它    且 停止线侧 laneIds 回指本车道
  nodeID 灯与停止线的 tileID、nodeID 都相同，且不是 0:0

每帧状态：
  无车道      没有自车车道（curLaneId 为 0 或在地图里找不到）
  未建立      有自车车道，但灯和停止线一个都没绑上（RViz 上不输出，约 85%）
  部分绑定    灯、停止线只绑上一边，或两边都绑上但 nodeID 不同
  完整绑定    三项全中
"""
import argparse
import datetime
import json
import os
import subprocess
import sys
import tempfile

ENV_BASH = "/opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash"
TOPIC = "/maplesslm/scene_navi_map"
NOISE = ("write /tmp/logs", "begin_time:", "end_time:", "topic:", "bag_path:")
MIN_SEG_SEC = 0.5   # 时间线里只列不短于这个长度的段

S_NO_LANE, S_NONE, S_PART, S_FULL = "无车道", "未建立", "部分绑定", "完整绑定"


def denoise(stream):
    for line in stream:
        if line.startswith(NOISE):
            continue
        yield line


def messages(lines):
    """从文本流里切出一个个 pretty-print JSON 消息（同 extract_lane_context.py）。"""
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
            if len(buf) > 8 << 20:
                buf = ""
            continue
        buf = ""
        yield obj


def nearest(pts):
    """自车坐标系下最近点距离；空点集返回 -1。"""
    best = -1.0
    for p in pts or []:
        d = (p.get("x", 0.0) ** 2 + p.get("y", 0.0) ** 2) ** 0.5
        if best < 0 or d < best:
            best = d
    return best


def node_text(n):
    if not n:
        return "-"
    t, i = n.get("tileID", 0), n.get("nodeID", 0)
    if t == 0 and i == 0:
        return "0:0"
    return "%d:%d" % (t, i)


def judge(msg):
    """返回这一帧的绑定状态；判定顺序与 C++ 节点一致。"""
    rs = msg.get("roadStructure") or {}
    vs = msg.get("vehicleState") or {}
    lanes = rs.get("lanes") or []
    lights = rs.get("trafficLights") or []
    stops = rs.get("stopLines") or []
    cur = vs.get("curLaneId", 0) or 0

    rec = {"cur": cur, "lane": None, "light": None, "stop": None,
           "lane_node": "-", "stop_node": "-", "cand_light": 0, "cand_stop": 0,
           "state": S_NO_LANE, "lane_light_ids": [], "lane_stop_ids": [],
           "turn": "", "lane_type": "",
           "n_lights": len(lights), "n_stops": len(stops)}

    lane = next((ln for ln in lanes if ln.get("id") == cur), None) if cur else None
    if lane is None:
        return rec
    rec["lane"] = cur
    rec["turn"] = lane.get("turnType", "")
    rec["lane_type"] = lane.get("laneType", "")
    lane_lights = lane.get("trafficLightIds") or []
    lane_stops = lane.get("stopLineIds") or []
    rec["lane_light_ids"] = lane_lights
    rec["lane_stop_ids"] = lane_stops
    rec["cand_light"] = len(lane_lights)
    rec["cand_stop"] = len(lane_stops)

    light_by_id = {tl.get("id"): tl for tl in lights}
    bound_light_ids, bound_stop_ids = [], []
    for lid in lane_lights:
        tl = light_by_id.get(lid)
        if tl is None:
            continue
        if tl.get("laneId") == cur or cur in (tl.get("laneIdVector") or []):
            bound_light_ids.append(lid)
    for sid in lane_stops:
        sl = next((s for s in stops if s.get("id") == sid), None)
        if sl is not None and cur in (sl.get("laneIds") or []):
            bound_stop_ids.append(sid)

    best_light, best_d = None, None
    for lid in bound_light_ids:
        c = light_by_id[lid].get("centroid") or {}
        d = ((c.get("x", 0.0) ** 2 + c.get("y", 0.0) ** 2) ** 0.5)
        if best_d is None or d < best_d:
            best_d, best_light = d, light_by_id[lid]

    any_stop, any_d = None, None
    for sl in stops:
        if sl.get("id") not in bound_stop_ids:
            continue
        d = nearest(sl.get("points"))
        if d < 0 or (any_d is not None and d >= any_d):
            continue
        any_d, any_stop = d, sl

    node_ok = False
    if best_light is not None:
        n = best_light.get("nodeID") or {}
        if not (n.get("tileID", 0) == 0 and n.get("nodeID", 0) == 0):
            for sl in stops:
                if sl.get("id") not in bound_stop_ids:
                    continue
                sn = sl.get("nodeID") or {}
                if (sn.get("tileID", 0) == n.get("tileID", 0)
                        and sn.get("nodeID", 0) == n.get("nodeID", 0)
                        and nearest(sl.get("points")) >= 0):
                    node_ok = True
                    break

    rec["light"] = best_light.get("id") if best_light else None
    rec["lane_node"] = node_text(best_light.get("nodeID")) if best_light else "-"
    rec["stop"] = any_stop.get("id") if any_stop else None
    rec["stop_node"] = node_text(any_stop.get("nodeID")) if any_stop else "-"

    if best_light is None and any_stop is None:
        rec["state"] = S_NONE
    elif best_light is not None and any_stop is not None and node_ok:
        rec["state"] = S_FULL
    else:
        rec["state"] = S_PART
    return rec


def frames(stream, t_start, t_end):
    t0 = None
    for msg in messages(denoise(stream)):
        rs = msg.get("roadStructure") or {}
        t = (rs.get("mapHeader") or {}).get("timestampNs", 0)
        if not t:
            continue
        if t0 is None:
            t0 = t
        ts = (t - t0) / 1e9
        if t_start is not None and ts < t_start:
            continue
        if t_end is not None and ts > t_end:
            continue
        rec = judge(msg)
        rec["t"] = ts
        rec["t_ns"] = t
        yield rec


def segments(rows):
    """把连续同状态的帧合成段。"""
    out = []
    for r in rows:
        if out and out[-1]["state"] == r["state"]:
            s = out[-1]
            s["end"] = r["t"]
            s["n"] += 1
            s["n_light_frames"] += 1 if r["n_lights"] else 0
            s["n_stop_frames"] += 1 if r["n_stops"] else 0
            s["lane_first"] = s["lane_first"] or r["lane"]
            if r["lane"] is not None:
                s["lanes"].add(r["lane"])
            # 段内取最后一个非空值，便于看出这一段最终是哪个 id
            for k in ("lane", "light", "stop"):
                if r[k] is not None:
                    s[k] = r[k]
            if r["lane_node"] != "-":
                s["lane_node"] = r["lane_node"]
            if r["stop_node"] != "-":
                s["stop_node"] = r["stop_node"]
        else:
            out.append({"state": r["state"], "start": r["t"], "end": r["t"], "n": 1,
                        "lane": r["lane"], "lane_first": r["lane"],
                        "lanes": {r["lane"]} if r["lane"] is not None else set(),
                        "light": r["light"], "stop": r["stop"],
                        "lane_node": r["lane_node"], "stop_node": r["stop_node"],
                        "n_light_frames": 1 if r["n_lights"] else 0,
                        "n_stop_frames": 1 if r["n_stops"] else 0})
    return out


def lane_text(seg):
    """段内自车车道：只有一条就写 id，换了道就写 起→止 和条数。"""
    if not seg["lanes"]:
        return "—"
    if len(seg["lanes"]) == 1:
        return str(next(iter(seg["lanes"])))
    return "%s→%s（%d 条）" % (seg["lane_first"], seg["lane"], len(seg["lanes"]))


def write_csv(rows, path):
    with open(path, "w", encoding="utf-8") as f:
        f.write("t_s,t_ns,state,cur_lane,light_id,stop_id,lane_node,stop_node,"
                "n_lane_lights,n_lane_stops,n_map_lights,n_map_stops,lane_type,turn\n")
        for r in rows:
            f.write("%.3f,%d,%s,%s,%s,%s,%s,%s,%d,%d,%d,%d,%s,%s\n" % (
                r["t"], r["t_ns"], r["state"], r["lane"] or "",
                r["light"] or "", r["stop"] or "", r["lane_node"], r["stop_node"],
                r["cand_light"], r["cand_stop"], r["n_lights"], r["n_stops"],
                r["lane_type"], r["turn"]))


def fmt_ids(seg):
    lane = seg["lane"] if seg["lane"] else "—"
    light = "#%s" % seg["light"] if seg["light"] else "—"
    stop = "#%s" % seg["stop"] if seg["stop"] else "—"
    return lane, light, stop


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bag", nargs="?", help="rsclbag 路径；不给则读 stdin")
    ap.add_argument("--out", help="报告写到这个文件（默认 stdout）")
    ap.add_argument("--csv", help="逐帧状态写到这个 CSV")
    ap.add_argument("--png", help="另外画一张状态图 PNG（需要 matplotlib）")
    ap.add_argument("--start", type=float, help="包内起始秒")
    ap.add_argument("--end", type=float, help="包内结束秒")
    args = ap.parse_args()

    if args.bag:
        if not os.path.exists(args.bag):
            sys.exit("包不存在: %s" % args.bag)
        cmd = ["bash", "-lc",
               'source %s >/dev/null 2>&1; exec rscl_channel echo -b "$BAG" %s 2>/dev/null'
               % (ENV_BASH, TOPIC)]
        env = dict(os.environ, BAG=os.path.abspath(args.bag))
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, env=env,
                                text=True, bufsize=1)
        stream = proc.stdout
    else:
        proc = None
        stream = sys.stdin

    rows = list(frames(stream, args.start, args.end))
    if proc is not None:
        proc.stdout.close()
        proc.wait()
    if not rows:
        sys.exit("没有读到任何 scene_navi_map 帧")

    span = rows[-1]["t"]

    def cnt(st):
        return sum(1 for r in rows if r["state"] == st)

    has_lane = sum(1 for r in rows if r["lane"] is not None)
    has_target = sum(1 for r in rows if r["lane"] is not None
                     and (r["lane_light_ids"] or r["lane_stop_ids"]))
    n_map_lights = sum(1 for r in rows if r["n_lights"])
    n_map_stops = sum(1 for r in rows if r["n_stops"])

    segs = segments(rows)
    flips = [s for i, s in enumerate(segs) if i and s["state"] != segs[i - 1]["state"]]

    if args.png:
        csv_path = args.csv or os.path.join(tempfile.gettempdir(),
                                            "binding_report_frames.csv")
        write_csv(rows, csv_path)
        chart = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "binding_report_chart.py")
        title = "%s · 绑定状态" % (os.path.basename(args.bag).split(".")[0]
                                   if args.bag else "stdin")
        ok = subprocess.call([sys.executable, "-I", chart, csv_path, args.png, title]) == 0
        if not ok:
            print("画图失败，报告里不放图", file=sys.stderr)
            args.png = None

    L = []
    w = L.append
    w("# 绑定状态报告")
    w("")
    w("包：`%s`　共 %d 帧，包内 %.2f s%s" % (
        os.path.basename(args.bag) if args.bag else "stdin", len(rows), span,
        "" if args.start is None and args.end is None
        else "（只统计 %.1f–%.1f s）" % (args.start or 0, args.end or span)))
    first_ns = rows[0].get("t_ns") or 0
    if first_ns:
        w("首帧时间 0.00 s = %s（北京时间）" % (
            datetime.datetime.fromtimestamp(first_ns / 1e9)
            .strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]))
    w("")
    w("> 本报告只复述 mapless 每帧输出的绑定状态，**不判断对错、不归因**。")
    w("> 一条绑定状态是否对应真实的交通行为问题，要结合图像与车的轨迹看。")
    w("")
    if args.png:
        w("![绑定状态时间线](%s)" % os.path.basename(args.png))
        w("")
    w("## 一、概况")
    w("")
    w("| 项 | 帧数 | 占全部 |")
    w("|---|---|---|")
    w("| 全部帧 | %d | 100%% |" % len(rows))
    w("| 有自车车道 | %d | %.1f%% |" % (has_lane, 100.0 * has_lane / len(rows)))
    w("| 地图里有灯 | %d | %.1f%% |" % (n_map_lights, 100.0 * n_map_lights / len(rows)))
    w("| 地图里有停止线 | %d | %.1f%% |" % (n_map_stops, 100.0 * n_map_stops / len(rows)))
    w("| 自车车道挂着灯或停止线 | %d | %.1f%% |" % (
        has_target, 100.0 * has_target / len(rows)))
    w("")
    w("状态分布（分母逐个写明，别混用）：")
    w("")
    w("| 状态 | 帧数 | 占全部帧 | 占有自车车道帧 |")
    w("|---|---|---|---|")
    for st in (S_NO_LANE, S_NONE, S_PART, S_FULL):
        n = cnt(st)
        w("| %s | %d | %.1f%% | %s |" % (
            st, n, 100.0 * n / len(rows),
            "%.1f%%" % (100.0 * n / has_lane) if has_lane else "—"))
    w("")

    w("## 二、状态时间线（只列 ≥%.1f s 的段）" % MIN_SEG_SEC)
    w("")
    w("「地图里有灯/停止线」这一列是为了分清两件事：这一帧**根本没有灯可绑**，"
      "还是**有灯但没绑上**。")
    w("")
    w("| 起 (s) | 止 (s) | 时长 (s) | 状态 | 自车车道 | 灯 | 停止线 | "
      "灯 nodeID | 停止线 nodeID | 地图里有灯 | 地图里有停止线 |")
    w("|---|---|---|---|---|---|---|---|---|---|---|")
    for s in segs:
        dur = s["end"] - s["start"]
        if dur < MIN_SEG_SEC:
            continue
        lane = lane_text(s)
        light = "#%s" % s["light"] if s["light"] else "—"
        stop = "#%s" % s["stop"] if s["stop"] else "—"
        w("| %.2f | %.2f | %.2f | %s | %s | %s | %s | %s | %s | %d/%d 帧 | %d/%d 帧 |" % (
            s["start"], s["end"], dur, s["state"], lane, light, stop,
            s["lane_node"], s["stop_node"],
            s["n_light_frames"], s["n"], s["n_stop_frames"], s["n"]))
    w("")

    w("## 三、状态翻转点")
    w("")
    if not flips:
        w("整段只有一种状态：%s。" % segs[0]["state"])
    else:
        w("状态变化一共 %d 次。想核实某一刻，把回放器拖到这个时间：" % len(flips))
        w("")
        w("```bash")
        w("bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer_player.sh <该包转成的 ROS bag> --start <秒>")
        w("```")
        w("")
        w("| 时刻 (s) | 变化 | 这一段持续 (s) | 自车车道 | 灯 | 停止线 |")
        w("|---|---|---|---|---|---|")
        for s in flips:
            lane, light, stop = fmt_ids(s)
            w("| %.2f | → %s | %.2f | %s | %s | %s |" % (
                s["start"], s["state"], s["end"] - s["start"], lane, light, stop))
    w("")
    w("---")
    w("")
    w("逐帧明细见 `--csv`；判定规则见 "
      "`docs/04-总结与要求/foxglove可视化插件-需求说明书-2026-11-05.md` §6。")

    text = "\n".join(L) + "\n"
    if args.out:
        open(args.out, "w", encoding="utf-8").write(text)
        print("报告已写入 %s（%d 帧）" % (args.out, len(rows)), file=sys.stderr)
    else:
        sys.stdout.write(text)

    if args.csv:
        write_csv(rows, args.csv)
        print("逐帧表已写入 %s" % args.csv, file=sys.stderr)


if __name__ == "__main__":
    main()
