#!/usr/bin/env python3
"""把 centerline_report.py 出的逐帧 CSV 画成「三组偏差-时间曲线 + 状态时间线」。

用法：
  python3 -I centerline_report_chart.py 逐帧.csv 出图.png [标题]

只画数据，不下结论。三组差用颜色 + 线型双重区分（色觉障碍也能分清）；
G/R 两条阈值线取自同一次运行的 --agree/--diverge。
"""
import csv
import datetime
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle

INK = "#1F2937"
MUTED = "#6B7280"
GRID = "#E5E7EB"
ACCENT = "#4A6FA5"

# mapless 对两路用实线（这是功能② 的主问题），两路彼此用虚线（推论性比较）
SERIES = [
    ("pe_mean", "mapless − 感知", "#D97706", "-"),
    ("ld_mean", "mapless − LD", "#0E7490", "-"),
    ("lp_mean", "LD − 感知", "#7C3AED", "--"),
]
TH_AGREE_COLOR = "#2E9E4F"
TH_DIV_COLOR = "#E5484D"
CODES = [("G", "三线重合", "#34C759"), ("R", "差得较多", "#FF3B30"),
         ("P", "更接近感知", "#FF8C0D"), ("L", "更接近 LD", "#1AD9FF"),
         ("=", "等距", "#9CA3AF"), ("-", "无法对比", "#D1D5DB")]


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


def load(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    if not rows:
        sys.exit("CSV 里没有帧")
    return rows


def fnum(row, key):
    v = row.get(key)
    try:
        return float(v) if v not in (None, "") else None
    except ValueError:
        return None


def runs(rows, key):
    """同一取值连续合成一段 [(起, 止, 值)]。"""
    out = []
    for r in rows:
        t = float(r["t_s"])
        v = r.get(key) or ""
        if out and out[-1][2] == v:
            out[-1][1] = t
        else:
            out.append([t, t, v])
    return out


def presence(rows, pred):
    spans, cur = [], None
    for r in rows:
        t = float(r["t_s"])
        on = pred(r)
        if on and cur is None:
            cur = t
        elif not on and cur is not None:
            spans.append((cur, t))
            cur = None
    if cur is not None:
        spans.append((cur, float(rows[-1]["t_s"])))
    return spans


def plot(rows, out_png, title="", agree=0.30, diverge=0.50):
    setup_font()
    plt.rcParams["axes.unicode_minus"] = False

    ts = [float(r["t_s"]) for r in rows]
    span = ts[-1]
    epoch0 = None
    try:
        ns = int(rows[0].get("t_ns") or 0)
        epoch0 = ns / 1e9 if ns > 0 else None
    except ValueError:
        pass

    def clock(t):
        return datetime.datetime.fromtimestamp(epoch0 + t).strftime("%H:%M:%S")

    # 纵轴只到 1.5 m：0.5 m 已经算"差得多"，再往上是个别配对失败的帧；
    # 超出的点画成顶部的小三角，不把下面 0–1.5 m 的细节压扁。
    clip = 1.5
    vals = [v for key, _, _, _ in SERIES for r in rows
            for v in [fnum(r, key)] if v is not None]
    ymax = max(vals) if vals else 1.0
    n_clip = sum(1 for v in vals if v > clip)
    peak_t, peak_v = None, 0.0
    for key, _, _, _ in SERIES:
        for r in rows:
            v = fnum(r, key)
            if v is not None and v > peak_v:
                peak_t, peak_v = float(r["t_s"]), v

    fig = plt.figure(figsize=(14, 7.4), dpi=150)
    gs = fig.add_gridspec(3, 1, height_ratios=[2.7, 0.55, 0.95],
                          left=0.075, right=0.925, top=0.905, bottom=0.155,
                          hspace=0.42)

    # ---- 上：三组偏差-时间曲线 ----
    ax = fig.add_subplot(gs[0])
    ends = []
    for key, label, color, ls in SERIES:
        xs, ys, tops = [], [], []
        for r in rows:
            v = fnum(r, key)
            if v is None:
                if xs:
                    ax.plot(xs, ys, color=color, linestyle=ls, linewidth=1.4,
                            solid_capstyle="round")
                    xs, ys = [], []
                continue
            t = float(r["t_s"])
            xs.append(t)
            ys.append(min(v, clip))
            if v > clip:
                tops.append(t)
        if xs:
            ax.plot(xs, ys, color=color, linestyle=ls, linewidth=1.4,
                    solid_capstyle="round", label=label)
            ends.append((xs[-1], ys[-1], label, color))
        if tops:      # 超上限的点：顶部小三角，别让它们把纵轴撑高
            ax.plot(tops, [clip - 0.008] * len(tops), linestyle="none", marker="^",
                    markersize=4.5, color=color, clip_on=False, zorder=4)

    # 两条阈值线画清楚：0.30 = 三线重合（绿），0.50 = 差得较多（红）
    for th, color in ((agree, TH_AGREE_COLOR), (diverge, TH_DIV_COLOR)):
        ax.axhline(th, color=color, linewidth=1.3, linestyle=(0, (5, 3)),
                   alpha=0.95, zorder=0)
        ax.annotate("%.2f" % th, xy=(span, th), xytext=(5, 0),
                    textcoords="offset points", va="center",
                    fontsize=8.5, color=color)

    # 线尾直接标名字；两条实线在 1.3–1.5 m 附近会挤在一起，按上下顺序让开
    ends.sort(key=lambda e: e[1])
    prev = -1e9
    for x, y, label, color in ends:
        y = max(y, prev + 0.09)
        ax.annotate(label, xy=(x, y), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=9, color=color)
        prev = y

    ax.set_xlim(0, span)
    ax.set_ylim(0, clip)
    ax.yaxis.set_major_locator(plt.MultipleLocator(0.3))
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9, length=0, labelbottom=False)
    ax.set_ylabel("窗口平均 |Δy|（m）", fontsize=10, color=INK)
    ax.set_title("三组中心线横向差随时间的走向（±10 m 窗口平均，纵轴 0–%.1f m）" % clip,
                 fontsize=11, color=INK, loc="left", pad=8)
    if n_clip:
        # 放在左上空白处：右上角是三条线的线尾标签
        ax.annotate("%d 帧超过 %.1f m（最高 %.2f m @ %.2f s），顶部三角为截断值"
                    % (n_clip, clip, peak_v, peak_t),
                    xy=(0.006, 0.975), xycoords="axes fraction", ha="left",
                    va="top", fontsize=8.5, color=MUTED)

    # ---- 中：状态时间线（与回放器顶栏同一个 code）----
    ax2 = fig.add_subplot(gs[1], sharex=ax)
    cmap = {c: color for c, _, color in CODES}
    for t0, t1, code in runs(rows, "code"):
        ax2.add_patch(Rectangle((t0, 0.18), max(t1 - t0, 0.05), 0.64,
                                facecolor=cmap.get(code, "#D1D5DB"),
                                edgecolor="white", linewidth=1.0))
    ax2.set_ylim(0, 1)
    ax2.set_yticks([])
    for side in ("top", "right", "left"):
        ax2.spines[side].set_visible(False)
    ax2.spines["bottom"].set_color(GRID)
    ax2.tick_params(colors=MUTED, labelsize=9, length=0, labelbottom=False)
    ax2.set_title("每帧的状态码（与回放器顶栏一致）", fontsize=10, color=INK,
                  loc="left", pad=6)

    # ---- 下：三路数据有没有 ----
    ax3 = fig.add_subplot(gs[2], sharex=ax)
    strips = [("LD 有同 id", lambda r: r.get("ld_mean", "") != ""),
              ("感知配上", lambda r: r.get("pe_mean", "") != ""),
              ("两路都有", lambda r: r.get("ld_mean", "") != ""
                                    and r.get("pe_mean", "") != "")]
    for i, (label, pred) in enumerate(strips):
        y = len(strips) - 1 - i
        for t0, t1 in presence(rows, pred):
            ax3.add_patch(Rectangle((t0, y + 0.20), max(t1 - t0, 0.05), 0.56,
                                    facecolor=ACCENT, alpha=0.45, edgecolor="none"))
    ax3.set_yticks([len(strips) - 1 - i + 0.48 for i in range(len(strips))])
    ax3.set_yticklabels([s[0] for s in strips], fontsize=9, color=INK)
    ax3.set_ylim(-0.05, len(strips))
    ax3.set_xlim(0, span)
    ax3.grid(axis="x", color=GRID, linewidth=0.8)
    ax3.set_axisbelow(True)
    for side in ("top", "right", "left"):
        ax3.spines[side].set_visible(False)
    ax3.spines["bottom"].set_color(GRID)
    ax3.tick_params(colors=MUTED, labelsize=9, length=0)
    ticks = ax3.get_xticks()
    if epoch0:
        ax3.set_xticklabels(["%g\n%s" % (t, clock(t)) for t in ticks],
                            fontsize=8.5, color=MUTED)
        day = datetime.datetime.fromtimestamp(epoch0).strftime("%Y-%m-%d")
        ax3.set_xlabel("包内时间 (s) ／ 北京时间（%s）" % day, fontsize=9,
                       color=MUTED, labelpad=6)
    else:
        ax3.set_xlabel("包内时间 (s)", fontsize=9, color=MUTED, labelpad=6)
    ax3.set_title("这一段三路数据齐不齐（有色=有）", fontsize=10, color=INK,
                  loc="left", pad=8)

    # ---- 图例 ----
    handles = [Line2D([0], [0], color=c, linestyle=ls, linewidth=1.4, label=lb)
               for _, lb, c, ls in SERIES]
    handles += [Patch(facecolor=c, label="%s %s" % (code, name))
                for code, name, c in CODES
                if any((r.get("code") or "") == code for r in rows)]
    handles.append(Patch(facecolor=ACCENT, alpha=0.45, label="三路数据齐全"))
    fig.legend(handles=handles, loc="lower center", ncol=5, frameon=False,
               fontsize=9, bbox_to_anchor=(0.5, 0.004))

    if title:
        fig.suptitle(title, fontsize=13, color=INK, x=0.045, ha="left", y=0.972)
    fig.savefig(out_png, facecolor="white")
    print("图已写入", out_png)


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    agree = float(sys.argv[4]) if len(sys.argv) > 4 else 0.30
    diverge = float(sys.argv[5]) if len(sys.argv) > 5 else 0.50
    plot(load(sys.argv[1]), sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "",
         agree, diverge)


if __name__ == "__main__":
    main()
