#!/usr/bin/env python3
"""功能② 的离线报告（②-B）：逐帧量三组中心线横向差，排成时间线 + 偏差-时间曲线。

只复述几何：每帧算三组"窗口平均 |Δy|"（mapless-感知 / mapless-LD / 感知-LD），
按和 RViz 节点同一套阈值（`visualizer.yaml` 的 `agree_m` / `diverge_m`）给每帧一个状态，
画成曲线。**不判断对错、不归因**——差得多只说明该去看那几个时刻的图。

用法：
    python3 centerline_report.py <包> [--out 报告.md] [--csv 逐帧.csv] [--png 图.png]
                                 [--start S --end E] [--window 10]
                                 [--agree 0.30] [--diverge 0.50]

两种输入都行，口径相同：
  1. **原始 rsclbag**（推荐，和 ①-B 的 binding_report.py 一样不用转包）：
     用 `rscl_channel echo` 逐通道读 JSON（`/maplesslm/scene_navi_map`、感知、
     `/ehr/ldmap`、`/sensor/ins_location`），LD 是 GCJ-02 经纬度，按该时刻之前
     最近的 INS 位姿转到自车系（§6.4 的口径）。**不需要 source ROS**；
  2. `prepare_viz_bag.py` 转出的可视化包（ROS bag，需要 source ROS）：
     读 `/ehr/ldmap/centerline`（自车系点云、**带 lane_id**），与 RViz 功能② 同源。
     没带 lane_id 的点云会被拒（整包只能当一条线，量出来是错的）。

每帧怎么算（与 `feature2_centerline_offsets.py` / `measure_centerline_offsets.py` 同源，
几何都 import `centerline_geom`）：
  - 自车车道：x 跨 0 且 |y| 最小的车道；LD 按 lane.id 配，点云没 id 时按几何配；
  - 感知：有自己的 trackId，只能按几何配，同时报配对裕度；
  - 偏差：x∈[-window, window] 两条线共同覆盖的部分每 2 m 插值相减，报平均 |Δy| 和最大 |Δy|。
状态码与回放器顶栏一致：
  G 三组两两都 ≤ agree（绿）/ R 三组里最大一对 > diverge（红）/
  P 更接近感知 / L 更接近 LD / = 等距 / - 无法对比 / 空 还没收到 mapless 帧
（"空"在报告里记成"无自车车道"以外的原因，CSV 里留空。）
"""
import argparse
import bisect
import csv
import datetime
import heapq
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import centerline_geom as g          # noqa: E402  纯 numpy 的那一层
import rscl_source as src            # noqa: E402  rsclbag 读包层（与 ①-B 共用）

MIN_SEG_SEC = 0.5
TOP_N = 6

LD_SOURCE = {
    'cloud': '`/ehr/ldmap/centerline` 点云（`prepare_viz_bag.py` 转出，'
             '与 RViz 功能② 同源）',
    'rscl_ros': '`/ehr/ldmap` + `/sensor/ins_location`（从 ROS 包里读，'
                '按该时刻之前的最近 INS 转自车系）',
    'rscl_stream': '`/ehr/ldmap`（按 lane.id 取，后台并集，避开包内时间戳不可信的坑）'
                   ' + `/sensor/ins_location`（用该帧时刻的 INS 位姿转自车系）',
}

# 通道名统一放在 rscl_source 里（①-B 用同一份）
TOPIC_MAPLESS, TOPIC_PERC = src.TOPIC_MAPLESS, src.TOPIC_PERC
TOPIC_LDMAP, TOPIC_INS, TOPIC_CLOUD = src.TOPIC_LDMAP, src.TOPIC_INS, src.TOPIC_CLOUD


# ---------------------------------------------------------------- 读 rsclbag
# 读包那层（起 rscl_channel、切 JSON、各通道时间戳口径、LD 键值库、体检）
# 都在 rscl_source.py，①-B binding_report.py 用的是同一套，改一处两边都好。
def stream_collect(path, start, end, window):
    """rsclbag 直读：mapless/感知/INS 三条流按时间戳归并，LD 按 lane.id 取自车那条。

    LD 不走时间戳归并：有的包 LD 的 mapHeader 是重跑时刻打的（00052：晚 15.7 h），
    按时间排会把整条 LD 流排到最后一帧之后。细节见 rscl_source.MapStore。
    """
    store = src.MapStore(path, src.TOPIC_LDMAP, parse=src.ld_raw)
    if not store.seed(1):                   # 先同步读一条，保证开头几帧也有 LD
        sys.exit('rsclbag 里没有 /ehr/ldmap 车道，无法取 LD 中心线')
    store.start()

    streams = [src.stream(path, 'mapless', TOPIC_MAPLESS),
               src.stream(path, 'perc', TOPIC_PERC),
               src.stream(path, 'ins', TOPIC_INS)]
    ins, perc_lines = None, []
    t0 = None
    out = []
    for t_ns, kind, m in heapq.merge(*streams, key=lambda x: x[0]):
        if kind == 'ins':
            ins = m
        elif kind == 'perc':
            perc_lines = src.perception(m.get('roadGeometry') or {})
        else:                                   # mapless 帧
            if t0 is None:
                t0 = t_ns
            ts = (t_ns - t0) / 1e9
            if start is not None and ts < start:
                continue
            if end is not None and ts > end:
                break                           # 时间序归并，后面的帧用不上
            lanes = src.lanes(m.get('roadStructure') or {})
            eid, _ = g.ego_lane_y(lanes)
            ld_lanes = {}
            if eid is not None:
                raw = store.get(eid)
                if raw is not None and ins is not None:
                    # 只转自车车道：报告只用它，省掉上百条 lane 的逐帧换算
                    ld_lanes = {eid: g.lonlat_to_ego(
                        raw, ins['latitude'], ins['longitude'], ins['yaw'])}
            out.append(_frame(lanes, ld_lanes, perc_lines, ts, t_ns, window))
    if ins is None:
        sys.exit('rsclbag 里没有 /sensor/ins_location，无法把 LD 转到自车系')
    smsg = '（LD 车道库：%d 条线 / %d 条消息）' % (len(store), store.n_msgs)
    return out, 'rscl_stream', smsg


# ---------------------------------------------------------------- 读 ROS bag
def _load_cloud_lanes(msg, vc):
    xy, ids = vc.read_cloud(msg)
    return g.group_by_lane(xy, ids)


def _load_rscl_lanes(msg, ins, cache):
    """转出来的 ROS 包里直接带 roadstruct：GCJ-02 → 自车系，按消息对象缓存。"""
    key = id(msg)
    if key in cache:
        return cache[key]
    out = {}
    if ins is not None:
        for ln in msg.lanes:
            if len(ln.centerPoints) < 2:
                continue
            xy = g.lonlat_to_ego([(q.x, q.y) for q in ln.centerPoints],
                                 ins.latitude, ins.longitude, ins.yaw)
            out[ln.id] = xy
    cache[key] = out
    return out


def collect(bag, start, end, window):
    """ROS 包（prepare_viz_bag.py 转出的可视化包）：一趟读完算每帧。"""
    import rospy                        # noqa: E402  只有这条路径要 ROS
    import viz_common as vc             # noqa: E402

    info = bag.get_type_and_topic_info().topics
    use_cloud = TOPIC_CLOUD in info
    topics = [TOPIC_MAPLESS, TOPIC_PERC]
    if use_cloud:
        topics.append(TOPIC_CLOUD)
    elif TOPIC_LDMAP in info and TOPIC_INS in info:
        topics += [TOPIC_LDMAP, TOPIC_INS]
    else:
        sys.exit('包里既没有 /ehr/ldmap/centerline，也没有 /ehr/ldmap + '
                 '/sensor/ins_location，无法把 LD 转到自车系')

    def rt(sec):
        return None if sec is None else rospy.Time.from_sec(sec)

    ld_lanes, ins, perc_msg = None, None, None
    cloud_checked = False
    cache = {}
    t0 = None
    out = []

    for topic, msg, t in bag.read_messages(topics=topics,
                                           start_time=rt(start), end_time=rt(end)):
        ts = t.to_sec()
        if topic == TOPIC_CLOUD:
            if not cloud_checked:
                # 没带 lane_id 的点云只有"整包一条线"可分组，量出来是错的，宁可报错
                if 'lane_id' not in {f.name for f in msg.fields}:
                    sys.exit('这个 ROS 包的 /ehr/ldmap/centerline 没有 lane_id 字段，'
                             '不能按车道分组。请直接用原始 rsclbag 跑本脚本，'
                             '或先用 prepare_viz_bag.py 转可视化包。')
                cloud_checked = True
            ld_lanes = _load_cloud_lanes(msg, vc)
        elif topic == TOPIC_LDMAP:
            ld_lanes = _load_rscl_lanes(msg, ins, cache)
        elif topic == TOPIC_INS:
            ins = msg
        elif topic == TOPIC_PERC:
            perc_msg = msg
        else:                                   # mapless 帧
            if t0 is None:                      # 包里秒数以第一帧 mapless 为 0
                t0 = ts
            lanes = {}
            for ln in msg.roadStructure.lanes:
                p = g.lane_arrays(ln.centerPoints)
                if len(p) >= 2:
                    lanes[ln.id] = p
            perc_lines = (perc_msg.roadGeometry.centerlineResults
                          if perc_msg is not None else [])
            out.append(_frame(lanes, ld_lanes, perc_lines, ts - t0, int(t.to_nsec()),
                              window))
    return out, ('cloud' if use_cloud else 'rscl_ros')


def _frame(lanes, ld_lanes, perc_lines, t_rel, t_ns, w):
    """一帧的几何：t_rel 是相对第一帧 mapless 的秒数，t_ns 是消息绝对时间（ns）。"""
    eid, _ = g.ego_lane_y(lanes)
    rec = dict(t=float(t_rel), t_ns=int(t_ns), eid=eid, n_lanes=len(lanes),
               ld_ok=ld_lanes is not None, perc_ok=bool(perc_lines),
               ld_how='id', margin=None, code='',
               ld=None, pe=None, lp=None)
    if eid is None:
        rec['code'] = '-'
        return rec

    lane = lanes[eid]
    ld_pts = None
    if ld_lanes:
        if eid in ld_lanes:
            ld_pts = ld_lanes[eid]
        elif -1 in ld_lanes:                    # 点云没带 lane_id：退回几何配对
            rec['ld_how'] = 'geo'
            best, bd = None, None
            for pts in ld_lanes.values():
                d = g.window_delta(lane, pts, w)
                if d is not None and (bd is None or d[1] < bd):
                    best, bd = pts, d[1]
            ld_pts = best

    pe_pts = None
    if perc_lines:
        res = g.pair_perception(lane, perc_lines, x0=-w, x1=w)
        if res is not None:
            rec['margin'] = res[3]
            pe_pts = res[4]

    if ld_pts is not None:
        rec['ld'] = g.window_delta(lane, ld_pts, w)
    if pe_pts is not None:
        rec['pe'] = g.window_delta(lane, pe_pts, w)
    if ld_pts is not None and pe_pts is not None:
        rec['lp'] = g.window_delta(ld_pts, pe_pts, w)
    rec['code'] = code_of(rec)
    return rec


def code_of(rec, agree=0.30, diverge=0.50):
    """状态码：与 feature2_centerline_offsets._status 的优先级一致（阈值可传）。"""
    d = {k: rec[k] for k in ('ld', 'pe', 'lp') if rec[k] is not None}
    if not d:
        return '-'
    vals = [v[1] for v in d.values()]
    if len(d) == 3 and max(vals) <= agree:
        return 'G'
    if max(vals) > diverge:
        return 'R'
    if 'pe' in d and 'ld' in d:
        return '=' if abs(d['pe'][1] - d['ld'][1]) < 0.005 else (
            'P' if d['pe'][1] < d['ld'][1] else 'L')
    return 'P' if 'pe' in d else 'L'


def recode(rows, agree, diverge):
    for r in rows:
        r['code'] = code_of(r, agree, diverge)


# ---------------------------------------------------------------- 统计
def pct(vals, q):
    if not vals:
        return None
    v = sorted(vals)
    i = min(len(v) - 1, max(0, int(round(q * (len(v) - 1)))))
    return v[i]


def segments(rows):
    segs, cur = [], None
    for r in rows:
        if cur and cur['code'] == r['code']:
            cur['end'] = r['t']
            cur['n'] += 1
            cur['end_t_ns'] = r['t_ns']
        else:
            if cur:
                segs.append(cur)
            cur = dict(code=r['code'], start=r['t'], end=r['t'], n=1,
                       start_t_ns=r['t_ns'], end_t_ns=r['t_ns'])
    if cur:
        segs.append(cur)
    return segs


def worst(rows, key, k=TOP_N):
    have = [r for r in rows if r[key] is not None]
    have.sort(key=lambda r: r[key][1], reverse=True)
    return have[:k]


# ---------------------------------------------------------------- 输出
def write_csv(rows, path):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        wr = csv.writer(f)
        wr.writerow(['t_s', 't_ns', 'lane', 'n_lanes', 'ld_ok', 'ld_how', 'perc_ok',
                     'ld_mean', 'ld_max', 'pe_mean', 'pe_max', 'lp_mean', 'lp_max',
                     'margin', 'code'])
        for r in rows:
            def pair(v, i):
                return '' if v is None else '%.3f' % v[i]
            wr.writerow(['%.3f' % r['t'], r['t_ns'], r['eid'] or '', r['n_lanes'],
                         int(r['ld_ok']), r['ld_how'], int(r['perc_ok']),
                         pair(r['ld'], 1), pair(r['ld'], 2),
                         pair(r['pe'], 1), pair(r['pe'], 2),
                         pair(r['lp'], 1), pair(r['lp'], 2),
                         '' if r['margin'] is None else '%.2f' % r['margin'],
                         r['code']])


def panel(rows, args):
    L = []
    w = L.append
    span = rows[-1]['t'] if rows else 0.0
    n = len(rows)
    has_lane = sum(1 for r in rows if r['eid'] is not None)
    has_ld = sum(1 for r in rows if r['ld'] is not None)
    has_pe = sum(1 for r in rows if r['pe'] is not None)
    has_both = sum(1 for r in rows if r['ld'] is not None and r['pe'] is not None)

    w('# 中心线横向差报告')
    w('')
    w('包：`%s`　共 %d 帧 mapless，包内 %.2f s%s' % (
        os.path.basename(args.bag), n, span,
        '' if args.start is None and args.end is None
        else '（只统计 %.1f–%.1f s）' % (args.start or 0, args.end or span)))
    if rows and rows[0]['t_ns']:
        w('首帧时间 0.00 s = %s（北京时间）' % (
            datetime.datetime.fromtimestamp(rows[0]['t_ns'] / 1e9)
            .strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]))
    w('LD 来源：%s' % LD_SOURCE.get(getattr(args, 'ld_source', ''), ''))
    if has_ld == 0:
        w('')
        w('> **本包 LD 一帧都没配上**：第三节起只有 mapless−感知 一组，'
          '`G/R/L` 状态需要三组齐全，所以这里只会出现 `P` / `-`。')
    w('')
    w('> 本报告只复述三路中心线的横向差，**不判断对错、不归因**。')
    w('> 差得多不等于谁错，只说明该把回放器拖到那些时刻看图。')
    w('')
    if args.png:
        w('![三组偏差-时间曲线](%s)' % os.path.basename(args.png))
        w('')
    w('## 一、概况')
    w('')
    w('| 项 | 帧数 | 占全部 |')
    w('|---|---|---|')
    for label, v in (('全部 mapless 帧', n), ('有自车车道', has_lane),
                     ('LD 有同 id 中心线', has_ld), ('感知配上自车车道', has_pe),
                     ('LD 和感知都有', has_both)):
        w('| %s | %d | %.1f%% |' % (label, v, 100.0 * v / n if n else 0))
    w('')
    w('## 二、三组偏差（±%g m 窗口，平均 \\|Δy\\|）' % args.window)
    w('')
    w('| 组 | 有效帧 | 中位 (m) | p90 (m) | 最大 (m) | 最大时刻 (s) |')
    w('|---|---|---|---|---|---|')
    for key, label in (('ld', 'mapless − LD'), ('pe', 'mapless − 感知'),
                       ('lp', 'LD − 感知')):
        have = [r for r in rows if r[key] is not None]
        vals = [r[key][1] for r in have]
        if not have:
            w('| %s | 0 | — | — | — | — |' % label)
            continue
        top = max(have, key=lambda r: r[key][1])
        w('| %s | %d | %.2f | %.2f | %.2f | %.2f |' % (
            label, len(have), pct(vals, 0.5), pct(vals, 0.9), pct(vals, 1.0), top['t']))
    w('')
    w('## 三、状态时间线（阈值与 RViz / 回放器同一套）')
    w('')
    w('绿 `G`：三组两两平均差都 ≤ %.2f m；红 `R`：三组里最大的一对 > %.2f m；'
      '其余按"更接近感知 `P` / 更接近 LD `L`"播报，`=` 等距、`-` 无法对比。'
      % (args.agree, args.diverge))
    w('只列 ≥%.1f s 的段。' % MIN_SEG_SEC)
    w('')
    cnt = {}
    for r in rows:
        cnt[r['code']] = cnt.get(r['code'], 0) + 1
    w('| 状态 | 帧数 | 占全部 |')
    w('|---|---|---|')
    for code, name in (('G', '三条线基本重合'), ('R', '差得较多'),
                       ('P', '更接近感知'), ('L', '更接近 LD'),
                       ('=', '等距'), ('-', '无法对比')):
        if cnt.get(code):
            w('| %s %s | %d | %.1f%% |' % (code, name, cnt[code],
                                           100.0 * cnt[code] / n))
    w('')
    segs = segments(rows)
    long_segs = [s for s in segs if s['end'] - s['start'] >= MIN_SEG_SEC]
    if long_segs:
        w('| 起 (s) | 止 (s) | 时长 (s) | 状态 |')
        w('|---|---|---|---|')
        for s in long_segs:
            w('| %.2f | %.2f | %.2f | %s |' % (s['start'], s['end'],
                                               s['end'] - s['start'], s['code']))
        w('')
    short = [s for s in segs if s['end'] - s['start'] < MIN_SEG_SEC]
    if short:
        w('另有 %d 段短于 %.1f s 没列（合计 %d 帧）。' % (
            len(short), MIN_SEG_SEC, sum(s['n'] for s in short)))
        w('')
    w('## 四、差得最多的时刻')
    w('')
    w('每组取平均差最大的 %d 帧；把这些时刻拖到回放器里看原始几何。' % TOP_N)
    w('**配对裕度**是第二名候选线比配对上的那条差多少：`0.00` 表示只有一条候选或两条一样近，'
      '`inf` 表示感知这一帧只有一条候选线——这类帧的"感知差"可能是配到了隔壁车道，'
      '看数之前先看这一列。')
    w('')
    w('| 组 | 时刻 (s) | 平均 (m) | 最大 (m) | 车道 | 配对裕度 |')
    w('|---|---|---|---|---|---|')
    for key, label in (('ld', 'mapless − LD'), ('pe', 'mapless − 感知'),
                       ('lp', 'LD − 感知')):
        for r in worst(rows, key):
            w('| %s | %.2f | %.2f | %.2f | %s | %s |' % (
                label, r['t'], r[key][1], r[key][2], r['eid'],
                '—' if r['margin'] is None else
                ('%.2f' % r['margin'] if r['margin'] != float('inf') else 'inf（只有一条候选）')))
    w('')
    w('## 五、口径与复跑')
    w('')
    w('- 横向差 = 在 x∈[−%g, +%g] 两条线共同覆盖的部分每 2 m 插值相减，'
      '报平均 \\|Δy\\| 与最大 \\|Δy\\|；不是最近点距离。'
      % (args.window, args.window))
    w('- 自车车道 = mapless 里 x 跨 0 且 \\|y\\| 最小的车道；LD 按 `lane.id` 配，'
      '点云没带 id 时按几何配并标 `geo`；感知有自己的 trackId，只能按几何配，'
      '同时报配对裕度（< 0.3 m 时配对结论不可信）。')
    w('- 阈值 `agree_m` / `diverge_m` / `window_m` 与 `config/visualizer.yaml` 同源，'
      '本报告用的是 `--agree %.2f --diverge %.2f --window %g`。'
      % (args.agree, args.diverge, args.window))
    w('- 复跑：')
    w('')
    w('```bash')
    w('source /opt/ros/noetic/setup.bash && source <workspace>/devel/setup.bash')
    w('python3 projects/visualizer_ws/src/mapless_scene_visualizer/scripts/'
      'centerline_report.py %s --out <报告.md> --csv <逐帧.csv> --png <图.png>'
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
    ap.add_argument('--agree', type=float, default=0.30)
    ap.add_argument('--diverge', type=float, default=0.50)
    ap.add_argument('--no-health', dest='health', action='store_false',
                    help='跳过开跑前的读包体检（默认会先抽样看各通道时间戳）')
    args = ap.parse_args()
    if not os.path.exists(args.bag):
        sys.exit('包不存在: %s' % args.bag)

    # 先当 ROS 包开；开不了（真正的 .rsclbag）就走 rscl_channel 直读
    bag = None
    try:
        import rosbag
        bag = rosbag.Bag(args.bag)
    except Exception:
        bag = None
    if bag is not None:
        try:
            rows, ld_source = collect(bag, args.start, args.end, args.window)
        finally:
            bag.close()
    else:
        if args.health:
            src.health(args.bag, verbose=True)   # 抽样体检，问题当场说
        rows, ld_source, extra = stream_collect(args.bag, args.start, args.end,
                                                args.window)
        print(extra, file=sys.stderr)
    if not rows:
        sys.exit('没有读到任何 scene_navi_map 帧')
    recode(rows, args.agree, args.diverge)
    n_ld = sum(1 for r in rows if r['ld'] is not None)
    if n_ld == 0:
        print('警告：一帧都没配上 LD 中心线，本报告只有 mapless−感知 一组',
              file=sys.stderr)

    if args.csv:
        write_csv(rows, args.csv)
        print('逐帧表已写入 %s（%d 帧）' % (args.csv, len(rows)), file=sys.stderr)

    if args.png:
        csv_path = args.csv or os.path.join(
            os.path.dirname(os.path.abspath(args.png)), '_centerline_frames.csv')
        if not args.csv:
            write_csv(rows, csv_path)
        chart = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             'centerline_report_chart.py')
        title = '%s · 中心线横向差' % os.path.basename(args.bag).split('.')[0]
        ok = subprocess.call([sys.executable, chart, csv_path, args.png, title,
                              '%.2f' % args.agree, '%.2f' % args.diverge]) == 0
        if not ok:
            print('画图失败，报告里不放图', file=sys.stderr)
            args.png = None

    args.ld_source = ld_source
    text = panel(rows, args)
    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            f.write(text)
        print('报告已写入 %s' % args.out, file=sys.stderr)
    else:
        sys.stdout.write(text)

    print('（LD 来源：%s）' % LD_SOURCE[ld_source], file=sys.stderr)


if __name__ == '__main__':
    main()
