#!/usr/bin/env python3
"""汇总 check_centerline_order.py 产出的 CSV：命中标志、点序结论、异常时段、车道清单。

用法：
  python3 -I summarize_centerline.py <csv>
check_centerline.sh 和 check_centerline_shard.sh 都调用这个脚本，
整包扫和分片扫出来的 CSV 走同一套判读。
"""
import collections
import csv
import datetime
import re
import sys

rows = list(csv.DictReader(open(sys.argv[1])))


def ts(n):
    return datetime.datetime.fromtimestamp(int(n) / 1e9).strftime("%H:%M:%S.%f")[:-3]


if not rows:
    print("\n结论：未发现中心线点序异常。")
    sys.exit(0)

frames = sorted({int(r["t_ns"]) for r in rows})
lanes = {r["lane_id"] for r in rows}


def kinds(r):
    # 老 CSV 里这个标志叫 jump_，新版叫 gap_，统一成 gap。
    return {"gap" if f.split("_")[0] == "jump" else f.split("_")[0]
            for f in r["flag"].split("|")}


def klass(r):
    k = kinds(r)
    if {"turn", "gap"} <= k:
        return "接缝"      # 折返 + 长段：后一个点落在轨迹延续方向外，米级以上的点序断裂
    if "turn" in k:
        return "折返"      # 只有折返：同样是点序错位（点插错位置），只是幅度小（亚米级）
    if "gap" in k:
        return "长段"      # 只长段：轨迹方向不变，只是中间没打点，属采样稀疏，不是点序问题
    return "侧别"          # 只有左右线叉积反：线绑定问题，不是点序问题


def num(r, key):
    # 老 CSV 没有 rev_m/retrace_m 两列，缺列时返回 None 而不是报错。
    v = r.get(key)
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def biggest(sub, key):
    vals = [num(r, key) for r in sub]
    vals = [v for v in vals if v is not None]
    return max(vals) if vals else None


# 点序只看 turn；gap/left/right/lane 是另外几种输出质量标记，单独计数。
turn = [r for r in rows if "turn" in kinds(r)]

LABEL = {"turn": "折返", "gap": "长段", "left": "侧别", "right": "侧别", "lane": "整条反向"}
flags = collections.Counter()
for r in rows:
    for k in kinds(r):
        flags[LABEL.get(k, k)] += 1


def stat(sub):
    return "%d 行 / %d 帧 / %d 条车道" % (len(sub), len({r["t_ns"] for r in sub}),
                                        len({r["lane_id"] for r in sub}))


print("\n总计：%d 行命中，涉及 %d 帧、%d 条车道" % (len(rows), len(frames), len(lanes)))
print("按标志：%s（一行可能同时有多个标志）"
      % "  ".join("%s=%d" % (k, v) for k, v in flags.most_common()))
print("\n[结论] 点序错位（相邻两段方向夹角 >120°）：%s" % (stat(turn) if turn else "0 行"))
rv = biggest(turn, "rev_m")
rtr = biggest(turn, "retrace_m")
if turn:
    if rv is None:
        print("      本 CSV 由旧脚本产出，没有 rev_m/retrace_m，只能给折返行数。")
    else:
        print("      最大后撤 %s / 最大重走 %s" % (
            ("%.2f m" % rv) if rv is not None else "-",
            ("%.2f m" % rtr) if rtr is not None else "-"))
        rear = [r for r in turn if (num(r, "retrace_m") or 0) > 0.5]
        print("      其中真的把路画第二遍（retrace_m > 0.5 m）：%d 行 / %d 帧 / %d 条车道"
              % (len(rear), len({r["t_ns"] for r in rear}), len({r["lane_id"] for r in rear})))
        print("      只是点抖了一下（retrace_m ≈ 0）：%d 行" % (len(turn) - len(rear)))
print("\n[非点序，不进结论] 长段 %d 行（采样稀疏）、侧别 %d 行（线绑定）、整条反向 %d 行。"
      % (flags.get("长段", 0), flags.get("侧别", 0), flags.get("整条反向", 0)))

# 整条逆序（自车车道首尾方向与 yaw 反着）优先级最高，单独拎出来。
bad = [r for r in rows if "lane_vs_ego" in r["flag"]]
if bad:
    print("\n[!] 自车车道整条反向 %d 帧（vehicleStateMnop.curLaneId）：" % len(bad))
    for r in bad[:20]:
        print("    %s  lane=%s  %s" % (ts(r["t_ns"]), r["lane_id"], r["flag"]))

# 连续异常时段：相邻异常帧间隔 >2 s 就切开。
seg = []
start = prev = frames[0]
for x in frames[1:]:
    if x - prev > 2_000_000_000:
        seg.append((start, prev))
        start = x
    prev = x
seg.append((start, prev))

print("\n异常时段（%d 段）：" % len(seg))
for a, b in seg:
    sub = [r for r in rows if a <= int(r["t_ns"]) <= b]
    ls = collections.Counter(r["lane_id"] for r in sub)
    jumps = [float(m.group(1)) for r in sub
             for m in [re.search(r"(?:jump|gap)_([\d.]+)m", r["flag"])] if m]
    n_gap = len({r["t_ns"] for r in sub if klass(r) in ("接缝", "长段")})
    print("  %s ~ %s  %d 帧（含长段 %d）  %d 车道  最大段长 %s" % (
        ts(a), ts(b), len({r["t_ns"] for r in sub}), n_gap, len(ls),
        ("%.1f m" % max(jumps)) if jumps else "-"))
    print("      车道: %s" % ", ".join(lid for lid, _ in ls.most_common(12)))

# 重走排行：真的压在旧线上了才列（rev_m/retrace_m 是新列，老 CSV 没有就跳过）。
ranked = [r for r in rows if (num(r, "retrace_m") or 0) > 0]
if ranked:
    ranked.sort(key=lambda r: -num(r, "retrace_m"))
    print("\n重走排行（retrace_m > 0，共 %d 行，列前 15）：" % len(ranked))
    print("  %-13s %-12s %8s %8s  %s" % ("时间", "lane_id", "后撤", "重走", "标志"))
    for r in ranked[:15]:
        print("  %-13s %-12s %7.2f m %7.2f m  %s" % (
            ts(r["t_ns"]), r["lane_id"], num(r, "rev_m") or 0.0,
            num(r, "retrace_m"), r["flag"]))

# 车道级：哪条车道、什么时候、接缝在第几点。
by = collections.defaultdict(list)
for r in rows:
    by[r["lane_id"]].append(r)
print("\n车道清单：")
for lid, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
    seams = sorted({m.group(1) for r in rs for m in [re.search(r"@(\d+)", r["flag"])] if m},
                   key=int)
    jumps = [float(m.group(1)) for r in rs
             for m in [re.search(r"(?:jump|gap)_([\d.]+)m", r["flag"])] if m]
    cls = "折返" if any(klass(r) in ("接缝", "折返") for r in rs) else "非点序"
    rtr = biggest(rs, "retrace_m")
    print("  %-10s %2d 帧  %-4s  %s ~ %s  最大段长 %-5s 重走 %-6s 长段点 %s" % (
        lid, len(rs), cls, ts(rs[0]["t_ns"]), ts(rs[-1]["t_ns"]),
        ("%.1f" % max(jumps)) if jumps else "-",
        ("%.2f" % rtr) if rtr is not None else "-",
        ",".join(seams) if seams else "-"))
