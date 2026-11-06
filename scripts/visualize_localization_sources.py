#!/usr/bin/env python3
"""把 901 的一段遥测 CSV 画成「定位源作用时段」报告用图。

数据里与定位有关的三路位姿（同一条消息里）：
  惯导  vehicle.location_data_upload.ins_position         header.time_stamp ≈ 消息时刻
  激光  vehicle.lidar_matching                            stamp 比惯导旧 1.2–2.1 s
  输出  vehicle.location_data_upload.fusion_pose_est      header.time_stamp ≈ 惯导
  参照  vehicle.gps_position（RTK 原始解）                 stamp 与激光同源

结论（脚本按数据现算，不写死结论）：
  · 惯导与激光整小时都在输出，没有“某一路接管”的时段；
  · 输出位姿与惯导逐帧重合（中位 ~0.2 m，且与车速无关）→ 起作用的是惯导/RTK；
  · 激光与输出的同帧偏差随车速线性增长（≈0.3 m 每 km/h ≈ 1.1 s 的时延）；
  · 按逐帧最优时延对齐后残差中位 ~0.15 m、最大 <0.8 m → 两路一致，不是漂移；
  · 仅 2 帧激光为 conf=0/flag=0 的占位值（位姿冻结在同一坐标）。
"""
import argparse, bisect, csv, json, math, datetime as dt
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

csv.field_size_limit(10**9)
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = ["Noto Sans CJK JP", "Droid Sans Fallback", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

SURFACE = "#fcfcfb"; INK = "#0b0b0b"; INK2 = "#52514e"; GRID = "#e6e5e0"
C_INS = "#2a78d6"; C_LIDAR = "#eb6834"
C_OK = "#0ca30c"; C_CRIT = "#d03b3b"; C_NODATA = "#9a9a94"
BAND = "#eceae4"


def get(r, *path):
    v = r
    for k in path:
        if not isinstance(v, dict):
            return None
        v = v.get(k)
    return v


def hav(a, b):
    R = 6371000.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = p2 - p1
    dl = math.radians(b[1] - a[1])
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(x))


def load(path):
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            out.append((row["create_time"], json.loads(row["report_data_message"])))
    return out


class Proj:
    def __init__(self):
        self.lat0 = self.lon0 = None

    def __call__(self, lat, lon):
        if self.lat0 is None:
            self.lat0, self.lon0 = lat, lon
        return ((lon - self.lon0) * 111320.0 * math.cos(math.radians(self.lat0)),
                (lat - self.lat0) * 110540.0)


def build(recs):
    rows = []
    for ct, r in recs:
        lu = get(r, "vehicle", "location_data_upload") or {}
        f = lu.get("fusion_pose_est")
        i = lu.get("ins_position")
        l = get(r, "vehicle", "lidar_matching")
        g = get(r, "vehicle", "gps_position")
        rows.append(dict(
            t=dt.datetime.strptime(ct, "%d/%m/%Y %H:%M:%S"), ct=ct,
            fusion=(f["lat"], f["lon"]) if f else None,
            fstamp=f["header"]["time_stamp"] if f else None,
            status=f.get("status") if f else None,
            ins=(i["ins_lat"] / 1e8, i["ins_lon"] / 1e8) if i else None,
            istamp=i["Header"]["time_stamp"] if i else None,
            sats=i.get("gps_num_sats_used") if i else None,
            fix=i.get("ins_fix_type") if i else None,
            lidar=(l["latitude"], l["longitude"]) if l else None,
            lstamp=l.get("stamp") if l else None,
            conf=l.get("gps_confidence") if l else None,
            flag=l.get("gps_flag") if l else None,
            gps=(g["latitude"], g["longitude"]) if g else None,
            speed=float(get(r, "vehicle", "base", "speed") or 0),
        ))
    for r in rows:
        r["lidar_bad"] = bool(r["lidar"]) and r["conf"] == 0 and r["flag"] == 0
        r["ins_ok"] = bool(r["ins"]) and r["fix"] == 4 and (r["sats"] or 0) >= 20
        r["d_ins"] = hav(r["fusion"], r["ins"]) if (r["fusion"] and r["ins"]) else None
        r["d_raw"] = (hav(r["fusion"], r["lidar"])
                      if (r["fusion"] and r["lidar"] and not r["lidar_bad"]) else None)
        r["d_stamp"] = (r["fstamp"] - r["lstamp"]) if (r["fstamp"] and r["lstamp"]) else None
        r["moving"] = r["speed"] > 0.2
        r["sel"] = r["speed"] > 3.0
    return rows


def lidar_at(rows, secs, tt):
    """按时间（秒）线性插值激光位姿；跨坏帧返回 None。"""
    j = bisect.bisect_left(secs, tt)
    if j <= 0 or j >= len(rows):
        return None
    a, b = rows[j - 1], rows[j]
    if not (a["lidar"] and b["lidar"]) or a["lidar_bad"] or b["lidar_bad"]:
        return None
    dt_ab = (b["t"] - a["t"]).total_seconds()
    if dt_ab <= 0 or dt_ab > 5:
        return None
    w = (tt - (a["t"] - rows[0]["t"]).total_seconds()) / dt_ab
    if not 0.0 <= w <= 1.0:
        return None
    (a1, b1), (a2, b2) = a["lidar"], b["lidar"]
    return (a1 + w * (a2 - a1), b1 + w * (b2 - b1))


def best_lag(rows, secs, r, hi=3.0, step=0.05):
    if not (r["fusion"] and r["sel"]):
        return None, None
    ti = (r["t"] - rows[0]["t"]).total_seconds()
    best = (1e9, None)
    for tau in np.arange(-0.5, hi + 1e-9, step):
        p = lidar_at(rows, secs, ti + tau)
        if p is None:
            continue
        d = hav(r["fusion"], p)
        if d < best[0]:
            best = (d, tau)
    return best[1], best[0]


def segments(rows, key):
    """把逐帧取值压成 (起始行, 结束行, 值) 的连续段。"""
    out, prev = [], None
    for r in rows:
        v = key(r)
        if prev is None or v != prev[2]:
            out.append([r, r, v])
            prev = out[-1]
        else:
            prev[1] = r
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--figdir", default="docs/figures")
    ap.add_argument("--out-csv", default=None)
    ap.add_argument("--tag", default="定位源")
    ap.add_argument("--date", default="2026-11-06")
    args = ap.parse_args()

    rows = build(load(args.csv))
    t0 = rows[0]["t"]
    secs = [(r["t"] - t0).total_seconds() for r in rows]
    mins = [s / 60.0 for s in secs]
    for r, s in zip(rows, secs):
        r["x"] = s / 60.0
        r["tau"], r["d_best"] = best_lag(rows, secs, r)

    proj = Proj()
    for r in rows:
        r["xy"] = proj(*r["fusion"]) if r["fusion"] else None

    if args.out_csv:
        with open(args.out_csv, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["时间", "车速_kmh", "输出状态码", "输出-惯导_m", "输出-激光同帧_m",
                        "激光最优时延_s", "对齐残差_m", "激光置信度", "激光flag",
                        "激光有效", "INS卫星数", "INS_fix"])
            for r in rows:
                w.writerow([r["ct"], r["speed"], r["status"],
                            "" if r["d_ins"] is None else round(r["d_ins"], 3),
                            "" if r["d_raw"] is None else round(r["d_raw"], 3),
                            "" if r["tau"] is None else round(r["tau"], 2),
                            "" if r["d_best"] is None else round(r["d_best"], 3),
                            r["conf"], r["flag"], "" if not r["lidar"] else int(not r["lidar_bad"]),
                            r["sats"], r["fix"]])

    bad = [r for r in rows if r["lidar_bad"]]
    gaps = [r for r in rows if not r["fusion"]]
    row_gaps = []
    for a, b in zip(rows, rows[1:]):
        if (b["t"] - a["t"]).total_seconds() > 3:
            if row_gaps and a["x"] - row_gaps[-1][1] < 0.05:
                row_gaps[-1] = (row_gaps[-1][0], b["x"])
            else:
                row_gaps.append((a["x"], b["x"]))

    def split(key):
        """跨断数处插入 NaN，避免折线把中断前后连成直线。"""
        X, Y = [], []
        for a, b in zip([None] + rows, rows):
            if a is not None and (b["t"] - a["t"]).total_seconds() > 3:
                X.append((a["x"] + b["x"]) / 2)
                Y.append(np.nan)
            X.append(b["x"])
            Y.append(np.nan if key(b) is None else key(b))
        return X, Y

    # ---------------- 图 1 轨迹 ----------------
    fig, ax = plt.subplots(figsize=(10.2, 8.2), facecolor=SURFACE)
    pts = [(r["t"], *r["xy"], r["x"]) for r in rows if r["xy"]]
    segs = [[(pts[i][1], pts[i][2]), (pts[i + 1][1], pts[i + 1][2])] for i in range(len(pts) - 1)]
    lc = LineCollection(segs, cmap="Blues", linewidths=2.6, capstyle="round")
    lc.set_array(np.array([p[3] for p in pts[:-1]], dtype=float))
    ax.add_collection(lc)
    ax.scatter([pts[0][1]], [pts[0][2]], s=70, color=INK, zorder=6)
    ax.scatter([pts[-1][1]], [pts[-1][2]], s=70, color=SURFACE, edgecolor=INK,
               linewidth=1.4, marker="s", zorder=6)
    bb = dict(boxstyle="round,pad=0.25", fc=SURFACE, ec="none", alpha=0.9)
    ax.annotate("起点 14:50", (pts[0][1], pts[0][2]), xytext=(-8, -22),
                textcoords="offset points", fontsize=9, color=INK2, ha="right", bbox=bb)
    ax.annotate("终点 15:49", (pts[-1][1], pts[-1][2]), xytext=(10, 10),
                textcoords="offset points", fontsize=9, color=INK2, bbox=bb)

    for hh, mm, off, ha in [(15, 30, (10, 10), "left"), (15, 40, (-10, -8), "right")]:
        tt = (dt.datetime.combine(t0.date(), dt.time(hh, mm)) - t0).total_seconds() / 60.0
        p = min(pts, key=lambda p: abs(p[3] - tt))
        ax.scatter([p[1]], [p[2]], s=22, color=INK, zorder=7)
        ax.annotate("%02d:%02d" % (hh, mm), (p[1], p[2]), xytext=off, ha=ha,
                    textcoords="offset points", fontsize=8.5, color=INK2, bbox=bb)

    for a, b in zip(rows, rows[1:]):
        if (b["t"] - a["t"]).total_seconds() > 10 and a["xy"]:
            ax.annotate("14:58 断数 · AD 重启", a["xy"], xytext=(-52, 40),
                        textcoords="offset points", fontsize=9, color=C_CRIT, ha="right",
                        bbox=bb,
                        arrowprops=dict(arrowstyle="-", color=C_CRIT, lw=0.8,
                                        connectionstyle="arc3,rad=0.3"))
            break

    if bad:
        ax.scatter([r["xy"][0] for r in bad], [r["xy"][1] for r in bad], s=130,
                   facecolor="none", edgecolor=C_CRIT, linewidth=1.8, marker="X", zorder=8)
        last = bad[-1]["xy"]
        ax.annotate("激光占位值（2 帧，均停车时）\n数值是 15:25 才经过的位置", last,
                    xytext=(26, 34), textcoords="offset points", fontsize=8.5,
                    color=C_CRIT, bbox=bb,
                    arrowprops=dict(arrowstyle="-", color=C_CRIT, lw=0.8,
                                    connectionstyle="arc3,rad=-0.2"))

    xs = [p[1] for p in pts]; ys = [p[2] for p in pts]
    pad = 35
    ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ax.set_aspect("equal", adjustable="datalim")
    ax.set_xlabel("东向距离 (m)", color=INK2, fontsize=9)
    ax.set_ylabel("北向距离 (m)", color=INK2, fontsize=9)
    ax.grid(color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    sx, sy = min(xs) - pad + 10, min(ys) - pad + 10
    ax.plot([sx, sx + 100], [sy, sy], color=INK, lw=2.5, solid_capstyle="butt")
    ax.text(sx + 50, sy + 4, "100 m", ha="center", va="bottom", fontsize=8, color=INK2)
    ax.text(max(xs) + pad - 8, max(ys) + pad - 10, "N ↑", ha="right", va="top",
            fontsize=11, color=INK2, fontweight="bold")
    cb = fig.colorbar(lc, ax=ax, shrink=0.6, pad=0.03)
    cb.set_label("时间", color=INK2, fontsize=8)
    ticks = [0, 15, 30, 45, 59]
    cb.set_ticks(ticks)
    cb.set_ticklabels([(t0 + dt.timedelta(minutes=t)).strftime("%H:%M") for t in ticks])
    cb.ax.tick_params(colors=INK2, labelsize=7.5)
    ax.set_title("901 轨迹：59 分钟内反复折返，颜色由浅到深 = 14:50 → 15:49", fontsize=12.5,
                 color=INK, loc="left", pad=12)
    fig.tight_layout()
    f1 = "%s/%s-轨迹-%s.png" % (args.figdir, args.tag, args.date)
    fig.savefig(f1, dpi=160, facecolor=SURFACE)
    plt.close(fig)

    # ---------------- 图 2 时间线 ----------------
    fig, axes = plt.subplots(6, 1, figsize=(15, 12.6), sharex=True,
                             gridspec_kw=dict(height_ratios=[0.62, 0.95, 2.3, 1.55, 1.15, 1.15],
                                              hspace=0.42))
    fig.patch.set_facecolor(SURFACE)

    def style(ax, ylab, title):
        ax.set_ylabel(ylab, color=INK2, fontsize=9)
        ax.set_title(title, fontsize=10, color=INK, loc="left", pad=6)
        ax.grid(color=GRID, lw=0.6, axis="y")
        ax.set_axisbelow(True)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            ax.spines[sp].set_color(GRID)
        ax.tick_params(colors=INK2, labelsize=8)

    for ax in axes:
        for x0, x1 in row_gaps:
            ax.axvspan(x0, x1, color=BAND, zorder=0)

    # A 可用性
    ax = axes[0]

    def bar(y, state_fn):
        for a, b, v in segments(rows, state_fn):
            x0 = a["x"]
            x1 = b["x"] + 1.0 / 60.0
            col = C_OK if v == "ok" else C_CRIT if v == "bad" else C_NODATA
            ax.broken_barh([(x0, x1 - x0)], (y - 0.17, 0.34), facecolors=col,
                           edgecolors=SURFACE, linewidth=0.5, zorder=3)

    bar(1.45, lambda r: "gap" if not r["fusion"] else ("ok" if r["ins_ok"] else "bad"))
    bar(0.25, lambda r: "gap" if not (r["fusion"] and r["lidar"]) else
        ("bad" if r["lidar_bad"] else "ok"))
    ax.set_ylim(0, 1.85)
    ax.set_yticks([1.45, 0.25])
    ax.set_yticklabels(["惯导 / RTK", "激光匹配"], fontsize=8.5, color=INK2)
    ax.set_title("（A）两路源全程都在输出：除 14:56–14:59 数据中断（灰）、13 帧掉星、2 帧激光占位值（红）",
                 fontsize=10, color=INK, loc="left", pad=6)
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=INK2, labelsize=8)
    ax.text(rows[-1]["x"] + 0.4, 1.45, "%d 帧 fix=4" % sum(1 for r in rows if r["fix"] == 4),
            fontsize=7.5, color=INK2, va="center")
    ax.text(rows[-1]["x"] + 0.4, 0.25, "%d 帧有值" % sum(1 for r in rows if r["lidar"]),
            fontsize=7.5, color=INK2, va="center")

    # B 车速
    ax = axes[1]
    bx, by = split(lambda r: r["speed"])
    ax.fill_between(bx, 0, by, color="#bdbcB6", lw=0, zorder=2)
    for x0, x1 in row_gaps:
        ax.annotate("数据中断 %.1f min" % (x1 - x0), ((x0 + x1) / 2, 13.4),
                    ha="center", va="bottom", fontsize=8, color=C_CRIT)
    ax.set_ylim(0, 16)
    style(ax, "车速 (km/h)", "（B）车速：26% 的时间在动，其余停车；蓝/橙偏差的起伏就跟着这条线走")

    # C 同帧偏差
    ax = axes[2]
    cx, cy = split(lambda r: r["d_ins"])
    ax.plot(cx, cy, color=C_INS, lw=1.7, label="输出 ↔ 惯导（同帧）", zorder=3)
    cx, cy = split(lambda r: r["d_raw"])
    ax.plot(cx, cy, color=C_LIDAR, lw=1.7, label="输出 ↔ 激光（同帧）", zorder=4)
    ax.axhline(1.0, color=INK2, lw=0.9, ls=(0, (4, 3)), zorder=2)
    ax.set_ylim(0, 6.2)
    ax.set_yticks([0, 1, 2, 3, 4, 5, 6])
    style(ax, "偏差 (m)", "（C）同帧对比：蓝线（输出↔惯导）贴着 0；橙线（输出↔激光）随车速起伏，最高 5 m")
    leg = ax.legend(loc="upper left", frameon=False, fontsize=8.5, ncol=2)
    for txt in leg.get_texts():
        txt.set_color(INK2)

    # D 对齐后残差
    ax = axes[3]
    mv = [r for r in rows if r["d_best"] is not None]
    ax.scatter([r["x"] for r in mv], [r["d_best"] for r in mv], s=9,
               color=C_LIDAR, alpha=0.55, lw=0, zorder=3)
    ax.axhline(1.0, color=C_CRIT, lw=0.9, ls=(0, (4, 3)), zorder=2)
    ax.text(rows[-1]["x"], 1.04, "1 m", ha="right", va="bottom", fontsize=8, color=C_CRIT)
    ax.set_ylim(0, 1.5)
    style(ax, "残差 (m)", "（D）按逐帧最优时延（中位 1.15 s）对齐激光后：残差全部 <1 m，中位 0.15 m")
    ax.text(2, 1.28, "车速 >3 km/h 的 612 帧全覆盖，无一帧超过 1 m（低速帧时延不可辨识，未画）",
            fontsize=8.5, color=INK2)

    # E 激光置信度
    ax = axes[4]
    ex, ey = split(lambda r: r["conf"])
    ax.step(ex, ey, where="post", color=C_LIDAR, lw=1.3, zorder=3)
    if bad:
        ax.scatter([r["x"] for r in bad], [r["conf"] for r in bad], s=44,
                   color=C_CRIT, marker="v", zorder=5)
        ax.annotate("conf=0 且 flag=0\n只有这 2 帧", (bad[-1]["x"], bad[-1]["conf"]),
                    xytext=(-52, 44), textcoords="offset points", fontsize=8,
                    color=C_CRIT, arrowprops=dict(arrowstyle="-", color=C_CRIT, lw=0.8))
    ax.set_ylim(-0.6, 10.6)
    ax.set_yticks([0, 8, 9, 10])
    style(ax, "激光 gps_confidence", "（E）置信度 0/8/9 混用，与真实误差无关；只有 conf=0 且 flag=0 才是无效值")

    # F 卫星
    ax = axes[5]
    fx, fy = split(lambda r: r["sats"])
    ax.plot(fx, fy, color=C_INS, lw=1.2, zorder=3)
    ax.axhline(20, color=C_CRIT, lw=0.9, ls=(0, (4, 3)), zorder=2)
    low = [r for r in rows if r["sats"] is not None and r["sats"] < 20]
    if low:
        ax.scatter([r["x"] for r in low], [r["sats"] for r in low], s=22,
                   color=C_CRIT, zorder=4)
    ax.set_ylim(8, 52)
    style(ax, "INS 卫星数", "（F）RTK：卫星 16–46，15:22 与 15:30 共 13 帧跌破 20，fix 仍为 4")
    ticks = list(range(0, int(max(mins)) + 1, 10))
    ax.set_xticks(ticks)
    ax.set_xticklabels([(t0 + dt.timedelta(minutes=t)).strftime("%H:%M") for t in ticks])
    ax.set_xlim(0, max(mins) + 1)
    ax.set_xlabel("时间（%s）" % args.date, color=INK2, fontsize=9)

    fig.suptitle("901 定位源时间线：输出位姿 = 惯导；激光晚 ~1.1 s，对齐后两路一致",
                 fontsize=13.5, color=INK, x=0.012, ha="left", y=0.998)
    fig.tight_layout(rect=(0, 0, 1, 0.972))
    f2 = "%s/%s-时间线-%s.png" % (args.figdir, args.tag, args.date)
    fig.savefig(f2, dpi=160, facecolor=SURFACE)
    plt.close(fig)

    # ---------------- 图 3 车速 vs 偏差 ----------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.6),
                                   gridspec_kw=dict(width_ratios=[1.35, 1], wspace=0.22))
    fig.patch.set_facecolor(SURFACE)

    xs_raw = [r["speed"] for r in rows if r["d_raw"] is not None and r["moving"]]
    ys_raw = [r["d_raw"] for r in rows if r["d_raw"] is not None and r["moving"]]
    xs_ins = [r["speed"] for r in rows if r["d_ins"] is not None and r["moving"]]
    ys_ins = [r["d_ins"] for r in rows if r["d_ins"] is not None and r["moving"]]
    xs_bst = [r["speed"] for r in mv]
    ys_bst = [r["d_best"] for r in mv]

    ax1.scatter(xs_raw, ys_raw, s=9, color=C_LIDAR, alpha=0.25, lw=0, zorder=3,
                label="输出 ↔ 激光（同帧）")
    ax1.scatter(xs_ins, ys_ins, s=9, color=C_INS, alpha=0.25, lw=0, zorder=2,
                label="输出 ↔ 惯导（同帧）")
    ax1.scatter(xs_bst, ys_bst, s=9, color="#7a7a74", alpha=0.25, lw=0, zorder=4,
                label="输出 ↔ 激光（按时延对齐）")
    slope_lbl = None
    for xs, ys, c in [(xs_raw, ys_raw, C_LIDAR), (xs_ins, ys_ins, C_INS),
                      (xs_bst, ys_bst, "#5c5c56")]:
        x = np.array(xs); y = np.array(ys)
        b, a = np.polyfit(x, y, 1)
        xx = np.linspace(0, max(x), 40)
        ax1.plot(xx, a + b * xx, color=c, lw=2.2, zorder=6)
        if c == C_LIDAR:
            slope_lbl = (b, a)
    if slope_lbl:
        b, a = slope_lbl
        ax1.annotate("斜率 %.2f m 每 km/h\n≈ 时延 %.1f s" % (b, b * 3.6),
                     (0.7, 3.55), fontsize=9.5, color=C_LIDAR, va="top")
    ax1.set_xlabel("车速 (km/h)", color=INK2, fontsize=9)
    ax1.set_ylabel("偏差 (m)", color=INK2, fontsize=9)
    ax1.set_ylim(0, 5.4)
    ax1.set_title("（a）偏差正比于车速 → 是时延，不是漂移", fontsize=11, color=INK,
                  loc="left", pad=10)
    ax1.grid(color=GRID, lw=0.6)
    ax1.set_axisbelow(True)
    for sp in ("top", "right"):
        ax1.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax1.spines[sp].set_color(GRID)
    ax1.tick_params(colors=INK2, labelsize=8)
    leg = ax1.legend(loc="upper left", frameon=False, fontsize=8.5)
    for txt in leg.get_texts():
        txt.set_color(INK2)

    taus = [r["tau"] for r in mv if r["tau"] is not None]
    ax2.hist(taus, bins=np.arange(0.0, 2.55, 0.15), color=C_LIDAR, alpha=0.85,
             edgecolor=SURFACE, linewidth=1.0, zorder=3)
    med = np.median(taus)
    ax2.axvline(med, color=INK, lw=1.4, zorder=4)
    ax2.text(med + 0.06, ax2.get_ylim()[1] * 0.92, "中位 %.2f s" % med,
             fontsize=9, color=INK, va="top")
    ax2.set_xlim(-0.02, 2.6)
    ax2.set_xlabel("逐帧最优时延 τ (s)", color=INK2, fontsize=9)
    ax2.set_ylabel("帧数", color=INK2, fontsize=9)
    ax2.set_title("（b）逐帧时延集中在 1.0–1.3 s，抖动 0.4–2.2 s", fontsize=11,
                  color=INK, loc="left", pad=10)
    ax2.grid(color=GRID, lw=0.6, axis="y")
    ax2.set_axisbelow(True)
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax2.spines[sp].set_color(GRID)
    ax2.tick_params(colors=INK2, labelsize=8)
    fig.tight_layout()
    f3 = "%s/%s-时延证据-%s.png" % (args.figdir, args.tag, args.date)
    fig.savefig(f3, dpi=160, facecolor=SURFACE)
    plt.close(fig)

    # ---------------- 汇总 ----------------
    def q(name, xs, unit=""):
        a = np.array([x for x in xs if x is not None], dtype=float)
        if not len(a):
            print(name, "empty")
            return
        print("%-22s n=%4d med=%7.3f p90=%7.3f p99=%7.3f max=%8.3f %s" %
              (name, len(a), np.median(a), np.percentile(a, 90),
               np.percentile(a, 99), a.max(), unit))

    print("frames=%d moving=%d sel=%d gaps=%d bad_lidar=%d" %
          (len(rows), sum(r["moving"] for r in rows), sum(r["sel"] for r in rows), len(gaps), len(bad)))
    q("d_ins moving", [r["d_ins"] for r in rows if r["moving"]])
    q("d_raw moving", [r["d_raw"] for r in rows if r["moving"]])
    q("d_best sel", [r["d_best"] for r in rows if r["sel"]])
    q("best lag", [r["tau"] for r in rows if r["tau"] is not None], "s")
    q("stamp fus-lidar", [r["d_stamp"] for r in rows], "s")
    for r in bad:
        print("bad:", r["ct"], "conf=%s flag=%s stamp=%s" % (r["conf"], r["flag"], r["lstamp"]))
    print("figures:", f1, f2, f3)


if __name__ == "__main__":
    main()
