#!/usr/bin/env python3
"""把 binding_report.py 出的逐帧 CSV 画成一张图：状态占比 + 状态时间线 + 地图要素有无。

用法：
  python3 -I binding_report_chart.py 逐帧.csv 出图.png [标题]

只画数据，不下结论。颜色：完整绑定=绿、部分绑定=琥珀、未建立=中灰、无车道=浅灰。
"""
import csv
import datetime
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch, Rectangle

STATES = ["完整绑定", "部分绑定", "未建立", "无车道"]
COLOR = {"完整绑定": "#1B7F4B", "部分绑定": "#C97A00",
         "未建立": "#8A93A0", "无车道": "#D8DCE3"}
INK = "#1F2937"
MUTED = "#6B7280"
GRID = "#E5E7EB"
ACCENT = "#4A6FA5"


def load(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    if not rows:
        sys.exit("CSV 里没有帧")
    return rows


def segments(rows):
    """连续的同一状态合成一段：(起, 止, 状态)。"""
    segs = []
    for r in rows:
        t = float(r["t_s"])
        st = r["state"]
        if segs and segs[-1][2] == st:
            segs[-1][1] = t
        else:
            segs.append([t, t, st])
    return segs


def presence(rows, key):
    """某一列 >0 的连续区间，返回 [(起, 止)]。"""
    spans, cur = [], None
    for r in rows:
        t = float(r["t_s"])
        on = r.get(key) not in (None, "", "0")
        if on and cur is None:
            cur = t
        elif not on and cur is not None:
            spans.append((cur, t))
            cur = None
    if cur is not None:
        spans.append((cur, float(rows[-1]["t_s"])))
    return spans


def setup_font():
    """挑一个本机 matplotlib 真的能加载的中文字体（ttc 里通常注册成 JP）。"""
    import matplotlib.font_manager as fm
    have = {f.name for f in fm.fontManager.ttflist}
    for fam in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Droid Sans Fallback",
                "AR PL UMing CN", "WenQuanYi Zen Hei", "DejaVu Sans"):
        if fam in have:
            plt.rcParams["font.sans-serif"] = [fam]
            plt.rcParams["font.family"] = "sans-serif"
            return fam
    return None


def plot(rows, out_png, title=""):
    setup_font()
    plt.rcParams["axes.unicode_minus"] = False

    total = len(rows)
    span = float(rows[-1]["t_s"])
    counts = {s: sum(1 for r in rows if r["state"] == s) for s in STATES}

    # 时间轴要两个刻度：包内秒数 + 北京时间（首帧时间戳换算，本机时区即北京时间）
    epoch0 = None
    try:
        ns = int(rows[0].get("t_ns") or 0)
    except ValueError:
        ns = 0
    if ns > 0:
        epoch0 = ns / 1e9

    def clock(t):
        return datetime.datetime.fromtimestamp(epoch0 + t).strftime("%H:%M:%S")

    fig = plt.figure(figsize=(14, 6.6), dpi=150)
    gs = fig.add_gridspec(3, 1, height_ratios=[0.75, 2.9, 1.05],
                          left=0.125, right=0.985, top=0.86, bottom=0.155,
                          hspace=0.42)

    # ---- 上：状态占比（100% 横条）----
    ax0 = fig.add_subplot(gs[0])
    x = 0.0
    for s in STATES:
        w = counts[s] / total
        if w <= 0:
            continue
        ax0.add_patch(Rectangle((x, 0.28), w, 0.44, facecolor=COLOR[s],
                                edgecolor="white", linewidth=2))
        if w > 0.06:
            txt = "%s %d 帧（%.1f%%）" % (s, counts[s], 100 * w)
            ax0.text(x + w / 2, 0.5, txt, ha="center", va="center",
                     fontsize=9, color="white" if s in ("完整绑定", "部分绑定", "未建立")
                     else INK)
        x += w
    ax0.set_xlim(0, 1)
    ax0.set_ylim(0, 1)
    ax0.axis("off")
    ax0.text(0, 0.93, "这一帧 mapless 给出的状态（共 %d 帧 / %.1f s）" % (total, span),
             fontsize=10, color=MUTED, ha="left", va="bottom")

    # ---- 中：状态时间线 ----
    ax1 = fig.add_subplot(gs[1])
    lane_y = {s: i for i, s in enumerate(reversed(STATES))}   # 完整在上
    segs = segments(rows)
    for t0, t1, s in segs:
        ax1.add_patch(Rectangle((t0, lane_y[s] + 0.20), max(t1 - t0, 0.05), 0.60,
                                facecolor=COLOR[s], edgecolor="white", linewidth=1.2))
    # 相邻段之间的阶梯连线，避免看着像断裂
    for (a0, a1, s0), (b0, b1, s1) in zip(segs, segs[1:]):
        ax1.plot([a1, b0], [lane_y[s0] + 0.5, lane_y[s1] + 0.5],
                 color=MUTED, linewidth=1.0, solid_capstyle="butt")

    # 翻转点竖虚线（只画持续 ≥0.5 s 的段开头，避免碎线糊成一片）
    for i, (t0, t1, s) in enumerate(segs):
        if i and t1 - t0 >= 0.5:
            ax1.axvline(t0, color=GRID, linewidth=1.0, zorder=0)

    # 密集翻转的地方单独标一句：2 s 内翻三次以上，说明这一段状态在抖
    flips = [t0 for i, (t0, t1, s) in enumerate(segs) if i]
    best_n, best_t = 0, None
    for t in flips:
        n = sum(1 for f in flips if t <= f <= t + 2.0)
        if n > best_n:
            best_n, best_t = n, t
    if best_n >= 3:
        ax1.annotate("%.1f–%.1f s 内翻转 %d 次" % (best_t, best_t + 2.0, best_n),
                     xy=(best_t + 1.0, 0.62), ha="center", va="center",
                     fontsize=8.5, color=MUTED)

    # 值得看的段（完整/部分，且 ≥0.5 s）直接在图上标出来，省得回表里查
    notes = [(t0, t1, s) for t0, t1, s in segs
             if s in ("完整绑定", "部分绑定") and t1 - t0 >= 0.5]
    for k, (t0, t1, s) in enumerate(notes):
        ax1.annotate("%.1f–%.1f s\n%s %.1f s" % (t0, t1, s, t1 - t0),
                     xy=(t0 + (t1 - t0) / 2, lane_y[s] + 0.8),
                     xytext=(0, 16 + 14 * (k % 2)), textcoords="offset points",
                     ha="center", va="bottom", fontsize=8.5, color=INK,
                     arrowprops=dict(arrowstyle="-", color=MUTED, linewidth=0.8,
                                     shrinkA=0, shrinkB=2))

    ax1.set_yticks([lane_y[s] + 0.5 for s in STATES])
    ax1.set_yticklabels(["%s %d 帧" % (s, counts[s]) for s in STATES],
                        fontsize=10, color=INK)
    ax1.set_xlim(0, span)
    ax1.set_ylim(-0.1, 4.1)
    ax1.grid(axis="x", color=GRID, linewidth=0.8)
    ax1.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax1.spines[side].set_visible(False)
    ax1.spines["bottom"].set_color(GRID)
    ax1.tick_params(colors=MUTED, labelsize=9, length=0, labelbottom=False)
    ax1.set_title("状态时间线：每一段是该状态持续的时长", fontsize=10,
                  color=INK, pad=8, loc="left")

    # ---- 下：地图里有没有可绑的东西 ----
    ax2 = fig.add_subplot(gs[2], sharex=ax1)
    def has(key):
        return sum(1 for r in rows if r.get(key) not in (None, "", "0"))

    rows_def = [("n_map_lights", "地图里有灯 %d 帧" % has("n_map_lights")),
                ("n_map_stops", "地图里有停止线 %d 帧" % has("n_map_stops")),
                ("cur_lane", "有自车车道 %d 帧" % has("cur_lane"))]
    for i, (key, label) in enumerate(rows_def):
        y = len(rows_def) - 1 - i
        for t0, t1 in presence(rows, key):
            ax2.add_patch(Rectangle((t0, y + 0.18), max(t1 - t0, 0.05), 0.44,
                                    facecolor=ACCENT, alpha=0.45, edgecolor="none"))
    ax2.set_yticks([len(rows_def) - 1 - i + 0.4 for i in range(len(rows_def))])
    ax2.set_yticklabels([r[1] for r in rows_def], fontsize=9, color=INK)
    ax2.set_ylim(-0.1, len(rows_def))
    ax2.set_xlim(0, span)
    ax2.grid(axis="x", color=GRID, linewidth=0.8)
    ax2.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax2.spines[side].set_visible(False)
    ax2.spines["bottom"].set_color(GRID)
    ax2.tick_params(colors=MUTED, labelsize=9, length=0)
    ticks = ax2.get_xticks()
    if epoch0:
        ax2.set_xticklabels(["%g\n%s" % (t, clock(t)) for t in ticks],
                            fontsize=8.5, color=MUTED)
        day = datetime.datetime.fromtimestamp(epoch0).strftime("%Y-%m-%d")
        ax2.set_xlabel("包内时间 (s) ／ 北京时间（%s）" % day,
                       fontsize=9, color=MUTED, labelpad=6)
    else:
        ax2.set_xlabel("包内时间 (s)", fontsize=9, color=MUTED, labelpad=6)
    ax2.set_title("这一段里地图数据本身有没有可绑的要素（有色=有）",
                  fontsize=10, color=INK, pad=8, loc="left")

    # ---- 图例 ----
    handles = [Patch(facecolor=COLOR[s], label=s) for s in STATES]
    handles.append(Patch(facecolor=ACCENT, alpha=0.45, label="地图里有该要素"))
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False,
               fontsize=9, bbox_to_anchor=(0.5, 0.012))

    if title:
        fig.suptitle(title, fontsize=13, color=INK, x=0.075, ha="left", y=0.965)
    fig.savefig(out_png, facecolor="white")
    print("图已写入", out_png)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    plot(load(sys.argv[1]), sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")


if __name__ == "__main__":
    main()
