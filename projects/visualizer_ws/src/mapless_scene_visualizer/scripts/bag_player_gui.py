#!/usr/bin/env python3
"""带进度条的回放器：像看视频一样反复看同一个包。

顶部两行结论分别来自两个功能节点：
    ① `/traffic_light_visualizer/binding_status`  绑定结论（车道/灯/停止线/nodeID）
    ② `/centerline_offsets/status`               中线偏差（更接近感知还是 LD）
两路都走 `code|中文1|中文2|ASCII` 同一套格式，中文只在这里显示（RViz 的 OGRE 字体没有中文）。

用法（在可视化包里，先起节点的话用同目录的 run_visualizer_player.sh 更省事）:
    source /opt/ros/noetic/setup.bash
    source ~/th_workspace/projects/visualizer_ws/devel/setup.bash
    python3 projects/visualizer_ws/src/mapless_scene_visualizer/scripts/bag_player_gui.py <包>

    # 只发需要的四路（默认就是这四路），想发全包加 --all
    ... /bag_player_gui.py <包> --topics /maplesslm/scene_navi_map \\
        /perception/nv_cameras/road_geometry /ehr/ldmap/centerline

界面：
    进度条     拖动/点击 = 跳到该时刻（拖动中不会被刷新拽回）
    空格       播放/暂停
    ← →        步进 0.1 s；Shift+←/→ 1 s；PgUp/PgDn 5 s
    按钮       0.1 s / 1 s / 5 s 三档，粗细都留着
    ±          播放速率（0.1x … 8x）
    Home/End   跳开头/结尾
    循环       播到结尾自动回开头

暂停时跳转/步进**完全不播放**：直接从 bag 里读每个话题在目标时刻之前最近的
一帧，各发一次，再把 `/clock` 拨到目标时刻，RViz 立刻重画到那一刻。没有
`rosbag play` 子进程，时间轴不走。代价是画面上只有"一帧"（没有连续运动），
这正是暂停时想要的。

实现分两段：
  * 播放：交给 `rosbag play --clock` 子进程，暂停用 SIGSTOP，跳转从目标时刻重启
    （带 --clock 的包中途续播时钟会跳，重启比 SIGCONT 稳）。
  * 暂停时的跳转/步进：不发 `rosbag play`，走 `_snapshot_at()` 的单帧快照。
"""
import argparse
import datetime
import math
from html import escape
import os
import re
import signal
import subprocess
import sys
import time

from python_qt_binding import QT_BINDING, QT_BINDING_VERSION  # noqa: F401
from python_qt_binding.QtCore import Qt, QTimer
from python_qt_binding.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton,
    QSlider, QVBoxLayout, QWidget,
)

RATES = [0.1, 0.25, 0.5, 1.0, 2.0, 4.0, 8.0]
PGID_FILE = "/tmp/bag_player_gui.pgid"   # 当前 rosbag play 的进程组号，给启动脚本收尸用
STEP = 0.1         # 步进按钮/方向键的步长（秒）


class Player(QWidget):
    def __init__(self, bag, topics, start, rate, loop):
        super().__init__()
        self.bag = bag
        self.topics = topics
        self.loop = loop
        self.rate = rate
        self.proc = None
        self.pgid = None
        self.paused = True
        self.pos = start            # 当前播放位置（相对包起点，秒）
        self.t0 = None              # 本次播放的墙上时间起点
        self.pos0 = start           # 本次播放的包内起点
        self.stop_at = None         # 暂停模式下播到这里就停（秒）
        self._ros_ready = False
        self._binding = ""          # 最近一条绑定结论（"R|中文1|中文2|ASCII"）
        self._centerline = ""       # 最近一条中线偏差结论（"P|中文1|中文2|ASCII"）
        self.duration = self._duration()
        self.start_stamp = self._start_stamp()

        self.setWindowTitle("回放器 — " + os.path.basename(bag))
        self._build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(80)
        if self.duration <= 0:
            raise SystemExit("读不到包的时长：%s" % bag)
        # 一打开就把起点那一帧画出来，不然 RViz 是空的，看不出加载成功没有
        try:
            self._snapshot_at(self.pos)
        except Exception as ex:      # 没起 roscore 之类，不影响界面使用
            sys.stderr.write("初始快照失败（可以先起 roscore）: %s\n" % ex)

    def _duration(self):
        """rosbag info 的 duration 形如 `duration:   1:59s`（分:秒），别按冒号直接切。"""
        out = subprocess.run(["rosbag", "info", self.bag],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            line = line.strip()
            if not line.startswith("duration:"):
                continue
            # 形如 `duration: 1:59s (119s)`，括号里就是总秒数
            m = re.search(r"\(([\d.]+)s\)", line)
            if m:
                return float(m.group(1))
            text = line.split(":", 1)[1].strip().rstrip("s")
            parts = text.split(":")
            if len(parts) == 2:
                return int(parts[0]) * 60 + float(parts[1])
            return float(parts[0])
        return 0.0

    def _start_stamp(self):
        """包的第一帧时间（unix 秒），用来把包内时间换算成北京时间。"""
        out = subprocess.run(["rosbag", "info", self.bag],
                             capture_output=True, text=True).stdout
        m = None
        for line in out.splitlines():
            if line.strip().startswith("start:"):
                # start: Oct 20 2026 10:56:39.65 (1792464999.65)
                m = re.search(r"\(([\d.]+)\)", line)
                break
        return float(m.group(1)) if m else 0.0

    # ---------------- UI ----------------
    def _build_ui(self):
        v = QVBoxLayout(self)
        # 绑定结论条：一句话 + 颜色，由可视化节点算好发过来（中文只在这里显示，
        # RViz 的 OGRE 字体没有中文字形）。
        self.bind_label = QLabel()
        self.bind_label.setTextFormat(Qt.RichText)
        self.bind_label.setStyleSheet(
            "font-size: 26px; font-weight: bold; color: #dddddd;")
        self.bind_label.setMinimumHeight(36)
        v.addWidget(self.bind_label)
        # 明细行：三个 id + nodeID。小字号、灰色，不跟结论抢注意力。
        self.bind_detail = QLabel()
        self.bind_detail.setStyleSheet("font-size: 15px; color: #000000;")
        self.bind_detail.setMinimumHeight(22)
        v.addWidget(self.bind_detail)

        # 功能② 的结论：中线到底贴感知还是贴 LD。字号比 ① 小一档，
        # 两行结论同时在场时先读 ① 再看 ②。
        self.cl_label = QLabel()
        self.cl_label.setTextFormat(Qt.RichText)
        self.cl_label.setStyleSheet(
            "font-size: 21px; font-weight: bold; color: #9aa0a6;")
        self.cl_label.setMinimumHeight(30)
        v.addWidget(self.cl_label)
        self.cl_detail = QLabel()
        self.cl_detail.setStyleSheet("font-size: 15px; color: #000000;")
        self.cl_detail.setMinimumHeight(22)
        v.addWidget(self.cl_detail)

        self.time_label = QLabel()
        self.time_label.setStyleSheet("font-family: monospace; font-size: 16px;")
        v.addWidget(self.time_label)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, int(self.duration * 1000))
        self.slider.setValue(int(self.pos * 1000))
        # 拖动/点击进度条：只把值记下来，松手（或点一下）才真正跳过去。
        # 定时刷新时必须跳过 sliderDown，否则每 80 ms 把值写回去，看起来就"拖不动"。
        self.slider.valueChanged.connect(self._on_slider_value)
        self.slider.sliderReleased.connect(self._on_slider_release)
        v.addWidget(self.slider)

        row = QHBoxLayout()
        self.btn_play = QPushButton("▶ 播放")
        self.btn_play.clicked.connect(self.toggle)
        row.addWidget(self.btn_play)

        # 粗调 + 细调都留着：0.1 s 看单帧，1 s / 5 s 快速挪。
        for delta, title in ((0.1, "0.1s"), (1.0, "1s"), (5.0, "5s")):
            back = QPushButton("« " + title)
            back.clicked.connect(lambda _=False, d=delta: self.step(-d))
            row.addWidget(back)
            fwd = QPushButton(title + " »")
            fwd.clicked.connect(lambda _=False, d=delta: self.step(d))
            row.addWidget(fwd)

        row.addWidget(QLabel("速率"))
        self.rate_box = QComboBox()
        self.rate_box.addItems(["%gx" % r for r in RATES])
        self.rate_box.setCurrentIndex(RATES.index(self.rate) if self.rate in RATES else 3)
        self.rate_box.currentIndexChanged.connect(self._on_rate)
        row.addWidget(self.rate_box)
        self.loop_box = QCheckBox("循环")
        self.loop_box.setChecked(self.loop)
        self.loop_box.toggled.connect(lambda v: setattr(self, "loop", v))
        row.addWidget(self.loop_box)
        v.addLayout(row)

        self.hint = QLabel("空格 播放/暂停 · ←/→ 0.1 s · Shift+←/→ 1 s · PgUp/PgDn 5 s · Home/End · ± 调速")
        self.hint.setStyleSheet("color: #888;")
        v.addWidget(self.hint)
        self.resize(1000, 265)
        self._update_label()

    # ---------------- 播放控制 ----------------
    def _launch(self, pos, pause_after=None, rate=None):
        """从 pos 开始真播；pause_after（秒）到了自动暂停（保留给脚本用）。"""
        self._kill()
        self.cur_rate = self.rate if rate is None else rate
        self.pos0 = max(0.0, pos)
        rest = self.duration - self.pos0
        if rest <= 0:
            self.pos = self.duration
            self._update_label()
            return
        # 包路径必须放在 --topics 前面：--topics 会把后面的参数全当话题名吃掉。
        cmd = ["rosbag", "play", self.bag, "--clock", "-s", "%.3f" % self.pos0,
               "-r", "%g" % self.cur_rate, "-u", "%.3f" % rest]
        if self.topics:
            cmd += ["--topics"] + self.topics
        self.proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL,
                                     preexec_fn=os.setsid)
        self.pgid = os.getpgid(self.proc.pid)
        # 把子进程组号落盘：回放器要是被 kill -9 了，启动脚本能照着这个号收尸，
        # 不然 rosbag play 会变成孤儿继续发旧数据，画面在两个时刻之间乱跳。
        try:
            with open(PGID_FILE, "w") as f:
                f.write(str(self.pgid))
        except OSError:
            pass
        self.t0 = time.monotonic()
        self.paused = False
        self.stop_at = None if pause_after is None else (time.monotonic() + pause_after)
        self.pos = self.pos0
        self._update_button()

    # ---------------- 暂停时的"单帧刷新"（完全不播放） ----------------
    def _ensure_ros(self):
        if self._ros_ready:
            return
        import rosbag
        import rospy
        from rosgraph_msgs.msg import Clock
        from std_msgs.msg import String
        rospy.init_node("bag_player_gui", anonymous=True, disable_signals=True)
        self._rospy = rospy
        self._Clock = Clock
        self._bag_handle = rosbag.Bag(self.bag)
        self._clock_pub = rospy.Publisher("/clock", Clock, queue_size=10)
        self._pubs = {}
        self._binding = ""
        self._centerline = ""
        self._rospy.Subscriber("/traffic_light_visualizer/binding_status",
                               String, self._on_binding, queue_size=1)
        self._rospy.Subscriber("/centerline_offsets/status",
                               String, self._on_centerline, queue_size=1)
        self._ros_ready = True

    @staticmethod
    def _wait_conns(pub, timeout=2.0):
        """新建的 Publisher 要等订阅端连上才发得出去，否则第一条消息直接丢掉。
        这里用墙上时间等（不能用 rospy.sleep：节点开着 use_sim_time，睡会等 /clock）。"""
        t_end = time.monotonic() + timeout
        while time.monotonic() < t_end:
            if pub.get_num_connections() > 0:
                return True
            time.sleep(0.02)
        return False

    def _latest_frames(self, t_abs):
        """每个话题取 t_abs 之前最近的一条消息；窗口先 2 s，不够再放宽到 20 s。"""
        out = {}
        for win in (2.0, 20.0):
            start = self._rospy.Time.from_sec(t_abs - win)
            end = self._rospy.Time.from_sec(t_abs + 0.001)
            for topic, msg, _t in self._bag_handle.read_messages(
                    topics=self.topics, start_time=start, end_time=end):
                out[topic] = msg
            if self.topics and len(out) == len(self.topics):
                break
        # 开头几秒：目标之前根本没有消息（比如 Home 跳到 0），就往后找第一条，
        # 否则画面还是上一次的，看起来像"跳转没生效"。
        missing = [t for t in (self.topics or []) if t not in out]
        if missing:
            for topic, msg, _t in self._bag_handle.read_messages(
                    topics=missing,
                    start_time=self._rospy.Time.from_sec(t_abs),
                    end_time=self._rospy.Time.from_sec(t_abs + 20.0)):
                out.setdefault(topic, msg)
        return out

    def _snapshot_at(self, pos):
        """暂停状态下的跳转/步进：只把目标时刻最近的几帧各发一次，不启动任何播放。
        画面会立刻更新，但时间轴不会走，也不会出现"播了一下"。"""
        pos = max(0.0, min(self.duration, pos))
        self._ensure_ros()
        t_abs = self.start_stamp + pos

        # /clock 改到目标时刻：rviz 的 display 用 sim time 判断队列，得先跟上。
        clock = self._Clock()
        clock.clock = self._rospy.Time.from_sec(t_abs)
        self._wait_conns(self._clock_pub)
        self._clock_pub.publish(clock)

        frames = self._latest_frames(t_abs)
        pubs = {}
        for topic, msg in frames.items():
            pub = self._pubs.get(topic)
            if pub is None:
                pub = self._pubs[topic] = self._rospy.Publisher(
                    topic, type(msg), queue_size=1)
            pubs[topic] = (pub, msg)
        for pub, msg in pubs.values():
            self._wait_conns(pub)
        for pub, msg in pubs.values():
            pub.publish(msg)           # 发两遍：第一次可能撞在连接刚建立的瞬间
        self._clock_pub.publish(clock)
        self.pos = pos
        if not self.slider.isSliderDown():
            self.slider.blockSignals(True)
            self.slider.setValue(int(pos * 1000))
            self.slider.blockSignals(False)
        self._update_label()

    def _on_binding(self, msg):
        # ROS 回调在另一个线程，只存字符串，界面更新交给 _tick。
        self._binding = msg.data

    def _on_centerline(self, msg):
        self._centerline = msg.data

    def _update_binding(self):
        text = self._binding
        if not text:
            if self.bind_label.text():
                self.bind_label.setText("")          # 绑定失败/无数据：不输出
            if self.bind_detail.text():
                self.bind_detail.setText("")
            return
        parts = text.split("|")
        code = parts[0] if parts else "W"
        line1 = parts[1] if len(parts) > 1 else ""
        line2 = parts[2] if len(parts) > 2 else ""
        # 完整绑定按灯色，部分绑定统一黄色：code 是灯色字母，部分绑定时前面多个 P。
        colors = {"R": "#ff3b30", "G": "#34c759", "Y": "#ffcc00", "W": "#888888"}
        if code.startswith("P"):
            color = "#e6b800"
        else:
            color = colors.get(code[-1:], "#888888")
        self.bind_label.setStyleSheet(
            "font-size: 26px; font-weight: bold; color: %s;" % color)
        html = escape(line1)
        if html != self.bind_label.text():
            self.bind_label.setText(html)
        if line2 != self.bind_detail.text():
            self.bind_detail.setText(line2)

    def _update_centerline(self):
        text = self._centerline
        if not text:
            if self.cl_label.text():
                self.cl_label.setText("")            # 节点没起/还没有 mapless 帧：不输出
            if self.cl_detail.text():
                self.cl_detail.setText("")
            return
        parts = text.split("|")
        code = parts[0] if parts else "-"
        line1 = parts[1] if len(parts) > 1 else ""
        line2 = parts[2] if len(parts) > 2 else ""
        # 颜色跟 RViz 里三路中心线的配色走：感知橙、LD 青；三线基本重合用绿、
        # 差得较多用红（RViz 那行读数同色），等距/无法对比用灰。
        colors = {"G": "#34c759", "R": "#ff3b30", "P": "#ff8c0d", "L": "#1ad9ff",
                  "=": "#cfcfcf", "-": "#888888"}
        self.cl_label.setStyleSheet(
            "font-size: 21px; font-weight: bold; color: %s;"
            % colors.get(code, "#888888"))
        html = "<span style='color:#8a8f98;'>② 中线</span> " + escape(line1)
        if html != self.cl_label.text():
            self.cl_label.setText(html)
        if line2 != self.cl_detail.text():
            self.cl_detail.setText(line2)

    def _kill(self):
        """先 SIGINT 让 rosbag play 自己注销节点，超时才 SIGKILL。
        直接 SIGKILL 会把它注册的 /play_xxx、/clock publisher 留在 roscore 里，
        残留多了 master 会开始报 XmlRpc 超时、新连接建不起来。"""
        if self.proc is None:
            return
        for sig, wait in ((signal.SIGINT, 1.5), (signal.SIGKILL, 0.0)):
            try:
                os.killpg(self.pgid, sig)
            except ProcessLookupError:
                break
            t_end = time.monotonic() + wait
            while wait and time.monotonic() < t_end:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.02)
            if self.proc.poll() is not None:
                break
        self.proc = None
        self.pgid = None
        try:
            os.unlink(PGID_FILE)
        except OSError:
            pass

    def _pause(self):
        if self.proc is None or self.paused:
            return
        try:
            os.killpg(self.pgid, signal.SIGSTOP)
        except ProcessLookupError:
            return
        self.pos = self.pos0 + (time.monotonic() - self.t0) * self.cur_rate
        self.paused = True
        self._update_button()

    def _resume(self):
        if self.proc is not None and self.paused:
            # 有 --clock 的 rosbag 停过一次后继续播，时钟会跳，所以干脆重开
            self._launch(self.pos)
            return
        self._launch(self.pos)

    def toggle(self):
        if self.paused:
            self._launch(self.pos)
        else:
            self._pause()

    def seek(self, pos):
        """跳转：正在播就接着播，暂停中就只刷新到那一刻（不自动播放）。"""
        pos = max(0.0, min(self.duration, pos))
        if self.paused:
            self._snapshot_at(pos)
        else:
            self._launch(pos)

    def step(self, delta):
        """暂停状态下小步进；如果正在播，先停下来再步进。"""
        if not self.paused:
            self._pause()
        self._snapshot_at(self.pos + delta)

    def _on_slider_value(self, value):
        """拖动中只更新文字；松手或点一下进度条才真正跳转。"""
        target = value / 1000.0
        if self.slider.isSliderDown():
            self.pos = target
            self._update_label()
        else:
            self.seek(target)

    def _on_slider_release(self):
        self.seek(self.slider.value() / 1000.0)

    def _on_rate(self, idx):
        self.rate = RATES[idx]
        if not self.paused:
            self._launch(self.pos)

    # ---------------- 刷新 ----------------
    def _tick(self):
        if not self.paused and self.proc is not None:
            if self.stop_at is not None and time.monotonic() >= self.stop_at:
                self._pause()
                self.stop_at = None
            elif self.proc.poll() is not None:
                at_end = (self.pos0 + (time.monotonic() - self.t0) * self.cur_rate
                          >= self.duration - 0.05)
                if self.loop and at_end:
                    self._launch(0.0)
                else:
                    self.pos = self.duration if at_end else self.pos0
                    self.paused = True
                    self.proc = None
                    self._update_button()
            else:
                self.pos = min(self.duration,
                               self.pos0 + (time.monotonic() - self.t0) * self.cur_rate)
        if not self.slider.isSliderDown():
            self.slider.blockSignals(True)
            self.slider.setValue(int(self.pos * 1000))
            self.slider.blockSignals(False)
        self._update_binding()
        self._update_centerline()
        self._update_label()

    def _update_label(self):
        # 包内时间（相对第一帧）+ 换算出来的北京时间，两个都要
        self.time_label.setText(
            "包内 %s / %s    北京时间 %s    %5.1fx%s" % (
                self._fmt(self.pos), self._fmt(self.duration),
                self._fmt_wall(self.start_stamp + self.pos), self.rate,
                "  已暂停" if self.paused else ""))

    @staticmethod
    def _fmt(t):
        m, s = divmod(max(0.0, t), 60)
        return "%02d:%05.2f" % (int(m), s)

    @staticmethod
    def _fmt_wall(unix):
        if unix <= 0:
            return "-"
        dt = datetime.datetime.fromtimestamp(unix)   # 本机时区 = 北京时间
        return dt.strftime("%H:%M:%S.") + "%03d" % (dt.microsecond // 1000)

    def _update_button(self):
        self.btn_play.setText("▶ 播放" if self.paused else "⏸ 暂停")

    # ---------------- 键盘 ----------------
    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Space:
            self.toggle()
        elif k in (Qt.Key_Left, Qt.Key_Right):
            # Shift 按住 = 1 s 粗调；PageUp/PageDown = 5 s
            d = 1.0 if (e.modifiers() & Qt.ShiftModifier) else STEP
            self.step(-d if k == Qt.Key_Left else d)
        elif k == Qt.Key_PageDown:
            self.step(5.0)
        elif k == Qt.Key_PageUp:
            self.step(-5.0)
        elif k == Qt.Key_Home:
            self.seek(0.0)
        elif k == Qt.Key_End:
            self.seek(self.duration)
        elif k in (Qt.Key_Plus, Qt.Key_Equal):
            self.rate_box.setCurrentIndex(min(len(RATES) - 1, RATES.index(self.rate) + 1))
        elif k == Qt.Key_Minus:
            self.rate_box.setCurrentIndex(max(0, RATES.index(self.rate) - 1))
        else:
            super().keyPressEvent(e)

    def closeEvent(self, e):
        self._kill()
        if self._ros_ready:
            try:
                self._bag_handle.close()
            except Exception:
                pass
        super().closeEvent(e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("bag")
    ap.add_argument("--topics", nargs="*", default=None,
                    help="只播这些话题；默认播可视化需要的四路")
    ap.add_argument("--all", action="store_true", help="播包里全部话题")
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--rate", type=float, default=1.0)
    ap.add_argument("--loop", action="store_true")
    ap.add_argument("--autoplay", action="store_true")
    args = ap.parse_args()

    topics = None if args.all else (args.topics or [
        "/maplesslm/scene_navi_map",
        "/maplesslm/scene_navi_map/stopline",
        "/perception/nv_cameras/road_geometry",
        "/ehr/ldmap/centerline",
    ])

    app = QApplication(sys.argv)
    w = Player(args.bag, topics, args.start, args.rate, args.loop)
    w.show()
    # 放到屏幕底部，别挡住 RViz 的显示树
    geo = app.primaryScreen().availableGeometry()
    w.move(geo.x() + 80, geo.y() + geo.height() - w.height() - 60)
    w.raise_()
    if args.autoplay:
        w.toggle()
    sys.exit(app.exec_() if hasattr(app, "exec_") else app.exec())


if __name__ == "__main__":
    main()
