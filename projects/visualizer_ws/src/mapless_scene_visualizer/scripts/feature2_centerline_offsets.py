#!/usr/bin/env python3
"""功能②：自车车道中心线的横向差（mapless 到底贴着 LD 还是贴着感知）。

订阅三路输入，只发结论，不发原始几何：
    /centerline_offsets/markers   MarkerArray
      - window：自车车道**被计算用到的那一段**（细绿线，x 截到 ±window_m），
        只标"数是从哪一段算出来的"，不重画三路全图（那三路在「输入①②③」里）；
      - section：x=0 处穿过三个来源 y 的白色细横断面（只是给眼睛一个参照）；
      - tick：mapless（绿）/ LD 同 id（青）/ 感知（橙）三个刻线；
      - 一行读数（3D 文字只能用 ASCII，rviz 默认字体没有中文）：三线基本重合变绿，
        两两里最大的一对超过阈值变红。
    /centerline_offsets/status    String，一句话结论，格式与功能① 的 binding_status 相同
      "code|中文1|中文2|ASCII"：code=G 三线基本重合 / R 差得较多 / P 更接近感知 /
      L 更接近 LD / = 等距 / - 无法对比；中文1 给回放器顶栏，中文2 是窗口平均差与车道 id。
      只做算术比较，不判对错；标红只说明"两两不一致、这帧要人工看"，并点名是哪两路差多远。

口径：在 x∈[-window_m, window_m] 上每 2 m 插值相减，报平均 |Δy|、最大 |Δy|
（2026-11-10 从"x=0 单点"改成窗口平均：单点受插值噪声和车头抖动影响太大）。
不是最近点距离。窗口半长、"三线重合"和"差得较多"的阈值都在 visualizer.yaml 里
（`window_m`、`agree_m`、`diverge_m`）。
LD 按 lane.id 配；点云没带 lane_id 时退回按几何配对，读数里标 `geo`。
感知有自己的 trackId，但和 lane.id 不是一套，只能按几何配，同时报配对裕度。

用法:
    跟着可视化包一起起：
        roslaunch mapless_scene_visualizer visualize.launch bag_path:=<可视化包>
    或单独起（注意 launch 会把全局 use_sim_time 留成 true，单跑前先
        rosparam set /use_sim_time false）：
        rosrun mapless_scene_visualizer feature2_centerline_offsets.py
"""
import os
import sys

import numpy as np
import rospy
from sensor_msgs.msg import PointCloud2
from std_msgs.msg import String
from visualization_msgs.msg import MarkerArray

# 经 devel/lib 的 wrapper 启动时 sys.path[0] 是 devel/lib/...，这里补上脚本真实所在目录，
# 保证能找到同目录的 viz_common.py（wrapper 里 __file__ 指向源文件）。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import viz_common as vc  # noqa: E402

try:
    from scene_navimap.msg import SceneNaviMap
except ImportError:  # 没 source 工作区时先让节点起来，收到消息再报错
    SceneNaviMap = None
try:
    from road_geometry.msg import RoadGeometryFrame
except ImportError:
    RoadGeometryFrame = None


class CenterlineOffsets(object):

    def __init__(self):
        self.frame_id = rospy.get_param('~frame_id', 'base_link')
        self.hz = rospy.get_param('~publish_hz', 10.0)
        self.show_lines = rospy.get_param('~show_ego_lane_lines', True)
        self.show_text = rospy.get_param('~show_text', True)
        self.text_xy = (rospy.get_param('~text_x', 24.0), rospy.get_param('~text_y', -16.0))
        self.text_size = rospy.get_param('~text_size', 1.3)
        # 口径参数：窗口半长（±m，配线和取平均都用它）与"三线基本重合"的阈值（m）。
        # 都从 visualizer.yaml 读，回放时改 yaml 就能调，不用改代码。
        self.window_m = float(rospy.get_param('~window_m', 10.0))
        self.agree_m = float(rospy.get_param('~agree_m', 0.30))
        # "差得较多"的阈值：三组两两平均差里最大的那个超过它就标红（code=R）。
        self.diverge_m = float(rospy.get_param('~diverge_m', 0.50))

        self.mapless = vc.TopicCache()
        self.perception = vc.TopicCache()
        self.ldmap = vc.TopicCache()

        if SceneNaviMap is not None:
            # 参数名跟 C++ 节点共用同一份 visualizer.yaml（input_topic），
            # 单独 rosrun 时也认 mapless_topic，都没有就用默认话题。
            mapless_topic = rospy.get_param(
                '~input_topic', rospy.get_param('~mapless_topic', '/maplesslm/scene_navi_map'))
            rospy.Subscriber(mapless_topic, SceneNaviMap, self._on_mapless, queue_size=1)
        else:
            rospy.logerr('scene_navimap 消息包不可用，先 source visualizer_ws/devel/setup.bash')
        if RoadGeometryFrame is not None:
            rospy.Subscriber(rospy.get_param('~perception_topic',
                                             '/perception/nv_cameras/road_geometry'),
                             RoadGeometryFrame, self._on_perception, queue_size=1)
        rospy.Subscriber(rospy.get_param('~ldmap_centerline_topic', '/ehr/ldmap/centerline'),
                         PointCloud2, self._on_ldmap, queue_size=1)

        self.pub = rospy.Publisher('~markers', MarkerArray, queue_size=1)
        self.status_pub = rospy.Publisher('~status', String, queue_size=2)
        rospy.Timer(rospy.Duration(1.0 / self.hz), self._tick)
        rospy.loginfo('centerline_offsets 已启动：%s/markers、%s/status'
                      % (rospy.get_name(), rospy.get_name()))

    def _on_mapless(self, msg):
        self.mapless.put(msg, rospy.Time.now())

    def _on_perception(self, msg):
        self.perception.put(msg, rospy.Time.now())

    def _on_ldmap(self, msg):
        self.ldmap.put(msg, rospy.Time.now())

    # ------------------------------------------------------------ 计算
    def _shot(self):
        if not self.mapless.ok():
            return None
        lanes = {}
        for ln in self.mapless.msg.roadStructure.lanes:
            p = vc.lane_arrays(ln.centerPoints)
            if len(p) >= 2:
                lanes[ln.id] = p
        eid, my = vc.ego_lane_y(lanes)
        if eid is None:
            # 有 mapless 帧但挑不出自车车道：结论栏要能说清是这个原因，
            # 而不是让回放器顶栏空着（空着和"节点没起来"分不开）。
            return dict(eid=None)

        lane = lanes[eid]
        w = self.window_m

        ld_pts, ldy, ld_how = None, None, 'id'
        if self.ldmap.ok():
            xy, ids = vc.read_cloud(self.ldmap.msg)
            ld_lanes = vc.group_by_lane(xy, ids)
            if eid in ld_lanes:
                ld_pts = ld_lanes[eid]
            elif -1 in ld_lanes:          # 点云没带 lane_id：退回几何配对
                ld_how = 'geo'
                best, bd = None, None
                for pts in ld_lanes.values():
                    d = vc.window_delta(lane, pts, w)
                    if d is not None and (bd is None or d[1] < bd):
                        best, bd = pts, d[1]
                ld_pts = best
            ldy = vc.point_at_x(ld_pts, 0.0) if ld_pts is not None else None

        pid = py = margin = pe_pts = None
        if self.perception.ok():
            res = vc.pair_perception(lane, self.perception.msg.roadGeometry.centerlineResults,
                                     x0=-w, x1=w)
            if res is not None:
                pid, py, _, margin, pe_pts = res

        # 窗口内的平均/最大差：功能② 的读数与结论都用这一份，不再只看 x=0 一个断面。
        # 两条线在窗口里重叠不足 2 m 时 window_delta 返回 None，这种也按"这一路没有"处理，
        # 不能让 None 混进 deltas 里（下层都用 d[key] 下标取数）。
        deltas = {}
        for key, a, b in (('ld', lane, ld_pts), ('pe', lane, pe_pts), ('lp', ld_pts, pe_pts)):
            d = vc.window_delta(a, b, w) if (a is not None and b is not None) else None
            if d is not None:
                deltas[key] = d

        # 画面只画计算窗口这一段，让人一眼看出数是从哪儿来的。
        win = (max(-w, float(lane[:, 0].min())), min(w, float(lane[:, 0].max())))

        # ld_ok / perc_ok 用来区分"没收到数据"和"收到但配不上"：
        # 结论里写"这一帧没有感知数据"和"感知配不上自车车道"是两回事。
        return dict(lanes=lanes, eid=eid, my=my, ld_pts=ld_pts, ldy=ldy, ld_how=ld_how,
                    ld_ok=self.ldmap.ok(), pid=pid, py=py, margin=margin, pe_pts=pe_pts,
                    perc_ok=self.perception.ok(), win=win, deltas=deltas)

    def _clipped(self, pts, win):
        """把折线裁到 x∈win 里，按 0.5 m 重采样，返回 Nx2；不足两点返回 None。"""
        if pts is None or len(pts) < 2:
            return None
        p = np.asarray(pts, dtype=np.float64)
        p = p[np.argsort(p[:, 0])]
        lo, hi = max(win[0], float(p[0, 0])), min(win[1], float(p[-1, 0]))
        if hi - lo < 0.5:
            return None
        xs = np.arange(lo, hi + 1e-9, 0.5)
        if xs.size < 2:
            return None
        return np.stack([xs, np.interp(xs, p[:, 0], p[:, 1])], axis=1)

    # ------------------------------------------------------------ 发布
    def _tick(self, _):
        s = self._shot()
        self._publish_status(s)
        if s is None or s['eid'] is None:
            return
        stamp = rospy.Time.now()
        out = MarkerArray()

        if self.show_lines:
            items = []
            # 只画「计算用的那一段」：自车车道在计算窗口内的部分，细线，不盖住原始几何。
            seg = self._clipped(s['lanes'][s['eid']], s['win'])
            if seg is not None:
                items.append(('window', 0, seg, vc.COLOR_MAPLESS, 0.12, 1.0, 0.05))

            # x=0 处的横断面：一条白线穿过三个来源的 y，再用三根短刻线标出各自位置，
            # 刻线间距就是读数里的 diff。
            ys = [y for y in (s['my'], s['ldy'], s['py']) if y is not None]
            if ys:
                lo, hi = min(ys) - 1.2, max(ys) + 1.2
                items.append(('section', 0, np.array([[0.0, lo], [0.0, hi]]),
                              (1.0, 1.0, 1.0), 0.05, 0.7, 0.06))
                items.append(('tick', 0, np.array([[-0.6, s['my']], [0.6, s['my']]]),
                              vc.COLOR_MAPLESS, 0.12, 1.0, 0.07))
                if s['ldy'] is not None:
                    items.append(('tick', 1, np.array([[-0.6, s['ldy']], [0.6, s['ldy']]]),
                                  vc.COLOR_LDMAP, 0.12, 1.0, 0.07))
                if s['py'] is not None:
                    items.append(('tick', 2, np.array([[-0.6, s['py']], [0.6, s['py']]]),
                                  vc.COLOR_PERCEPTION, 0.12, 1.0, 0.07))
            out.markers += vc.make_line_markers(items, self.frame_id, stamp).markers
            # 这一帧缺哪一路就显式删掉那一路的旧标，不然画面会留着上一帧的。
            for ns, mid, ok in (('tick', 1, s['ldy'] is not None),
                                ('tick', 2, s['py'] is not None),
                                ('window', 0, seg is not None)):
                if not ok:
                    out.markers.append(vc.make_delete_marker(ns, mid, self.frame_id, stamp))

        if self.show_text:
            # 读数和顶栏结论同色：重合绿、差得多红，其余白。
            worst = self._worst(s)
            color = None
            if self._agree(s):
                color = vc.COLOR_AGREE
            elif worst is not None and worst[1][1] > self.diverge_m:
                color = vc.COLOR_DIVERGE
            out.markers.append(vc.make_text_marker(
                self._readout(s), self.text_xy, self.frame_id, stamp, self.text_size,
                color=color))
        self.pub.publish(out)

    def _agree(self, s):
        """三线两两平均差都在阈值内（绿）。只有两路时永远不算"三线重合"。"""
        d = s.get('deltas', {})
        return ('pe' in d and 'ld' in d and 'lp' in d
                and max(d['pe'][1], d['ld'][1], d['lp'][1]) <= self.agree_m)

    def _worst(self, s):
        """返回差值最大的那一对的 (键, (平均Δ, 平均|Δ|, 最大|Δ|, 站数))；没有差返回 None。

        "差得多"按窗口平均 |Δ| 判，不按单点最大差：单点受插值噪声影响，用户已经否过。
        """
        d = s.get('deltas', {})
        if not d:
            return None
        k = max(d, key=lambda key: d[key][1])
        return k, d[k]

    def _publish_status(self, s):
        msg = String()
        msg.data = self._status(s)
        self.status_pub.publish(msg)

    def _status(self, s):
        """功能② 的一句话结论，给回放器顶栏（RViz 里那行 ASCII 读数不够显眼）。

        格式与功能① 的 binding_status 对齐："code|中文1|中文2|ASCII"，回放器只读前三段。
        这里只做算术比较：两个 diff 谁的绝对值小就说更接近谁，不说哪个"对"。
        """
        if s is None:
            return ''                      # 还没收到 mapless 帧：不播报
        if s['eid'] is None:
            return '-|mapless 这一帧没有自车车道||'

        d = s.get('deltas', {})
        dp = d['pe'][1] if 'pe' in d else None      # mapless-感知 的平均 |Δ|
        dl = d['ld'][1] if 'ld' in d else None      # mapless-LD 的平均 |Δ|
        dlp = d['lp'][1] if 'lp' in d else None     # 感知-LD 的平均 |Δ|
        th = self.agree_m

        if dp is not None and dl is not None:
            if self._agree(s):
                # 三线两两都在阈值内：绿色，说明这一帧三路基本重合，谁近谁远没意义了。
                code = 'G'
                line1 = ('三条线基本重合：两两平均差 ≤ %.2f m'
                         '（mapless-感知 %.2f、mapless-LD %.2f、感知-LD %.2f）'
                         % (th, dp, dl, dlp))
            elif self._worst(s)[1][1] > self.diverge_m:
                # 有一对差得较多：红色。点名是哪两路差多远，其余两对的数也一起给出，
                # 仍然只报数值，不说哪条线"不对"。
                names = {'ld': 'mapless-LD', 'pe': 'mapless-感知', 'lp': 'LD-感知'}
                k, v = self._worst(s)
                rest = ['%s %.2f' % (names[x], d[x][1]) for x in ('ld', 'pe', 'lp')
                        if x != k and x in d]
                code = 'R'
                line1 = ('三条线彼此差得多：%s 窗口平均差 %.2f m（%s）'
                         % (names[k], v[1], '、'.join(rest)))
            elif abs(dp - dl) < 0.005:
                code = '='
                line1 = '中线在感知与 LD 中间（两路平均差各 %.2f m）' % dp
            elif dp < dl:
                code = 'P'
                line1 = ('中线更接近感知：平均差 %.2f m（LD %.2f m，差出 %.2f m）'
                         % (dp, dl, dl - dp))
            else:
                code = 'L'
                line1 = ('中线更接近 LD：平均差 %.2f m（感知 %.2f m，差出 %.2f m）'
                         % (dl, dp, dp - dl))
        elif dp is not None:
            # 只有一路可比：没有"谁离谁远"可讲，只在平均差本身超阈值时标红。
            code = 'R' if dp > self.diverge_m else 'P'
            why = ('这一帧 LD 没有同 id 中心线' if s.get('ld_ok')
                   else '这一帧没有收到 LD 数据')
            line1 = '%s：平均差 %.2f m（%s）' % (
                '中线与感知差得较多' if code == 'R' else '中线只能对感知', dp, why)
        elif dl is not None:
            code = 'R' if dl > self.diverge_m else 'L'
            why = ('这一帧感知中心线配不上自车车道' if s.get('perc_ok')
                   else '这一帧没有收到感知数据')
            line1 = '%s：平均差 %.2f m（%s）' % (
                '中线与 LD 差得较多' if code == 'R' else '中线只能对 LD', dl, why)
        else:
            code = '-'
            ld_why = ('LD 没有同 id 中心线' if s.get('ld_ok') else '这一帧没有收到 LD 数据')
            pe_why = ('感知配不上自车车道' if s.get('perc_ok') else '没有收到感知数据')
            line1 = '中线无法对比：%s，%s' % (ld_why, pe_why)

        parts = ['lane %s' % s['eid'], '±%g m 平均差' % self.window_m]
        if 'ld' in d:
            parts.append('mapless-LD%s %.2f（最大 %.2f）'
                         % ('' if s['ld_how'] == 'id' else '(geo)', d['ld'][1], d['ld'][2]))
        if 'pe' in d:
            parts.append('mapless-感知 %.2f（最大 %.2f）' % (d['pe'][1], d['pe'][2]))
            parts.append('配对裕度 %.2f' % s['margin'])
        return '%s|%s|%s|' % (code, line1, ' · '.join(parts))

    def _readout(self, s):
        d = s.get('deltas', {})
        lines = ['lateral offset, x in [%g, %g] m (ego frame)'
                 % (-self.window_m, self.window_m),
                 'ego lane %s' % s['eid']]
        if 'ld' in d:
            tag = '' if s['ld_how'] == 'id' else ' (geo)'
            lines.append('vs LD%s          mean %.2f m   max %.2f m'
                         % (tag, d['ld'][1], d['ld'][2]))
        else:
            lines.append('vs LD            -')
        if 'pe' in d:
            lines.append('vs perception  mean %.2f m   max %.2f m   margin %.2f'
                         % (d['pe'][1], d['pe'][2], s['margin']))
        else:
            lines.append('vs perception  -')
        if 'lp' in d:
            lines.append('LD vs perception  mean %.2f m   max %.2f m'
                         % (d['lp'][1], d['lp'][2]))
        return '\n'.join(lines)


def main():
    rospy.init_node('centerline_offsets')
    CenterlineOffsets()
    rospy.spin()


if __name__ == '__main__':
    main()
