#!/usr/bin/env bash
# RSCL bag -> ROS bag 转换（封装 usharing_ros_rscl_transform 的 msg_transform）
#
# 用法:
#   bash rscl2ros.sh <输入.rsclbag|输入目录> [输出目录]
#
# 把交接链路的 6 个坑都处理掉了（详见 接手第一步_RSCL转ROS.md）:
#   1. 不 source env.bash（否则 libgfortran.so.3 缺失）
#   2. cd 到工具 bin/ 下运行（它按 ../config/topic.json 找配置）
#   3. -i 传目录（工具扫目录下的 *.rsclbag）
#   4. 自动拉起 roscore
#   5. 补 libl3_msgs_capnp.so 的搜索路径
#   6. 提示输出体积约为输入的 2 倍（rsclbag 压缩、ROS bag 不压缩）
set -uo pipefail

TOOL_DIR="/home/dfyx/th_workspace/refs/段钧珂交接/02_脚本与工具/usharing_ros_rscl_transform"
MSGS_LIB="/home/dfyx/senseauto-msgs-V2.15.0-2026-06-15-x86-Linux/opt/senseauto/tmp/senseauto-msgs/lib"

if [ "$#" -lt 1 ]; then
  echo "用法: bash $0 <输入.rsclbag|输入目录> [输出目录]" >&2
  exit 1
fi

INPUT="$1"
OUT_DIR="${2:-$(dirname "$(readlink -f "$INPUT")")/ros_converted}"

if [ ! -e "$INPUT" ]; then
  echo "输入不存在: $INPUT" >&2
  exit 1
fi

# 输入是单个文件时，建一个只含软链接的临时目录（工具只认目录）
CLEANUP_DIR=""
if [ -f "$INPUT" ]; then
  CLEANUP_DIR="$(mktemp -d /tmp/rscl2ros_in.XXXXXX)"
  ln -s "$(readlink -f "$INPUT")" "$CLEANUP_DIR/"
  SCAN_DIR="$CLEANUP_DIR"
else
  SCAN_DIR="$INPUT"
fi
trap '[ -n "$CLEANUP_DIR" ] && rm -rf "$CLEANUP_DIR"' EXIT

BAG_COUNT=$(find "$SCAN_DIR" -maxdepth 1 -name '*.rsclbag' | wc -l)
if [ "$BAG_COUNT" -eq 0 ]; then
  echo "目录里没有 *.rsclbag: $SCAN_DIR" >&2
  exit 1
fi

# 只 source ROS，绝不能 source env.bash
# Noetic 的 setup 脚本里可能引用未绑定变量，source 时临时关掉 set -u。
set +u
source /opt/ros/noetic/setup.bash
set -u
export LD_LIBRARY_PATH="${MSGS_LIB}:${LD_LIBRARY_PATH:-}"

# 没有 roscore 就拉一个
if ! rostopic list >/dev/null 2>&1; then
  echo "[rscl2ros] 启动 roscore ..."
  nohup roscore >/tmp/rscl2ros_roscore.log 2>&1 &
  for _ in $(seq 1 20); do
    sleep 1
    rostopic list >/dev/null 2>&1 && break
  done
  if ! rostopic list >/dev/null 2>&1; then
    echo "roscore 启动失败，见 /tmp/rscl2ros_roscore.log" >&2
    exit 1
  fi
fi

mkdir -p "$OUT_DIR"
echo "[rscl2ros] 输入: $SCAN_DIR ($BAG_COUNT 个包)"
echo "[rscl2ros] 输出: $OUT_DIR"

cd "$TOOL_DIR/bin" || exit 1
./msg_transform -b -i "$SCAN_DIR" -o "$OUT_DIR" 2>&1 | grep -v '/tmp/logs'

echo
echo "[rscl2ros] 完成，结果:"
ls -lh "$OUT_DIR"/*.bag 2>/dev/null || echo "  （没有生成 .bag，请检查上面的报错）"
