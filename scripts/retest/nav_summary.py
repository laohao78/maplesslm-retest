#!/usr/bin/env python3
"""Summarize /amap/nav_realtime/info echoed from an rsclbag.

先整包抽 nav（1 Hz，约 120 条/120 s），再跑本脚本出逐项统计：

  rscl_channel echo -b <bag.rsclbag> /amap/nav_realtime/info > nav.out 2>/dev/null
  python3 -I scripts/retest/nav_summary.py nav.out

输出：naviType / isOutOfRoute 的区间、车道数组空/非空、curLink/curStep、
elevated/parallel、红绿灯相位（当前相位、相位窗、state 普查、倒计时单位）等。
用于 docs/06-工作日志/第20天-导航问题总结/导航问题总结-2026-11-26.md。
"""
import json
import sys
from collections import Counter


def blocks(lines):
    buf = ""
    for line in lines:
        s = line.rstrip()
        if not buf:
            if not line.startswith("{"):
                continue
            buf = line
        else:
            buf += line
        if s != "}":
            continue
        try:
            yield json.JSONDecoder().raw_decode(buf)[0]
        except ValueError:
            pass
        buf = ""


def runs(values):
    """Return list of (value, start_idx, end_idx_exclusive)."""
    out = []
    if not values:
        return out
    start = 0
    for i in range(1, len(values)):
        if values[i] != values[start]:
            out.append((values[start], start, i))
            start = i
    out.append((values[start], start, len(values)))
    return out


def lane_tuple(v):
    fg = v.get("laneInfo", {}).get("foregroundLane")
    bg = v.get("laneInfo", {}).get("backgroundLane")
    li = v.get("laneInfo", {}).get("linkIdx")
    si = v.get("laneInfo", {}).get("stepIdx")
    return (tuple(fg) if fg is not None else None,
            tuple(bg) if bg is not None else None, li, si)


def main(path):
    msgs = list(blocks(open(path, errors="replace")))
    print(f"file: {path}")
    print(f"messages: {len(msgs)}")
    if not msgs:
        return
    # bag begin/end from echo preamble
    begin = end = None
    for line in open(path, errors="replace"):
        if line.startswith("begin_time:"):
            begin = int(line.split(":")[1])
        elif line.startswith("end_time:"):
            end = int(line.split(":")[1])
    times = [m.get("header", {}).get("time", {}).get("nanoSec", 0) for m in msgs]
    print(f"nav header span: {times[0]} .. {times[-1]}  ({(times[-1]-times[0])/1e9:.1f}s)")
    if begin:
        print(f"bag span:        {begin} .. {end}  ({(end-begin)/1e9:.1f}s)")
        print(f"first msg offset from bag begin: {(times[0]-begin)/1e9:+.3f}s")

    nt = [m.get("naviType") for m in msgs]
    print("\n-- naviType run-length --")
    for val, a, b in runs(nt):
        print(f"  {str(val):>4}  idx {a:>4}..{b:>4}  {b-a:>3} msgs  "
              f"t={(times[a]-times[0])/1e9:7.1f}s..{(times[b-1]-times[0])/1e9:7.1f}s")

    oor = [m.get("isOutOfRoute") for m in msgs]
    print("\n-- isOutOfRoute run-length --")
    for val, a, b in runs(oor):
        print(f"  {str(val):>4}  idx {a:>4}..{b:>4}  {b-a:>3} msgs  "
              f"t={(times[a]-times[0])/1e9:7.1f}s..{(times[b-1]-times[0])/1e9:7.1f}s")
    print(f"  true count: {sum(1 for x in oor if x)} / {len(oor)}")

    print("\n-- laneInfo --")
    lt = [lane_tuple(m) for m in msgs]
    empty_fg = sum(1 for x in lt if not x[0])
    empty_bg = sum(1 for x in lt if not x[1])
    print(f"  foregroundLane empty: {empty_fg}/{len(lt)}   backgroundLane empty: {empty_bg}/{len(lt)}")
    for val, a, b in runs(lt):
        fg, bg, li, si = val
        print(f"  idx {a:>4}..{b:>4}  {b-a:>3} msgs  t={(times[a]-times[0])/1e9:7.1f}s.."
              f"{(times[b-1]-times[0])/1e9:7.1f}s  fg={list(fg) if fg else '[]'} "
              f"bg={list(bg) if bg else '[]'} linkIdx={li} stepIdx={si}")

    print("\n-- elevatedRoadStatus / parallelRoadStatus --")
    el = [(m.get("elevatedRoadStatus"), m.get("parallelRoadStatus")) for m in msgs]
    for val, a, b in runs(el):
        roads = Counter(m.get("curRoadNameNavi") for m in msgs[a:b]).most_common(3)
        print(f"  elev={val[0]} par={val[1]}  idx {a:>4}..{b:>4}  {b-a:>3} msgs  "
              f"t={(times[a]-times[0])/1e9:7.1f}s..{(times[b-1]-times[0])/1e9:7.1f}s  roads={roads}")

    print("\n-- curLink / curStep (dist ignored) --")
    cs = [(m.get("curLink"), m.get("curStep")) for m in msgs]
    for val, a, b in runs(cs):
        print(f"  link={val[0]} step={val[1]}  idx {a:>4}..{b:>4}  {b-a:>3} msgs")

    print("\n-- trafficLightInfo --")
    n_outer = [len(m.get("trafficLightInfo") or []) for m in msgs]
    print(f"  outer count: min={min(n_outer)} max={max(n_outer)} "
          f"nonzero={sum(1 for x in n_outer if x)}/{len(n_outer)}")
    for i, m in enumerate(msgs):
        tls = m.get("trafficLightInfo") or []
        if not tls:
            continue
        print(f"  first message with lights: idx {i}, t={(times[i]-times[0])/1e9:.1f}s, {len(tls)} outer")
        for j, tl in enumerate(tls[:2]):
            inner = tl.get("trafficLightInfo") or []
            print(f"    outer[{j}]: len={tl.get('length')} linkIndex={tl.get('linkIndex')} "
                  f"linkId={tl.get('linkId')} stepIndex={tl.get('stepIndex')} "
                  f"pathId={tl.get('pathId')} dir={tl.get('dir')} "
                  f"coord={tl.get('coord')} phases={len(inner)}")
            for p in inner[:8]:
                st, en = p.get("startTime"), p.get("endTime")
                dur = (en - st) if isinstance(st, int) and isinstance(en, int) else None
                print(f"      {st}..{en} ({dur}s) state={p.get('trafficLightState')} "
                      f"lastSeconds={p.get('lastSeconds')}")
        break

    # phase state census + current phase selected by message time
    states = Counter()
    cur_states = Counter()
    no_phase = 0
    phase_windows = set()
    int64max = 0
    bad_win = 0
    pathids = set()
    for i, m in enumerate(msgs):
        now = times[i] / 1e9
        for tl in (m.get("trafficLightInfo") or []):
            for k in ("linkIndex", "stepIndex", "linkId"):
                if tl.get(k) == 2**63 - 1:
                    int64max += 1
            pathids.add(tl.get("pathId"))
            found = None
            for p in (tl.get("trafficLightInfo") or []):
                states[p.get("trafficLightState")] += 1
                st, en = p.get("startTime"), p.get("endTime")
                if isinstance(st, int) and isinstance(en, int):
                    phase_windows.add((st, en, p.get("trafficLightState")))
                    if st >= en:
                        bad_win += 1
                    if st <= now < en:
                        found = p.get("trafficLightState")
            if found is None:
                no_phase += 1
            else:
                cur_states[found] += 1
    print(f"  phase states census: {dict(states)}")
    print(f"  current phase by msg time: {dict(cur_states)}  no phase covers now: {no_phase}")
    print(f"  distinct windows: {len(phase_windows)}  start>=end: {bad_win}  "
          f"int64max ids: {int64max}  distinct pathIds: {len(pathids)}")
    for w in sorted(phase_windows)[:12]:
        print(f"    {w[0]}..{w[1]} ({w[1]-w[0]}s) state={w[2]}")
    # continuity check over the sorted union of windows
    ws = sorted(phase_windows)
    gaps = [(ws[k][1], ws[k+1][0]) for k in range(len(ws)-1) if ws[k][1] != ws[k+1][0]]
    print(f"  window gaps (end != next start): {len(gaps)}")
    for g in gaps[:6]:
        print(f"    gap {g[0]} -> {g[1]}  ({g[1]-g[0]}s)")

    # inter-arrival
    diffs = [(times[k+1]-times[k])/1e9 for k in range(len(times)-1)]
    if diffs:
        ds = sorted(diffs)
        print(f"\n-- inter-arrival: min={ds[0]:.3f} median={ds[len(ds)//2]:.3f} max={ds[-1]:.3f}s")


if __name__ == "__main__":
    main(sys.argv[1])
