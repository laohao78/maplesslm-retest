#!/usr/bin/env python3
"""Summarize /amap/nav_route/info (GlobalRouteList) echoed from an rsclbag.

先整包抽 route（0.1 Hz，约 12 条/120 s），再跑本脚本：

  rscl_channel echo -b <bag.rsclbag> /amap/nav_route/info > route.out 2>/dev/null
  python3 -I scripts/retest/route_summary.py route.out

输出每条消息的 steps/links/routeLength/id、首 step/link 的动作与类型，
以及 step main/assistantAction、linkName、linkType 的汇总。
空 route 的样子：steps=[]、routeLength=0、id=0。
用于 docs/06-工作日志/第20天-导航问题总结/导航问题总结-2026-11-26.md。
"""
import json
import sys
from collections import Counter


def blocks(path):
    buf = ""
    for line in open(path, errors="replace"):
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


def short(v, n=60):
    s = str(v)
    return s if len(s) <= n else s[:n] + "..."


def main(path):
    begin = None
    for line in open(path, errors="replace"):
        if line.startswith("begin_time:"):
            begin = int(line.split(":")[1])
            break
    msgs = list(blocks(path))
    print(f"file: {path}  messages={len(msgs)}")
    if not msgs:
        return
    t0 = msgs[0]["header"]["time"]["nanoSec"]
    for i, m in enumerate(msgs):
        t = (m["header"]["time"]["nanoSec"] - t0) / 1e9
        steps = m.get("steps") or []
        nlinks = sum(len(s.get("links") or []) for s in steps)
        print(f"  idx {i:>2} t={t:6.1f}s steps={len(steps):>3} links={nlinks:>4} "
              f"routeLength={m.get('routeLength')} id={m.get('id')}")
        if steps:
            s0 = steps[0]
            print(f"    step0: stepId={s0.get('stepId')} length={s0.get('length')} "
                  f"mainAction={s0.get('mainAction')} assistantAction={s0.get('assistantAction')} "
                  f"links={len(s0.get('links') or [])} start={short(s0.get('startPoint'))} "
                  f"end={short(s0.get('endPoint'))}")
            lks = s0.get("links") or []
            if lks:
                l0 = lks[0]
                print(f"    link0: linkId={l0.get('linkId')} len={l0.get('length')} "
                      f"roadClass={l0.get('roadClass')} formway={l0.get('formway')} "
                      f"linkType={l0.get('linkType')} name={l0.get('linkName')!r} "
                      f"speedLimit={l0.get('speedLimit')} laneNum={l0.get('laneNum')} "
                      f"hasLight={l0.get('hasTrafficLight')} mainAction={l0.get('mainAction')} "
                      f"assisAction={l0.get('assistantAction')} geom={len(l0.get('geometry') or [])}")
    # aggregate over non-empty messages
    names = Counter()
    ltypes = Counter()
    actions = Counter()
    for m in msgs:
        for s in (m.get("steps") or []):
            actions[(s.get("mainAction"), s.get("assistantAction"))] += 1
            for l in (s.get("links") or []):
                names[l.get("linkName")] += 1
                ltypes[l.get("linkType")] += 1
    print(f"  distinct step main/assist actions: {dict(actions)}")
    print(f"  top link names: {names.most_common(8)}")
    print(f"  linkType census: {dict(ltypes)}")


if __name__ == "__main__":
    for p in sys.argv[1:]:
        main(p)
