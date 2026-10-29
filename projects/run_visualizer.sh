#!/usr/bin/env bash
# 启动 SceneNaviMap 可视化（RViz + 自动回放 bag）
#
# 用法:
#   bash run_visualizer.sh              # 用默认 bag
#   bash run_visualizer.sh <另一个.bag>  # 换包
#   bash run_visualizer.sh ""           # 不回放，只接在线话题
set -u

WS="/home/dfyx/th_workspace/projects/visualizer_ws"
BAG="${1:-$WS/../bags/maplesslm_out_check.000.bag}"

source /opt/ros/noetic/setup.bash
source "$WS/devel/setup.bash"

if ! pgrep -x rosmaster >/dev/null; then
  echo "[visualizer] 启动 roscore ..."
  nohup roscore >/tmp/roscore.log 2>&1 &
  for _ in $(seq 1 20); do sleep 1; pgrep -x rosmaster >/dev/null && break; done
fi

if [ -n "$BAG" ]; then
  if [ ! -f "$BAG" ]; then
    echo "bag 不存在: $BAG" >&2
    exit 1
  fi
  echo "[visualizer] 回放: $BAG"
  exec roslaunch scene_traffic_light_visualizer visualize.launch bag_path:="$BAG"
else
  echo "[visualizer] 只接在线话题，不回放"
  exec roslaunch scene_traffic_light_visualizer visualize.launch play_bag:=false
fi
