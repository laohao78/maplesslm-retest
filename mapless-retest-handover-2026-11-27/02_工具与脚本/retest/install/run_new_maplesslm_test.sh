#!/usr/bin/env bash
# 用更新后的 senseauto-maplesslm 跑一遍 bag 冒烟测试
# 用法：bash scripts/retest/install/run_new_maplesslm_test.sh <bag> [秒数]
#       bag 留空或省略时，取 ~/下载 下最新的 .rsclbag
set -uo pipefail

# shellcheck source=../retest_env.sh
source "$(cd "$(dirname "$0")" && pwd)/../retest_env.sh"

BAG="${1:-}"
if [ -z "$BAG" ]; then
  BAG="$(ls -t "$MAPLESS_DL_DIR"/*.rsclbag 2>/dev/null | head -1 || true)"
fi
if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到 bag"
  echo "  给定: ${1:-（未指定）}"
  echo "  $MAPLESS_DL_DIR 下可用的包："
  ls -1t "$MAPLESS_DL_DIR"/*.rsclbag 2>/dev/null | head -10 | sed 's/^/    /' || echo "    （没有）"
  exit 1
fi
echo "使用 bag: $BAG"

# sudo 安装模块后 /tmp/logs 可能变回 root:root，此时日志写不进去（刷 fd_ == nullptr），不影响功能
if [ ! -w /tmp/logs ]; then
  echo "WARN: /tmp/logs 不可写，运行中会刷 'fd_ == nullptr'，不影响结果。修法：sudo chmod 777 /tmp/logs"
fi
RUN_SEC="${2:-0}"
BAG_DIR="$(dirname "$BAG")"
LOG_DIR="${BAG_DIR}/maplesslm_run_logs"
DAG="$MAPLESS_ACTIVE_LINK/dag/rscl_maplesslm_nop_sdmap.dag"

mkdir -p "$LOG_DIR"

export LOG_level=warning
export LOG_tostderr=1

export launcher_rec_pause=false
export launcher_sensor_scheme=GAC_A02
export launcher_routing_case=lg-limit1
export launcher_enable_u_turn=true
export launcher_rec_start=0
export launcher_online=False
export launcher_mode=mdc/offline_st_maplesslm_nop_sdmap
export launcher_data_path="$BAG_DIR"
# 车辆号可用 VEHICLE_ID 覆盖。A02-006 需要在 vehicle_list.yaml 里有映射（见 add_a02006_scheme.sh）。
VEHICLE_ID="${VEHICLE_ID:-A02-006}"
export launcher_vehicle_id="$VEHICLE_ID"
export launcher_place=SH-LG
export launcher_cache_vehicle_id="$VEHICLE_ID"
export launcher_camera_status=mdc_offline
export launcher_data_machine=master
export launcher_replay=True
export launcher_rectify_mode="raw_ldc_resize"
export launcher_config_folder="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config"
export launcher_senseauto_vehicle_config_dir="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config"
export launcher_use_ehr_map=true
export launcher_use_hd_map=false

# 先 source 环境，再把 pangolin 放到最前面（env.bash 可能重写 LD_LIBRARY_PATH）
set +eu
source "$SENSEAUTO_ACTIVE_ROOT/senseauto-config/launcher_resource/env/env.bash"
set -eu
export LD_LIBRARY_PATH="${PANGOLIN_LIB}:${LD_LIBRARY_PATH}"

echo "BAG=$BAG"
echo "DAG=$DAG"
echo "vehicle_id=$launcher_vehicle_id  sensor_scheme=$launcher_sensor_scheme"
echo "LOG_DIR=$LOG_DIR"
echo

cleanup() {
  if [ -n "${RSCLBAG_PID:-}" ]; then
    kill "$RSCLBAG_PID" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

# 不播放包里已有的定位/建图结果，强制新版本自己算
rsclbag play "$BAG" \
  --excluded /localization/odomstate_info /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online \
  --relative_start_sec 0 \
  >"$LOG_DIR/rsclbag.log" 2>&1 &
RSCLBAG_PID=$!

sleep 2

if [ "$RUN_SEC" -gt 0 ]; then
  timeout "$RUN_SEC" mainboard -d "$DAG" -p maplesslm_wrapper 2>&1 | tee "$LOG_DIR/mainboard.log"
else
  mainboard -d "$DAG" -p maplesslm_wrapper 2>&1 | tee "$LOG_DIR/mainboard.log"
fi
