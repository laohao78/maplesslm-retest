#!/usr/bin/env python3
"""流 D 的曲线图：逐帧 |Δy|（mapless 自车车道 vs LD 同 id 车道）+ 阈值 + 偏移段底色。

用法：lane_match_chart.py <series.csv> <events.tsv> <out.png> <title>
"""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    series, events, png, title = sys.argv[1:5]
    ts, ys = [], []
    with open(series) as f:
        next(f, None)
        for line in f:
            p = line.strip().split(",")
            if len(p) < 2 or not p[1]:
                continue
            ts.append(float(p[0]))
            ys.append(float(p[1]))

    segs = []
    with open(events) as f:
        for line in f:
            p = line.strip().split("\t")
            if len(p) < 6 or p[0].startswith("start"):
                continue
            try:
                segs.append((float(p[0]), float(p[1])))
            except ValueError:
                continue

    thr = 1.5
    fig, ax = plt.subplots(figsize=(13, 4.2), dpi=130)
    ax.plot(ts, ys, lw=0.9, color="#1f77b4", label="|Δy| mapless vs LD")
    ax.axhline(thr, color="#d62728", ls="--", lw=0.9, label=f"threshold {thr} m")
    for i, (s, e) in enumerate(segs):
        ax.axvspan(s, e, color="#d62728", alpha=0.12,
                   label="offset segment" if i == 0 else None)
    ax.set_xlabel("bag time (s)")
    ax.set_ylabel("window mean |Δy| (m)")
    ax.set_title(title)
    ax.set_xlim(min(ts), max(ts))
    ax.grid(alpha=0.25)
    ax.legend(loc="upper right", fontsize=8)
    fig.tight_layout()
    fig.savefig(png)
    print(f"图已写入 {png}", file=sys.stderr)


if __name__ == "__main__":
    main()
