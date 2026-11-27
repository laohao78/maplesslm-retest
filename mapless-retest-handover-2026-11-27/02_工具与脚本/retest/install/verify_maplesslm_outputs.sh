#!/usr/bin/env bash
# 启动 maplesslm，同时录制输出话题，跑完统计条数
# 用法：bash verify_maplesslm_outputs.sh <bag> [录制秒数]
set -uo pipefail

# shellcheck source=../retest_env.sh
source "$(cd "$(dirname "$0")" && pwd)/../retest_env.sh"

BAG="${1:-}"
if [ -z "$BAG" ]; then
  BAG="$(ls -t "$MAPLESS_DL_DIR"/*.rsclbag 2>/dev/null | head -1 || true)"
fi
if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到 bag（给定：${1:-未指定}）"
  exit 1
fi

BAG_DIR="$(dirname "$BAG")"
LOG_DIR="${BAG_DIR}/maplesslm_run_logs"
# 输出包按当前模块版本命名，避免覆盖历史基线（如 1029 版的 maplesslm_out_check）
VER="$(basename "$(readlink -f "$MAPLESS_ACTIVE_LINK")" 2>/dev/null)"
OUT_BAG="${OUT_BAG:-$MAPLESS_DL_DIR/maplesslm_out_${VER%%+*}}"
DAG="$MAPLESS_ACTIVE_LINK/dag/rscl_maplesslm_nop_sdmap.dag"
REC_SEC="${2:-50}"

rm -rf "$OUT_BAG" "$OUT_BAG".* 2>/dev/null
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
export launcher_vehicle_id=A02-612
export launcher_cache_vehicle_id=A02-612
export launcher_place=SH-LG
export launcher_camera_status=mdc_offline
export launcher_data_machine=master
export launcher_replay=True
export launcher_rectify_mode="raw_ldc_resize"
export launcher_config_folder="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config"
export launcher_senseauto_vehicle_config_dir="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config"
export launcher_use_ehr_map=true
export launcher_use_hd_map=false

set +eu
source "$SENSEAUTO_ACTIVE_ROOT/senseauto-config/launcher_resource/env/env.bash"
set -eu
export LD_LIBRARY_PATH="${PANGOLIN_LIB}:${LD_LIBRARY_PATH}"

cleanup() {
  [ -n "${MB_PID:-}" ] && kill -9 "$MB_PID" >/dev/null 2>&1
  [ -n "${REC_PID:-}" ] && kill -9 "$REC_PID" >/dev/null 2>&1
  [ -n "${PLAY_PID:-}" ] && kill -9 "$PLAY_PID" >/dev/null 2>&1
}
trap cleanup EXIT

echo "[1/4] play bag..."
rsclbag play "$BAG" \
  --excluded /localization/odomstate_info /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online \
  --relative_start_sec 0 >"$LOG_DIR/rsclbag.log" 2>&1 &
PLAY_PID=$!

sleep 2

echo "[2/4] start maplesslm..."
mainboard -d "$DAG" -p maplesslm_wrapper >"$LOG_DIR/mainboard.log" 2>&1 &
MB_PID=$!

echo "[3/4] warm up 12s, then record ${REC_SEC}s..."
sleep 12
rsclbag record -o "$OUT_BAG" \
  --included /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online /localization/odomstate_info \
  >"$LOG_DIR/record.log" 2>&1 &
REC_PID=$!

sleep "$REC_SEC"

# 收尾：显式停掉录制/回放/模块，不依赖 trap（脚本中途异常退出时 trap 不总跑）
kill -INT "${REC_PID:-0}" >/dev/null 2>&1 || true
wait "${REC_PID:-0}" 2>/dev/null || true
sleep 1
kill -9 "${PLAY_PID:-0}" "${MB_PID:-0}" >/dev/null 2>&1 || true
sleep 1

echo "[4/4] recorded bag:"
ls -la "${OUT_BAG}"* 2>/dev/null
echo
REC_FILE="$(ls "${OUT_BAG}".*.rsclbag 2>/dev/null | head -1)"
if [ -z "$REC_FILE" ]; then
  echo "没有封口的 bag 文件"
  exit 2
fi
rsclbag info "$REC_FILE" 2>&1 | grep -vE "rsclbag_00|fd_ ==" \
  | grep -E 'BagPath|BeginTime|EndTime|Duration|DroppedCount|NumberOfChannel|Messages Per Channel|^ - /'

# 走到这里说明录制与统计都成功了；上面的 pipeline 会因 SIGPIPE/pipefail 返回非 0，不代表失败
exit 0
