#!/usr/bin/env bash
# 启动「可视化 + 带进度条的回放器」，方便反复看同一个包
#
# 用法:
#   bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer_player.sh                 # 默认包
#   bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer_player.sh <包>            # 指定包
#   bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer_player.sh <包> --all      # 播包里所有话题（默认只播四路）
#
# 界面快捷键：
#   空格 播放/暂停 · ←/→ 步进 0.1 s · Home/End 首尾 · +/- 调速
#   暂停时拖进度条/步进完全不播放，只重画目标时刻的那一帧
set -u

WS="/home/dfyx/th_workspace/projects/visualizer_ws"
BAG="${1:-$WS/../bags/00220_v20_54/00220-car001.002.20261020105639_1792464999652823808.bag}"
shift || true

if [ ! -f "$BAG" ]; then
  echo "bag 不存在: $BAG" >&2
  exit 1
fi

set +u
source /opt/ros/noetic/setup.bash
source "$WS/devel/setup.bash"
set -u

if ! pgrep -x rosmaster >/dev/null; then
  echo "[player] 启动 roscore ..."
  nohup roscore >/tmp/roscore.log 2>&1 &
  for _ in $(seq 1 20); do sleep 1; pgrep -x rosmaster >/dev/null && break; done
fi

cleanup() {
  # 回放器被强杀时，它起的 rosbag play 在独立会话里活下来，会继续发旧数据，
  # 画面就在两个时刻之间乱跳。这里按它落盘的进程组号收尸。
  if [ -f /tmp/bag_player_gui.pgid ]; then
    kill -9 -- "-$(cat /tmp/bag_player_gui.pgid)" 2>/dev/null
    rm -f /tmp/bag_player_gui.pgid
  fi
  [ -n "${NODE_PID:-}" ] && kill "$NODE_PID" 2>/dev/null
  [ -n "${RVIZ_PID:-}" ] && kill "$RVIZ_PID" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT INT TERM

echo "[player] 启动可视化节点 + RViz ..."
roslaunch mapless_scene_visualizer visualize.launch play_bag:=false rviz:=false \
  >/tmp/visualizer_player_node.log 2>&1 &
NODE_PID=$!
sleep 8

rviz -d "$WS/src/mapless_scene_visualizer/rviz/visualize.rviz" \
  >/tmp/visualizer_player_rviz.log 2>&1 &
RVIZ_PID=$!
sleep 3

echo "[player] 回放: $BAG"
python3 "$(dirname "$0")/bag_player_gui.py" "$BAG" "$@"
