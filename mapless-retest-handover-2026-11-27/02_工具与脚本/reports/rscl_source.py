#!/usr/bin/env python3
"""rsclbag 读包基础设施（①-B `binding_report.py` / ②-B `centerline_report.py` 共用）。

为什么单独一层：`rscl_channel echo` 那套读法（起子进程、跳过日志噪声行、切
pretty-print JSON、每个通道各自的时间戳口径）原先在几个脚本里各写一遍，于是
同一个坑要在好几个文件里各修一次。2026-11-09～11-11 踩过的三个坑：

  1. `/ehr/ldmap` 的 `mapHeader.timestampNs` 比包时间快 1.46 s（00205）；
  2. `/sensor/ins_location` 的 `measurementTimeNs` 比 `header.time` 晚 1.71 s，
     拿它当时间轴等于用"未来 1.7 s 的位姿"摆 LD；
  3. 有的包（00052）LD 的 `mapHeader` 直接打的是**重跑时刻**（晚 15.7 h），
     按时间戳归并会把整条 LD 流排到最后一帧之后，结果一帧都配不上。

所以这里把通道分成两类，口径写死在一处：
  - **时间序列**（mapless / 感知 / INS）：`stream()` 按时间戳归并，见 `stamp()`；
  - **键值地图**（`/ehr/ldmap`）：`MapStore` 按 key（lane.id）取，**不看时间戳**。
    LD 是全局地图、id 全局唯一，某一帧要用哪条线由"自车车道 id"决定，而不是
    由"消息什么时候到"决定。

开跑前先 `health()` 体检：抽样看每条通道的时间戳离包时间多远、自车车道 id 在
LD 里找不找得到。对不上就吵，不要等报告出来才发现少了一组数。
"""
import json
import os
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import numpy as np

ENV_BASH = "/opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash"
NOISE = ("write /tmp/logs", "begin_time:", "end_time:", "topic:", "bag_path:")

TOPIC_MAPLESS = '/maplesslm/scene_navi_map'
TOPIC_PERC = '/perception/nv_cameras/road_geometry'
TOPIC_LDMAP = '/ehr/ldmap'
TOPIC_INS = '/sensor/ins_location'
TOPIC_CLOUD = '/ehr/ldmap/centerline'

MAX_BUF = 8 << 20           # 单条消息上限，超了就当解析失败丢掉
MAX_STORE = 6000            # 键值库最多存这么多条线（防长包把内存吃光）


# ---------------------------------------------------------------- 读原始文本
def lines(bag, topic):
    """`rscl_channel echo` 一个通道的原始文本行（先 source 环境，再 exec）。"""
    cmd = ["bash", "-lc",
           'source %s >/dev/null 2>&1; exec rscl_channel echo -b "$BAG" %s 2>/dev/null'
           % (ENV_BASH, topic)]
    env = dict(os.environ, BAG=os.path.abspath(bag))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, env=env, text=True, bufsize=1)
    try:
        for line in proc.stdout:
            yield line
    finally:
        proc.stdout.close()
        proc.wait()


def messages(stream):
    """从文本流里切出一个个 pretty-print JSON 消息；日志噪声行直接跳过。

    结束符是行首顶格的 `}`（嵌套对象的 `}` 有缩进，靠 `raw_decode` 失败后继续
    攒来区分），所以不需要知道消息里有没有数组/嵌套对象。
    """
    buf = ""
    for line in stream:
        if not buf:
            if not line.startswith("{"):
                continue
            buf = line
        else:
            buf += line
        if line.rstrip() != "}":
            continue
        try:
            obj = json.JSONDecoder().raw_decode(buf)[0]
        except ValueError:
            if len(buf) > MAX_BUF:
                buf = ""
            continue
        buf = ""
        yield obj


def objects(bag, topic):
    """一个通道的 JSON 消息流（①-B / ②-B 都用这一条路读 rsclbag）。"""
    return messages(lines(bag, topic))


# ---------------------------------------------------------------- 时间戳口径
def mapless_ns(m):
    return ((m.get('roadStructure') or {}).get('mapHeader') or {}).get('timestampNs', 0)


def perc_ns(m):
    return m.get('frameTimestampNs') or 0


def ldmap_ns(m):
    return (m.get('mapHeader') or {}).get('timestampNs', 0)


def ins_ns(m):
    """INS 用 `header.time`，不用 `measurementTimeNs`（后者晚约 1.7 s）。"""
    return (((m.get('header') or {}).get('time') or {}).get('nanoSec')
            or m.get('measurementTimeNs') or 0)


STAMP = {'mapless': mapless_ns, 'perc': perc_ns, 'ldmap': ldmap_ns, 'ins': ins_ns}


def stamp(kind, m):
    return STAMP[kind](m)


def stream(bag, kind, topic):
    """时间序列通道：(时间戳 ns, kind, 消息)，只发带时间戳的。

    同一个时间戳连续出现多次的（复测包尾部会把最后一帧重复吐上百条，t_ns 一模一样）
    只发第一条：它们不含新信息，留着会把"帧数占比"和帧间残差带偏。
    """
    f = STAMP[kind]
    last = None
    n_dup = 0
    for m in objects(bag, topic):
        t = f(m)
        if not t:
            continue
        t = int(t)
        if t == last:
            n_dup += 1
            continue
        last = t
        yield (t, kind, m)
    if n_dup:
        print('  ⚠ %s 通道有 %d 条重复时间戳的消息（包尾重复吐出），已跳过'
              % (topic, n_dup), file=sys.stderr)


# ---------------------------------------------------------------- 数据结构解析
def lanes(road_structure):
    """roadStructure.lanes → {lane.id: Nx2 自车系 x/y}（少于 2 点的丢掉）。"""
    out = {}
    for ln in ((road_structure or {}).get('lanes') or []):
        cps = ln.get('centerPoints') or []
        if len(cps) < 2:
            continue
        out[ln.get('id')] = np.array(
            [[q.get('x', 0.0), q.get('y', 0.0)] for q in cps], dtype=float)
    return out


def perception(road_geometry):
    """roadGeometry.centerlineResults → 带 pointsBv/trackId 的轻对象（几何层只读属性）。"""
    out = []
    for cl in ((road_geometry or {}).get('centerlineResults') or []):
        pts = [SimpleNamespace(x=q.get('x', 0.0), y=q.get('y', 0.0), z=q.get('z', 0.0))
               for q in (cl.get('pointsBv') or [])]
        if len(pts) >= 2:
            out.append(SimpleNamespace(pointsBv=pts, trackId=cl.get('trackId', -1)))
    return out


def ld_raw(m):
    """`/ehr/ldmap` 的 lanes → {id: Nx2 GCJ-02 经纬度}，先不转自车系。

    转自车系要**当前帧的 INS**（地图是全局坐标，用当前位姿摆位即可）；用 LD 自己
    消息到达时刻的 INS 会整条线沿航向漂十几米。
    """
    out = {}
    for ln in ((m or {}).get('lanes') or []):
        cps = ln.get('centerPoints') or []
        if len(cps) < 2:
            continue
        out[ln.get('id')] = np.array(
            [[q.get('x', 0.0), q.get('y', 0.0)] for q in cps], dtype=float)
    return out


# ---------------------------------------------------------------- 键值地图
class MapStore(object):
    """按 key 取值的车道库（LD 地图），后台线程持续并入，取用时只看 key。

    不用时间戳的理由见模块文档第 3 条。`seed()` 先同步读 N 条，保证开头几帧也有
    数据；之后 `start()` 起的线程按包的读入顺序把后面的车道并进来，同 id 后者覆盖。
    """

    def __init__(self, bag, topic=TOPIC_LDMAP, parse=ld_raw, max_items=MAX_STORE):
        self.bag, self.topic, self.parse = bag, topic, parse
        self.max_items = max_items
        self.data = {}
        self.n_msgs = 0
        self._lock = threading.Lock()
        self._gen = objects(bag, topic)
        self._thread = None

    def seed(self, n=1):
        """同步读前 n 条消息；一条都读不到返回 False。"""
        for _ in range(n):
            try:
                m = next(self._gen)
            except StopIteration:
                return self.n_msgs > 0
            self._merge(self.parse(m))
        return True

    def _merge(self, d):
        if not d:
            return
        with self._lock:
            if len(self.data) + len(d) > self.max_items:
                self.data.clear()           # 长包：清空重来，只留最新的一段
            self.data.update(d)
            self.n_msgs += 1

    def _run(self):
        try:
            for m in self._gen:
                self._merge(self.parse(m))
        except Exception:                   # 后台流断了不影响已读到的部分
            pass

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        return self._thread

    def get(self, key):
        with self._lock:
            return self.data.get(key)

    def __len__(self):
        with self._lock:
            return len(self.data)


# ---------------------------------------------------------------- 体检
def _first(bag, topic, n):
    out = []
    gen = objects(bag, topic)
    try:
        for _ in range(n):
            out.append(next(gen))
    except StopIteration:
        pass
    finally:
        gen.close()
    return out


def health(bag, sample=2, verbose=True):
    """开跑前体检：每条通道抽样看时间戳离包时间多远、LD 认不认得自车车道。

    返回 dict（也打印成人话）。不抛异常——这是"告诉你这个包长什么样"，不是校验器；
    真要拦就由调用方看 `ok` 字段。
    """
    t_start = time.time()
    info = {'bag': os.path.basename(bag), 'topics': {}, 'warnings': []}
    ref = None
    first_mapless, first_ld = None, None
    for kind, topic in (('mapless', TOPIC_MAPLESS), ('ins', TOPIC_INS),
                        ('perc', TOPIC_PERC), ('ldmap', TOPIC_LDMAP)):
        # LD 的消息很大（百来条车道），只抽一条，省时间
        ms = _first(bag, topic, 1 if kind == 'ldmap' else sample)
        rec = {'topic': topic, 'n': len(ms), 'first_ns': None, 'last_ns': None,
               'drift_s': None}
        if ms:
            ts = [stamp(kind, m) for m in ms]
            rec['first_ns'], rec['last_ns'] = ts[0], ts[-1]
            if kind == 'mapless':
                first_mapless = ms[0]
                if ref is None:
                    ref = ts[0]
            elif kind == 'ldmap':
                first_ld = ms[0]
        elif kind == 'mapless':
            info['warnings'].append('没有 /maplesslm/scene_navi_map，读不到帧')
        info['topics'][kind] = rec
    if ref:
        for kind, rec in info['topics'].items():
            if rec['first_ns']:
                rec['drift_s'] = (rec['first_ns'] - ref) / 1e9
    ld = info['topics'].get('ldmap') or {}
    if ld.get('first_ns') and ref:
        d = ld['drift_s']
        if abs(d) > 60:
            info['warnings'].append(
                'LD 的 mapHeader 比包时间%s %.1f h —— 不能按时间戳用，按 lane.id 取'
                % ('晚' if d > 0 else '早', abs(d) / 3600.0))
        elif abs(d) > 5:
            info['warnings'].append(
                'LD 的 mapHeader 相对包时间 %+.2f s（不影响取用：按 lane.id 键值库）' % d)
    for kind, rec in info['topics'].items():
        d = rec.get('drift_s')
        if kind != 'ldmap' and d is not None and abs(d) > 5:
            info['warnings'].append(
                '%s 的时间戳比包时间%s %.2f s，检查 stamp() 口径'
                % (kind, '晚' if d > 0 else '早', abs(d)))
    # 自车车道 id 在不在 LD 里
    if first_mapless is not None and first_ld is not None:
        g = load_geometry()
        lanes_now = lanes(first_mapless.get('roadStructure') or {})
        eid, _ = g.ego_lane_y(lanes_now)
        ids = set(ld_raw(first_ld))
        info['ego_lane'] = eid
        info['ld_has_ego'] = (eid in ids) if eid is not None else None
        if eid is not None and eid not in ids:
            info['warnings'].append(
                '自车车道 id %s 不在首条 LD 消息里（后面可能补上，留意覆盖率）' % eid)
    info['ok'] = not info['warnings']
    info['secs'] = round(time.time() - t_start, 1)
    if verbose:
        print(fmt_health(info), file=sys.stderr)
    return info


def fmt_health(info):
    L = ['体检 %s（%.1f s）' % (info['bag'], info['secs'])]
    names = {'mapless': 'mapless', 'ins': 'INS ', 'perc': '感知', 'ldmap': 'LD  '}
    for kind, rec in info['topics'].items():
        d = rec.get('drift_s')
        drift = '—' if d is None else ('%+.2f s' % d if abs(d) < 600 else '%+.1f h' % (d / 3600))
        L.append('  %s %s  抽样 %d 条  时间戳相对包时间 %s'
                 % (names.get(kind, kind), rec['topic'], rec['n'], drift))
    if info.get('ego_lane') is not None:
        L.append('  自车车道 id %s  在首条 LD 里：%s'
                 % (info['ego_lane'], '是' if info.get('ld_has_ego') else '否'))
    for w in info['warnings']:
        L.append('  ⚠ ' + w)
    if not info['warnings']:
        L.append('  没发现问题')
    return '\n'.join(L)


def load_geometry():
    """给别的脚本用：本模块所在目录的 `centerline_geom`（不依赖 PYTHONPATH）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import centerline_geom
    return centerline_geom


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit('用法: python3 -I rscl_source.py <包.rsclbag>')
    h = health(sys.argv[1], verbose=False)
    print(fmt_health(h))
    sys.exit(0 if h['ok'] else 1)
