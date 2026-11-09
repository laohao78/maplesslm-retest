#!/usr/bin/env bash
# 启动 SceneNaviMap 可视化（RViz + 自动回放 bag）
#
# 用法:
#   bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer.sh              # 用默认 bag
#   bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer.sh <另一个.bag>  # 换包
#   bash projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer.sh ""           # 不回放，只接在线话题
set -u

WS="/home/dfyx/th_workspace/projects/visualizer_ws"
# 默认用原始包（话题全，含感知车道线和交通标志）；
# 只看我们自己跑出的结果时，另传 bags/maplesslm_out_check.000.bag
BAG="${1:-$WS/../bags/original/00004-car001.006.20261026173558_1793007358894233344.bag}"

set +u
source /opt/ros/noetic/setup.bash
source "$WS/devel/setup.bash"
set -u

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
  exec roslaunch mapless_scene_visualizer visualize.launch bag_path:="$BAG"
else
  echo "[visualizer] 只接在线话题，不回放"
  exec roslaunch mapless_scene_visualizer visualize.launch play_bag:=false
fi
