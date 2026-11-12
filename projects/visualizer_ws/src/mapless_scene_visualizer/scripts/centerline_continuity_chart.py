#!/usr/bin/env python3
"""把 centerline_continuity.py 的逐帧 CSV 画成「帧间残差-时间曲线 + 状态带 + 车道切换」。

用法：
  python3 -I centerline_continuity_chart.py 逐帧.csv 出图.png [标题] [跳变阈值]

只画数据，不下结论。三条线用颜色 + 线型双重区分（色觉障碍也能分清）：
主指标实线、形状分量虚线、LD 底噪实线（参照系）。
中间那条状态带的绿/黄/红直接读 CSV 的 state 列——判定规则在 centerline_continuity.py
里（按残差与 LD 底噪的比值），这里不重复实现；CSV 没有该列时不画状态带。
"""
import csv
import datetime
import math
import sys

import numpy as np

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

INK = "#1F2937"
MUTED = "#6B7280"
GRID = "#E5E7EB"

SERIES = [
    ("res_mean", "mapless 帧间残差", "#D97706", "-"),
    ("shape", "其中形状分量", "#7C3AED", "--"),
    ("ld_res_mean", "LD 底噪（参考）", "#0E7490", "-"),
]
TH_COLOR = "#E5484D"

# 帧状态（由 centerline_continuity.py 按「残差 / LD 底噪」比值判好，写进 CSV 的 state 列）
STATE_COLOR = {"G": "#34C759", "Y": "#FFB020", "R": "#FF3B30"}
STATE_LABEL = {"G": "绿：与 LD 底噪同量级", "Y": "黄：中间",
               "R": "红：明显超出底噪"}


def setup_font():
    import matplotlib.font_manager as fm
    have = {f.name for f in fm.fontManager.ttflist}
    for fam in ("Noto Sans CJK SC", "Noto Sans CJK JP", "Droid Sans Fallback",
                "AR PL UMing CN", "WenQuanYi Zen Hei", "DejaVu Sans"):
        if fam in have:
            plt.rcParams["font.sans-serif"] = [fam]
            plt.rcParams["font.family"] = "sans-serif"
            return fam
    return None


def fnum(row, key):
    v = row.get(key)
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def plot(rows, out_png, title="", jump=0.15):
    setup_font()
    plt.rcParams["axes.unicode_minus"] = False

    ts = [float(r["t_s"]) for r in rows]
    span = ts[-1] if ts else 1.0
    epoch0 = None
    try:
        ns = int(rows[0].get("t_ns") or 0)
        epoch0 = ns / 1e9 if ns > 0 else None
    except ValueError:
        pass

    # 纵轴上限：默认 0.5 m；主指标 p99 高一截的包（中心线整条在挪的那种）抬到能看见的
    # 量级，免得真正的跳变全挤在顶部截断。按 0.5 m 取整，原跑/复测两张图刻度可比。
    main_vals = [v for r in rows for v in [fnum(r, "res_mean")] if v is not None]
    p99 = float(np.percentile(main_vals, 99)) if main_vals else 0.0
    clip = max(0.5, math.ceil(1.2 * p99 / 0.5) * 0.5)
    n_clip = sum(1 for v in main_vals if v > clip)

    has_state = any((r.get("state") or "").strip() in STATE_COLOR for r in rows)
    fig = plt.figure(figsize=(14, 7.4 if has_state else 6.6), dpi=150)
    ratios = [3.0, 0.42, 0.78] if has_state else [3.0, 0.9]
    gs = fig.add_gridspec(len(ratios), 1, height_ratios=ratios, left=0.085, right=0.90,
                          top=0.91, bottom=0.14 if has_state else 0.16, hspace=0.26)
    ax = fig.add_subplot(gs[0])
    ax_s = fig.add_subplot(gs[1], sharex=ax) if has_state else None

    ends = []
    for key, label, color, ls in SERIES:
        xs, ys, tops = [], [], []
        for r in rows:
            v = fnum(r, key)
            if v is None:
                if xs:
                    ax.plot(xs, ys, color=color, linestyle=ls, linewidth=1.3)
                    xs, ys = [], []
                continue
            t = float(r["t_s"])
            xs.append(t)
            ys.append(min(v, clip))
            if v > clip:
                tops.append(t)
        if xs:
            ax.plot(xs, ys, color=color, linestyle=ls, linewidth=1.3, label=label)
            ends.append((xs[-1], ys[-1], label, color))
        if tops:
            ax.plot(tops, [clip - 0.006] * len(tops), linestyle="none", marker="^",
                    markersize=4.0, color=color, clip_on=False, zorder=4)

    ax.axhline(jump, color=TH_COLOR, linewidth=1.2, linestyle=(0, (5, 3)),
               alpha=0.95, zorder=0)
    ax.annotate("%.2f" % jump, xy=(span, jump), xytext=(5, 0),
                textcoords="offset points", va="center", fontsize=8.5, color=TH_COLOR)

    ends.sort(key=lambda e: e[1])
    prev = -1e9
    for x, y, label, color in ends:
        y = max(y, prev + clip * 0.07)  # 末端小标签按纵轴高度留间距，免得挤成一团
        ax.annotate(label, xy=(x, y), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9, color=color)
        prev = y

    ax.set_xlim(0, span)
    ax.set_ylim(0, clip)
    ax.yaxis.set_major_locator(plt.MultipleLocator(0.1 if clip <= 0.6 else 0.25))
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0, labelbottom=False)
    ax.set_ylabel("帧间平均 |Δy|（m）", fontsize=10, color=INK)
    # 上限和截断帧数都写进标题，免得压在数据上
    sub_t = "按 INS 相对位姿搬运后比较，纵轴 0–%.1f m" % clip
    if n_clip:
        sub_t += "，%d 帧超上限（顶部三角）" % n_clip
    ax.set_title("相邻帧中心线接不接得上（%s）" % sub_t,
                 fontsize=11, color=INK, loc="left", pad=8)

    # ---- 中：逐帧状态带（颜色由 CSV 的 state 列给出） ----
    if has_state:
        run_state, run_start, prev_t = None, None, None
        for r in rows:
            t = float(r["t_s"])
            st = (r.get("state") or "-").strip()
            if st != run_state:
                if run_state not in (None, "-"):
                    # 切换到另一个有效状态时画到当前帧；切到"无数据"时只画到最后一帧
                    end = t if st != "-" else prev_t
                    ax_s.add_patch(Rectangle((run_start, 0.15), max(end - run_start, 0.03),
                                             0.70, facecolor=STATE_COLOR[run_state],
                                             edgecolor="none"))
                run_state, run_start = st, t
            prev_t = t
        if run_state not in (None, "-"):
            ax_s.add_patch(Rectangle((run_start, 0.15), max(span - run_start, 0.03), 0.70,
                                     facecolor=STATE_COLOR[run_state], edgecolor="none"))
        shape_ticks = [float(r["t_s"]) for r in rows
                       if (r.get("state") or "").strip() == "R"
                       and (r.get("kind") or "") == "S"]
        if shape_ticks:
            ax_s.plot(shape_ticks, [0.50] * len(shape_ticks), linestyle="none", marker="|",
                      markersize=7, color="#111827", zorder=5)
        ax_s.set_ylim(0, 1)
        ax_s.set_yticks([0.5])
        ax_s.set_yticklabels(["逐帧状态"], fontsize=9, color=INK)
        for side in ("top", "right", "left"):
            ax_s.spines[side].set_visible(False)
        ax_s.spines["bottom"].set_visible(False)
        ax_s.tick_params(length=0, labelbottom=False)

    # ---- 下：可配对条带 + 车道切换刻度 ----
    ax2 = fig.add_subplot(gs[2] if has_state else gs[1], sharex=ax)
    spans, cur = [], None
    for r in rows:
        t = float(r["t_s"])
        on = fnum(r, "res_mean") is not None
        if on and cur is None:
            cur = t
        elif not on and cur is not None:
            spans.append((cur, t))
            cur = None
    if cur is not None:
        spans.append((cur, span))
    for t0, t1 in spans:
        ax2.add_patch(Rectangle((t0, 0.35), max(t1 - t0, 0.03), 0.30,
                                facecolor="#4A6FA5", alpha=0.45, edgecolor="none"))
    flips = [float(r["t_s"]) for r in rows if r.get("id_switch") == "1"]
    if flips:
        ax2.plot(flips, [0.5] * len(flips), linestyle="none", marker="|",
                 markersize=9, color="#E5484D")
    ax2.set_ylim(0, 1)
    ax2.set_yticks([0.5])
    ax2.set_yticklabels(["车道切换"], fontsize=9, color=INK)
    for side in ("top", "right", "left"):
        ax2.spines[side].set_visible(False)
    ax2.spines["bottom"].set_color(GRID)
    ax2.tick_params(colors=MUTED, labelsize=9, length=0)
    ticks = ax2.get_xticks()
    if epoch0:
        ax2.set_xticklabels(
            ["%g\n%s" % (t, datetime.datetime.fromtimestamp(epoch0 + t).strftime("%H:%M:%S"))
             for t in ticks], fontsize=8.5, color=MUTED)
        day = datetime.datetime.fromtimestamp(epoch0).strftime("%Y-%m-%d")
        ax2.set_xlabel("包内时间 (s) ／ 北京时间（%s）" % day, fontsize=9,
                       color=MUTED, labelpad=6)
    else:
        ax2.set_xlabel("包内时间 (s)", fontsize=9, color=MUTED, labelpad=6)

    handles = [Line2D([0], [0], color=c, linestyle=ls, linewidth=1.3, label=lb)
               for _, lb, c, ls in SERIES]
    handles.append(Line2D([0], [0], color=TH_COLOR, linestyle=(0, (5, 3)),
                          linewidth=1.2, label="跳变阈值 %.2f m" % jump))
    handles.append(Patch(facecolor="#4A6FA5", alpha=0.45, label="可配对"))
    if has_state:
        for code in ("G", "Y", "R"):
            handles.append(Patch(facecolor=STATE_COLOR[code], label=STATE_LABEL[code]))
        handles.append(Line2D([0], [0], linestyle="none", marker="|", markersize=7,
                              color="#111827", label="红中是形状型（其余平移型）"))
    handles.append(Line2D([0], [0], linestyle="none", marker="|", markersize=9,
                          color="#E5484D", label="车道 id 切换"))
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False,
               fontsize=9, bbox_to_anchor=(0.5, 0.008))

    if title:
        fig.suptitle(title, fontsize=13, color=INK, x=0.045, ha="left", y=0.972)
    fig.savefig(out_png, facecolor="white")
    print("图已写入", out_png)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    jump = float(sys.argv[4]) if len(sys.argv) > 4 else 0.15
    rows = list(csv.DictReader(open(sys.argv[1], encoding="utf-8")))
    if not rows:
        sys.exit("CSV 里没有帧")
    plot(rows, sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "", jump)


if __name__ == "__main__":
    main()
