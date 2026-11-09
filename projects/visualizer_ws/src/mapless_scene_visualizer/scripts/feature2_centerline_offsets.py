#!/usr/bin/env python3
"""功能②：自车车道中心线的横向差（mapless 到底贴着 LD 还是贴着感知）。

订阅三路输入，只发结论，不发原始几何：
    /centerline_offsets/markers   MarkerArray
      - window：自车车道**被计算用到的那一段**（细绿线，x 截到 [-20,20]），
        只标"数是从哪一段算出来的"，不重画三路全图（那三路在「输入①②③」里）；
      - section：x=0 处穿过三个来源 y 的白色细横断面；
      - tick：mapless（绿）/ LD 同 id（青）/ 感知（橙）三个刻线，刻线间距就是 diff；
      - 一行读数（3D 文字只能用 ASCII，rviz 默认字体没有中文）。

口径：x=0 处对每条折线做 y 线性插值再相减，不是最近点距离（见 viz_common 头注释）。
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
        rospy.Timer(rospy.Duration(1.0 / self.hz), self._tick)
        rospy.loginfo('centerline_offsets 已启动：%s/markers' % rospy.get_name())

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
            return None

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
                    y = vc.point_at_x(pts, 0.0)
                    if y is not None and (bd is None or abs(y - my) < bd):
                        best, bd = pts, abs(y - my)
                ld_pts = best
            ldy = vc.point_at_x(ld_pts, 0.0) if ld_pts is not None else None

        pid = py = margin = pe_pts = None
        if self.perception.ok():
            res = vc.pair_perception(lanes[eid], self.perception.msg.roadGeometry.centerlineResults)
            if res is not None:
                pid, py, _, margin, pe_pts = res

        # 计算用到的那一段：自车车道自己的 x 覆盖，两侧截到 [-20, 20]。
        # 画面只画这一段，让人一眼看出数是从哪儿来的。
        lane = lanes[eid]
        win = (max(-20.0, float(lane[:, 0].min())), min(20.0, float(lane[:, 0].max())))

        return dict(lanes=lanes, eid=eid, my=my, ld_pts=ld_pts, ldy=ldy, ld_how=ld_how,
                    pid=pid, py=py, margin=margin, pe_pts=pe_pts, win=win)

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
        if s is None:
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
            out.markers.append(vc.make_text_marker(
                self._readout(s), self.text_xy, self.frame_id, stamp, self.text_size))
        self.pub.publish(out)

    def _readout(self, s):
        lines = ['lateral y at x = 0 (ego frame)',
                 'ego lane %s    %+.2f m' % (s['eid'], s['my'])]
        if s['ldy'] is None:
            lines.append('LD same id       -')
        else:
            tag = '' if s['ld_how'] == 'id' else ' (geo)'
            lines.append('LD same id%s   %+.2f m    diff %+.2f m'
                         % (tag, s['ldy'], s['my'] - s['ldy']))
        if s['py'] is None:
            lines.append('perception       -')
        else:
            lines.append('perception %s  %+.2f m    diff %+.2f m  margin %.2f'
                         % (s['pid'], s['py'], s['my'] - s['py'], s['margin']))
        return '\n'.join(lines)


def main():
    rospy.init_node('centerline_offsets')
    CenterlineOffsets()
    rospy.spin()


if __name__ == '__main__':
    main()
