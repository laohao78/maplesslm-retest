#!/usr/bin/env python3
"""功能② 的连续性分析（②-C）：mapless 自车车道中心线在两帧之间"接不接得上"。

为什么不能直接拿相邻两帧减：中心线是**自车系**的，自车在动。必须先按 INS 的
相对位姿把上一帧的线搬进当前帧的自车系，剩下的残差才是 mapless 自己的不连续。

口径（2026-11-11）：
  1. 相邻两个 mapless 帧，只有两帧都有自车车道才算一对；
  2. 用两帧各自最近的 INS（`header.time`）算相对刚体变换（`centerline_geom.replan`），
     把上一帧中心线搬到当前帧；
  3. 在 x∈[−window, window] 共同覆盖段每 step 米插值相减 Δ（当前 − 搬过来的上一帧）：
        res_mean = 平均 |Δ|          这一对"接得接不上"的主指标
        shift    = 平均 Δ            整体平移分量（正 = 当前帧整条线在左）
        shape    = 平均 |Δ − shift|  去掉整体平移后剩下的形状变化
  4. **LD 底噪**：同一条地图线（`/ehr/ldmap` 同一 lane.id）做完全相同的搬运和相减。
     地图是全局静止的，这个残差就是"这套 INS 位姿本身能抖出多少"，用来给 mapless
     的读数做参照——mapless 不显著高于它，就谈不上 mapless 抖。
  5. 顺带记：车道 id 是否切换、中心线 x 覆盖长度变化。

只复述几何，**不判断对错、不归因**。

用法：
    python3 -I centerline_continuity.py <包.rsclbag> [--out 报告.md] [--csv 逐帧.csv]
                                        [--png 图.png] [--start S --end E]
                                        [--window 10] [--step 2] [--jump 0.15]
"""
import argparse
import bisect
import csv
import datetime
import heapq
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import centerline_geom as g          # noqa: E402
import rscl_source as src            # noqa: E402

TOP_N = 8

# 颜色评判：按「残差 / LD 底噪」的比值定档（绝对残差会被 INS 质量整体抬高，
# 而 LD 底噪就是这份位姿误差的当场测量）。绝对上下限防底噪接近 0 时比值爆炸。
RAT_WARN = 1.5      # ≤ 1.5× 底噪 → 绿
RAT_BAD = 3.0       # > 3× 底噪 → 红
ABS_WARN = 0.005    # 绿的绝对上限（m）
ABS_BAD = 0.05      # 红的绝对下限（m）
KIND_SPLIT = 0.5    # 红帧里 shape/res 的分界：< 平移型，≥ 形状型
MATCH_M = 1.8       # 同 id 的线搬过来后在 x=0 处差多少就当 id 不可信（换按几何配对）


# ---------------------------------------------------------------- 读包
def _ld_pair(store, eid, ins_prev, ins_cur, window, step):
    """同一条 LD 线分别用两帧的 INS 转到自车系再相减 = LD 底噪。"""
    if not eid or ins_prev is None or ins_cur is None:
        return None
    raw = store.get(eid)
    if raw is None:
        return None
    a = g.lonlat_to_ego(raw, ins_prev['latitude'], ins_prev['longitude'],
                        ins_prev['yaw'])
    b = g.lonlat_to_ego(raw, ins_cur['latitude'], ins_cur['longitude'],
                        ins_cur['yaw'])
    d = g.window_diffs(b, a, window, step)
    if d is None:
        return None
    _, dy = d
    return (float(np.mean(np.abs(dy))), float(np.max(np.abs(dy))))


def collect(path, start, end, window, step, match=MATCH_M):
    """合并 mapless / INS / LD，逐帧配对算连续性。

    配对**只比同一条车道**：自车车道 id 变了（过车道分界、变道）时，上一帧那条线
    如果当前帧还有，就比它——否则比的是两条相邻车道，天然差一个车道宽，会把
    "换 id" 误读成"线跳了"。
    """
    store = src.MapStore(path, src.TOPIC_LDMAP, parse=src.ld_raw)
    if not store.seed(1):
        sys.exit('rsclbag 里没有 /ehr/ldmap 车道，LD 底噪算不了（其余指标照常）')
    store.start()

    streams = [src.stream(path, 'mapless', src.TOPIC_MAPLESS),
               src.stream(path, 'ins', src.TOPIC_INS)]
    ins, ins_t = None, None
    origin = None                            # 局部 (E, N) 的原点，取第一条 INS
    t0 = None
    first_ns = None
    prev = None
    rows = []
    for t_ns, kind, m in heapq.merge(*streams, key=lambda x: x[0]):
        if kind == 'ins':
            ins, ins_t = m, t_ns
            if origin is None:
                origin = (m['latitude'], m['longitude'])
            continue
        if t0 is None:
            t0, first_ns = t_ns, t_ns
        ts = (t_ns - t0) / 1e9
        if start is not None and ts < start:
            continue
        if end is not None and ts > end:
            break
        lanes = src.lanes(m.get('roadStructure') or {})
        eid, _ = g.ego_lane_y(lanes)
        cur = dict(t=ts, t_ns=int(t_ns), eid=eid, ins=ins,
                   ins_age=(None if ins_t is None else (t_ns - ins_t) / 1e9),
                   line=(None if eid is None else lanes[eid]),
                   yaw=(None if ins is None else ins['yaw']),
                   pos=(None if ins is None or origin is None else
                        g.enu_of(ins['latitude'], ins['longitude'], *origin)),
                   span_m=(None if eid is None else
                           float(lanes[eid][:, 0].max() - lanes[eid][:, 0].min())))
        if prev is not None:
            rows.append(_pair(prev, cur, lanes, store, window, step, match))
        prev = cur
    return rows, len(store), first_ns


def _pose(rec):
    return (rec['yaw'], rec['pos'])


def _pair(prev, cur, lanes_now, store, window, step, match=MATCH_M):
    """相邻两帧的一条记录。

    配对先认 id、再认位置：00375 这类包的 lane.id 会重新分配（同一个 id 隔一帧指到
    另一条车道），所以同 id 的线还要过一道校验——按位姿搬过来之后，整段窗口的平均
    |Δy| 超过 `match` 就当 id 不可信，改找整段差最小的车道；还超过就不计。
    """
    rec = dict(t=cur['t'], t_ns=cur['t_ns'], dt=cur['t'] - prev['t'],
               lane=cur['eid'], prev_lane=prev['eid'],
               id_switch=(cur['eid'] != prev['eid']),
               ins_age=cur['ins_age'], span_m=cur['span_m'],
               same_lane=True, match='id', matched_lane=prev['eid'],
               res=None, shift=None, shape=None, ld_res=None)
    if (prev['eid'] is None or prev['line'] is None or prev['ins'] is None
            or cur['ins'] is None):
        return rec
    yp, pp = _pose(prev)
    yc, pc = _pose(cur)
    moved = g.replan(prev['line'], yp, pp, yc, pc)

    def _mean(d):
        return None if d is None else float(np.mean(np.abs(d[1])))

    # 比的是"上一帧那条车道"在当前帧的样子：同 id 的线整段对得上就用它。
    # 只对 x=0 一点会把合流处的交叉车道认成同一条（x=0 差 1 m，±10 m 差 14 m）。
    line_now = lanes_now.get(prev['eid'])
    d = g.window_diffs(line_now, moved, window, step) if line_now is not None else None
    if _mean(d) is None or _mean(d) > match:
        best = None
        for lid, other in lanes_now.items():
            if lid == prev['eid']:
                continue
            dd = g.window_diffs(other, moved, window, step)
            m = _mean(dd)
            if m is not None and (best is None or m < best[0]):
                best = (m, lid, dd)
        if best is not None and best[0] <= match:
            d, rec['match'], rec['matched_lane'] = best[2], 'geo', best[1]
        else:
            rec['same_lane'] = False
            return rec
    if d is not None:
        _, dy = d
        shift = float(np.mean(dy))
        rec['res'] = (float(np.mean(np.abs(dy))), float(np.max(np.abs(dy))))
        rec['shift'] = shift
        rec['shape'] = float(np.mean(np.abs(dy - shift)))
    rec['ld_res'] = _ld_pair(store, prev['eid'], prev['ins'], cur['ins'],
                             window, step)
    return rec


# ---------------------------------------------------------------- 统计
def q(vals, p):
    if not vals:
        return None
    v = sorted(vals)
    i = min(len(v) - 1, max(0, int(round(p * (len(v) - 1)))))
    return v[i]


def classify(rows, rat_warn=RAT_WARN, rat_bad=RAT_BAD, split=KIND_SPLIT):
    """给每帧定状态：G 绿 / Y 黄 / R 红；红帧再分 T 平移型 / S 形状型。

    参照是同一帧的 LD 底噪（地图静止，这个数就是 INS 相对位姿本身能抖出的量）。
    算不出底噪的帧用全包底噪中位数兜底，报告里写明有几帧是兜底算的。
    返回 (兜底用的底噪中位数, 兜底帧数)。
    """
    floors = [r['ld_res'][0] for r in rows if r['ld_res'] is not None]
    ref_all = q(floors, 0.5) if floors else 0.0
    n_fallback = 0
    for r in rows:
        r['state'], r['kind'] = '-', ''
        if r['res'] is None:
            continue
        if r['ld_res'] is not None:
            ref = r['ld_res'][0]
        else:
            ref, n_fallback = ref_all, n_fallback + 1
        v = r['res'][0]
        if v <= max(rat_warn * ref, ABS_WARN):
            r['state'] = 'G'
        elif v > max(rat_bad * ref, ABS_BAD):
            r['state'] = 'R'
            if r['shape'] is not None:
                r['kind'] = 'T' if r['shape'] / v < split else 'S'
        else:
            r['state'] = 'Y'
    return ref_all, n_fallback


def segments(rows, jump):
    """res_mean > jump 的连续段。"""
    segs, cur = [], None
    for r in rows:
        hit = r['res'] is not None and r['res'][0] > jump
        if hit:
            if cur is None:
                cur = dict(start=r['t'], end=r['t'], n=0, peak=0.0, peak_t=r['t'],
                           lanes=set(), kind='')
            cur['end'] = r['t']
            cur['n'] += 1
            cur['lanes'].add(r['lane'])
            if r['res'][0] > cur['peak']:
                cur['peak'], cur['peak_t'] = r['res'][0], r['t']
                cur['kind'] = r.get('kind', '')
        elif cur is not None:
            segs.append(cur)
            cur = None
    if cur is not None:
        segs.append(cur)
    # 单帧尖峰也保留：0.7 m 的一帧比拖了两秒的 0.2 m 更值得看
    return segs


# ---------------------------------------------------------------- 输出
def write_csv(rows, path):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        wr = csv.writer(f)
        wr.writerow(['t_s', 't_ns', 'dt', 'lane', 'prev_lane', 'id_switch',
                     'same_lane', 'ins_age', 'res_mean', 'res_max', 'shift',
                     'shape', 'ld_res_mean', 'ld_res_max', 'span_m',
                     'state', 'kind', 'match', 'matched_lane'])
        for r in rows:
            def p2(v):
                return '' if v is None else '%.3f' % v
            wr.writerow(['%.3f' % r['t'], r['t_ns'], '%.3f' % r['dt'],
                         r['lane'] or '', r['prev_lane'] or '', int(r['id_switch']),
                         int(r['same_lane']),
                         '' if r['ins_age'] is None else '%.3f' % r['ins_age'],
                         p2(r['res'][0]) if r['res'] else '',
                         p2(r['res'][1]) if r['res'] else '',
                         p2(r['shift']), p2(r['shape']),
                         p2(r['ld_res'][0]) if r['ld_res'] else '',
                         p2(r['ld_res'][1]) if r['ld_res'] else '',
                         '' if r['span_m'] is None else '%.1f' % r['span_m'],
                         r['state'], r['kind'], r['match'],
                         '' if r['matched_lane'] is None else r['matched_lane']])


def panel(rows, args, n_store, first_ns=None, ld_ref=None, n_fallback=0):
    L = []
    w = L.append
    span = rows[-1]['t'] if rows else 0.0
    n = len(rows) + 1
    ok = [r for r in rows if r['res'] is not None]
    ld_ok = [r for r in rows if r['ld_res'] is not None]
    switches = [r for r in rows if r['id_switch']]
    res = [r['res'][0] for r in ok]
    shape = [r['shape'] for r in ok]
    shift = [abs(r['shift']) for r in ok]
    ldres = [r['ld_res'][0] for r in ld_ok]

    w('# 中心线连续性报告')
    w('')
    w('包：`%s`　共 %d 帧 mapless，包内 %.2f s%s' % (
        os.path.basename(args.bag), n, span,
        '' if args.start is None and args.end is None
        else '（只统计 %.1f–%.1f s）' % (args.start or 0, args.end or span)))
    if first_ns:
        w('首帧时间 0.00 s = %s（北京时间）' % (
            datetime.datetime.fromtimestamp(first_ns / 1e9)
            .strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]))
    w('LD 车道库：%d 条线（作底噪基准）' % n_store)
    w('')
    w('> 本报告只复述"相邻帧接不接得上"，**不判断对错、不归因**。')
    w('> 残差里含 INS 相对位姿的误差，所以 **LD 底噪**那一列才是参照：'
      'mapless 不显著高于它，就谈不上 mapless 抖。')
    w('')
    if args.png:
        w('![连续性曲线](%s)' % os.path.basename(args.png))
        w('')
    w('## 一、概况')
    w('')
    w('| 项 | 值 |')
    w('|---|---|')
    w('| 可配对的相邻帧 | %d（%.1f%%） |' % (len(ok), 100.0 * len(ok) / max(1, len(rows))))
    w('| 其中 LD 底噪也算得出 | %d |' % len(ld_ok))
    w('| 自车车道 id 切换 | %d 次（其中上一帧车道在当前帧缺失 %d 次） |'
      % (len(switches), sum(1 for r in switches if not r['same_lane'])))
    n_geo = sum(1 for r in ok if r.get('match') == 'geo')
    if n_geo:
        w('| 同 id 位置对不上、按几何重配的帧 | %d（id 不可信，见口径） |' % n_geo)
    w('| 帧间隔 dt 中位 | %.3f s |' % (q([r['dt'] for r in rows], 0.5) or 0))
    if ok:
        states = [r['state'] for r in ok]
        share = lambda c: 100.0 * states.count(c) / len(states)
        w('| 状态占比 绿 / 黄 / 红 | %.1f%% / %.1f%% / %.1f%% |'
          % (share('G'), share('Y'), share('R')))
        n_t = sum(1 for r in ok if r['kind'] == 'T')
        n_s = sum(1 for r in ok if r['kind'] == 'S')
        w('| 红帧类型 平移型 / 形状型 | %d / %d（shape/res 分界 %.1f） |'
          % (n_t, n_s, KIND_SPLIT))
        if n_fallback and ld_ref is not None:
            w('| 缺 LD 底噪、用全包中位 %.3f m 兜底的帧 | %d |' % (ld_ref, n_fallback))
    ages = [r['ins_age'] for r in rows if r['ins_age'] is not None]
    if ages:
        w('| INS 时效（帧时间 − INS 时间）中位 / p99 / 最大 | %.3f / %.3f / %.3f s |'
          % (q(ages, 0.5), q(ages, 0.99), max(ages)))
    w('')
    w('## 二、帧间残差（±%g m 窗口，平均 \\|Δy\\|）' % args.window)
    w('')
    w('| 指标 | 中位 (m) | p90 (m) | p99 (m) | 最大 (m) | 最大时刻 (s) |')
    w('|---|---|---|---|---|---|')
    for label, vals, key in (('mapless 帧间残差（主指标）', res, 'res'),
                             ('　其中形状分量', shape, 'shape'),
                             ('　其中整体平移 \\|shift\\|', shift, 'shift'),
                             ('LD 底噪（同样搬运后）', ldres, 'ld_res')):
        if not vals:
            w('| %s | — | — | — | — | — |' % label)
            continue
        top = max(ok, key=lambda r: (r[key] if key != 'res' else r['res'][0])) \
            if key != 'ld_res' else max(ld_ok, key=lambda r: r['ld_res'][0])
        v = top['res'][0] if key == 'res' else (top['ld_res'][0] if key == 'ld_res'
                                                else top[key])
        w('| %s | %.2f | %.2f | %.2f | %.2f | %.2f |' % (
            label, q(vals, 0.5), q(vals, 0.9), q(vals, 0.99), max(vals), top['t']))
    if res and ldres:
        w('')
        w('mapless 帧间残差中位 %.2f m，LD 底噪中位 %.2f m，比值 **%.1f×**。'
          % (q(res, 0.5), q(ldres, 0.5),
             (q(res, 0.5) / q(ldres, 0.5)) if q(ldres, 0.5) else float('nan')))
    w('')
    w('## 三、跳变段（帧间残差 > %.2f m 的连续段，含单帧尖峰）' % args.jump)
    w('')
    segs = segments(rows, args.jump)
    if segs:
        w('| 起 (s) | 止 (s) | 时长 (s) | 帧数 | 峰值 (m) | 峰值时刻 (s) | 类型 | 车道 |')
        w('|---|---|---|---|---|---|---|---|')
        kind_cn = {'T': '平移型', 'S': '形状型'}
        for s in sorted(segs, key=lambda s: s['peak'], reverse=True)[:TOP_N]:
            w('| %.2f | %.2f | %.2f | %d | %.2f | %.2f | %s | %s |' % (
                s['start'], s['end'], s['end'] - s['start'], s['n'], s['peak'],
                s['peak_t'], kind_cn.get(s['kind'], '—'),
                ','.join(str(x) for x in sorted(s['lanes'])[:3])))
        w('')
        w('共 %d 段，占 %.1f%% 的帧。' % (
            len(segs), 100.0 * sum(s['n'] for s in segs) / max(1, len(rows))))
    else:
        w('没有帧间残差超过 %.2f m 的段。' % args.jump)
    w('')
    w('## 四、自车车道 id 切换')
    w('')
    if switches:
        w('| 时刻 (s) | 原车道 | 新车道 | 本对残差 (m) |')
        w('|---|---|---|---|')
        for r in switches[:20]:
            w('| %.2f | %s | %s | %s |' % (
                r['t'], r['prev_lane'], r['lane'],
                '—' if not r['res'] else '%.2f' % r['res'][0]))
        if len(switches) > 20:
            w('')
            w('（只列前 20 次，共 %d 次）' % len(switches))
    else:
        w('整段没有切换自车车道。')
    w('')
    w('## 五、口径与复跑')
    w('')
    w('- 帧间残差 = 用两帧各自最近的 INS 算相对刚体变换，把上一帧中心线搬进当前帧，'
      '在 x∈[−%g, +%g] 共同覆盖段每 %g m 插值相减，报平均 \\|Δy\\|。'
      % (args.window, args.window, args.step))
    w('- 形状分量 = 去掉整体平移（站点 Δ 的均值）之后的平均 \\|Δy\\|；'
      '整体平移大 → 多半是位姿/坐标；形状大 → 线本身在变形。')
    w('- LD 底噪 = 同一 lane.id 的地图线做**完全相同**的搬运和相减。'
      '地图静止，这个数就是 INS 相对位姿本身能抖出的量。')
    w('- 配对先认 id、再认位置：把上一帧那条线按位姿搬到当前帧，和同 id 的线比整段 ±%g m '
      '的平均 |Δy|，超过 `--match`（默认 %.1f m）就当这个 id 是重新分配的（有的包里 id '
      '不全局唯一），改找整段差最小的车道；最小的也超出就算配不上、不计入统计。'
      % (args.window, args.match))
    w('- 只比**同一条车道**：自车车道 id 变了就用"上一帧那条线"在当前帧的位置比；'
      '当前帧已经没有那条线（`same_lane=0`）则这一对不参与统计——否则量到的是'
      '两条相邻车道之间的车道宽，不是抖动。')
    w('- INS 时效那一行要一起看：INS 断档时"最近的 INS"本身有几米误差，'
      '会把残差和 LD 底噪一起顶高。')
    w('- 颜色评判（概况里的占比、图上的状态带）：`绿 = 残差 ≤ max(1.5×LD底噪, 5 mm)`，'
      '`红 = 残差 > max(3×LD底噪, 50 mm)`，其余为黄。按比值而不是绝对值，是因为残差里含'
      'INS 相对位姿的误差，同一段路 INS 差一点整体就抬起来；LD 底噪就是这份误差的当场测量。')
    w('- 红帧再分**平移型**（shape/res < 0.5）和**形状型**（≥ 0.5）：前者整条线一起挪、'
      '形状没变，后者线本身在变形。这只是描述残差长什么样，不判断是哪一路的问题。')
    if n_fallback and ld_ref is not None:
        w('- 本包有 %d 帧算不出 LD 底噪（上一帧那条线在当前帧没有），这几帧的比值参照'
          '用全包底噪中位数 %.3f m。' % (n_fallback, ld_ref))
    w('- 跳变阈值 `--jump` 默认 %.2f m：2026-11-11 在 00052 / 00205 的四个包上校准过——'
      '残差 p99 在 0.03–0.11 m，0.05 m 会放进大量正常帧（0.3%%–2.9%%），0.30 m 又几乎打不到东西。'
      % args.jump)
    w('- 复跑：')
    w('')
    w('```bash')
    w('python3 projects/visualizer_ws/src/mapless_scene_visualizer/scripts/'
      'centerline_continuity.py %s --out <报告.md> --csv <逐帧.csv> --png <图.png>'
      % os.path.basename(args.bag))
    w('```')
    w('')
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('bag')
    ap.add_argument('--out')
    ap.add_argument('--csv')
    ap.add_argument('--png')
    ap.add_argument('--start', type=float)
    ap.add_argument('--end', type=float)
    ap.add_argument('--window', type=float, default=10.0)
    ap.add_argument('--step', type=float, default=2.0)
    ap.add_argument('--jump', type=float, default=0.15)
    ap.add_argument('--rat-warn', type=float, default=RAT_WARN,
                    help='绿档：残差 ≤ 该倍数 × LD 底噪（默认 1.5）')
    ap.add_argument('--rat-bad', type=float, default=RAT_BAD,
                    help='红档：残差 > 该倍数 × LD 底噪（默认 3.0）')
    ap.add_argument('--kind-split', type=float, default=KIND_SPLIT,
                    help='红帧平移型/形状型的分界 shape/res（默认 0.5）')
    ap.add_argument('--match', type=float, default=MATCH_M,
                    help='同 id 的线位置差超过这么多米就当 id 重新分配、改按几何配对（默认 1.8）')
    ap.add_argument('--no-health', dest='health', action='store_false')
    args = ap.parse_args()
    if not os.path.exists(args.bag):
        sys.exit('包不存在: %s' % args.bag)

    if args.health:
        src.health(args.bag, verbose=True)
    rows, n_store, first_ns = collect(args.bag, args.start, args.end,
                                      args.window, args.step, args.match)
    if not rows:
        sys.exit('没有读到可配对的相邻帧')

    ld_ref, n_fallback = classify(rows, args.rat_warn, args.rat_bad, args.kind_split)

    if args.csv:
        write_csv(rows, args.csv)
        print('逐帧表已写入 %s（%d 对）' % (args.csv, len(rows)), file=sys.stderr)
    if args.png:
        csv_path = args.csv or os.path.splitext(args.png)[0] + '.csv'
        if not args.csv:
            write_csv(rows, csv_path)
        chart = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'centerline_continuity_chart.py')
        stem = os.path.splitext(os.path.basename(args.bag))[0]
        # 复测包的命名有 -fix，也有 -v1139 这种；都标成"复测"，否则两张图同名
        tag = ' · 复测' if re.search(r'-(?:fix|v\d+)$', stem) else ''
        title = '%s%s · 中心线连续性' % (stem.split('.')[0], tag)
        ok = subprocess_call([sys.executable, chart, csv_path, args.png, title,
                              '%.2f' % args.jump])
        if not ok:
            print('画图失败，报告里不放图', file=sys.stderr)
            args.png = None
    text = panel(rows, args, n_store, first_ns, ld_ref, n_fallback)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print('报告已写入 %s' % args.out, file=sys.stderr)
    else:
        sys.stdout.write(text)


def subprocess_call(argv):
    import subprocess
    return subprocess.call(argv) == 0


if __name__ == '__main__':
    main()
