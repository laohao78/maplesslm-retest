#!/usr/bin/env bash
# 用新版 maplesslm 重算一个包，产出“同输入、新输出”的 -fix 包。
#
#   原包：传感器输入 + 旧版输出（含 /maplesslm/scene_navi_map、/localization/odomstate_info）
#   fix：同一份传感器输入 + 新版全部输出，其余通道原样，时间轴沿用原包
#
# 用法：
#   bash make_fix_bag.sh <原包> [输出包] [回放秒数]
#   输出包省略时 → 原包同目录下 <原包名去掉 .rsclbag>-fix.rsclbag
#   回放秒数省略时 → 整个包放完
#
# 关键点：
#   1) 回放时屏蔽包里旧的 mapless/odom，逼模块自己算
#   2) 模块先起、再放包，让它在 t=0 就是热的（否则开头十几秒没输出）
#   3) record 用 --use_header_time，模块输出沿用原包的仿真时间，不用事后平移
set -uo pipefail

BAG="${1:-}"
OUT="${2:-}"
RUN_SEC="${3:-0}"

if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到原包: ${BAG:-（未指定）}"
  echo "用法: bash $0 <原包> [输出包] [回放秒数]"
  exit 1
fi
if [ -z "$OUT" ]; then
  OUT="$(dirname "$BAG")/$(basename "$BAG" .rsclbag)-fix"
fi

BAG_DIR="$(dirname "$BAG")"
LOG_DIR="$BAG_DIR/maplesslm_run_logs"
DAG="/opt/senseauto_active/senseauto-maplesslm/dag/rscl_maplesslm_nop_sdmap.dag"
PANGOLIN_LIB="/home/dfyx/th_workspace/.build/pangolin-install/lib"
mkdir -p "$LOG_DIR"

# 车参兜底用 default（GAC_A02，GNSS→车体带 ~90° 旋转），和大多数车一致。
# 不要兜底成 A02-006：它是单位阵，只适合 A02-006 自己，套到别的车上输出会整体偏 90°。
DEFAULT_VID=default
VID="${VEHICLE_ID:-$DEFAULT_VID}"

# 车辆标定选错会让 naviTopo 整体偏航（S31A 包套 A02-006 的单位阵会差 ~90°，输出跑飞）。
# 本机没有 S31A 车参，先用底盘话题提示，避免又默默跑出一份错输出。
# 注意用 grep -c 读完输出，grep -q 提前关管道会让 rsclbag 卡死。
if [ -z "${VEHICLE_ID:-}" ] && \
   [ "$(rsclbag info "$BAG" 2>/dev/null | grep -c '/driver/chassis_info_s31a')" -gt 0 ]; then
  echo "ERROR: 这个包是 S31A 平台（/driver/chassis_info_s31a），本机没有 S31A 车参。"
  echo "       默认 $DEFAULT_VID 只是近似，请显式指定并确认："
  echo "       例: VEHICLE_ID=epai8-001 bash $0 $BAG"
  exit 1
fi

# 包名里的 00<车号> 往往就是这台车的车号（00421-car001... → A02-421）。
# 车参目录里已有这套配置却用了别的（A02-006 是单位阵、其余多数带 90° 旋转），
# 输出会整体偏 90°：位置差几十米、curLaneId 大面积为 0，看着像“新版本坏了”。
# 与其事后查半天，不如开跑前就拦下来。
CAR_NO="$(basename "$BAG" | sed -n 's/^00\([0-9]\+\)-car.*/\1/p')"
VCFG=/opt/senseauto_active/senseauto-vehicle-config/vehicle
if [ -n "$CAR_NO" ] && [ -d "$VCFG/A02-$CAR_NO" ] && [ "$VID" != "A02-$CAR_NO" ]; then
  echo "ERROR: 包号暗示这台车是 A02-$CAR_NO（$VCFG/A02-$CAR_NO 存在），"
  echo "       但当前 VEHICLE_ID=$VID。选错会让自车整体偏 90°。"
  echo "       确认是这辆车就: VEHICLE_ID=A02-$CAR_NO bash $0 $BAG"
  echo "       不是就显式指定正确的 VEHICLE_ID。"
  exit 1
fi

# 打印选中的车参里 GNSS 外参是"单位阵"还是"90° 旋转"，方便一眼核对
GNSS_CFG="$VCFG/$VID/gnss/gnss-to-car_center-extrinsic.json"
if [ -f "$GNSS_CFG" ]; then
  python3 -I - "$GNSS_CFG" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
m = d["gnss-to-car_center-extrinsic"]["param"]["sensor_calib"]["data"]
print("车参 GNSS 外参: %s (z=%.3f m)" %
      ("90° 旋转" if abs(m[0][1]) > 0.5 else "单位阵", m[2][3]))
PY
fi

rm -f "${OUT}"* 2>/dev/null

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
VEHICLE_ID="$VID"
export launcher_vehicle_id="$VEHICLE_ID"
export launcher_place=SH-LG
export launcher_cache_vehicle_id="$VEHICLE_ID"
export launcher_camera_status=mdc_offline
export launcher_data_machine=master
export launcher_replay=True
export launcher_rectify_mode="raw_ldc_resize"
export launcher_config_folder=/opt/senseauto_active/senseauto-vehicle-config
export launcher_senseauto_vehicle_config_dir=/opt/senseauto_active/senseauto-vehicle-config
export launcher_use_ehr_map=true
export launcher_use_hd_map=false

set +u
source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash
set -u
export LD_LIBRARY_PATH="${PANGOLIN_LIB}:${LD_LIBRARY_PATH}"

cleanup() {
  for p in "${REC_PID:-}" "${PLAY_PID:-}" "${MB_PID:-}"; do
    [ -n "$p" ] && kill -9 "$p" >/dev/null 2>&1 || true
  done
}
trap cleanup EXIT

echo "原包: $BAG"
echo "输出: $OUT"
echo

# 1. 先起模块（此时无数据，它会空转等待）
echo "[1/5] 启动模块..."
mainboard -d "$DAG" -p maplesslm_wrapper >"$LOG_DIR/fix_mainboard.log" 2>&1 &
MB_PID=$!
sleep 8

# 2. 开录（录所有被发布出来的通道）
#    用白名单而不是黑名单：只录原包里本来就有的通道，多一个都不录。
#    record --excluded 不支持通配符（只有 play 支持），黑名单挡不住框架内部通道；
#    而 /internal_time/sim_time 带的是墙钟时间，混进来会把整包的 EndTime 拉到今天。
#    相机编码通道是特例：它用的是 ad_gac/camera.capnp 的 CameraEncodedStruct，
#    这个结构体没有 header（只有 sendTimeHigh/Low），所以 --use_header_time 对它无效，
#    回放重录会拿到墙钟时间，把整包的 EndTime 拉到今天。
#    处理办法：录制时跳过它们，录完从原包按同一时间窗口原样取出来再合并。
HEADERLESS=(/sensor/camera/center_camera_fov120/encode
            /sensor/camera/center_camera_fov30/encode)

mapfile -t ALL_CH < <(rsclbag info "$BAG" 2>/dev/null | grep -vE "rsclbag_00|fd_ ==" \
  | awk '$1=="-" && $2 ~ /^\// {print $2}')
if [ "${#ALL_CH[@]}" -eq 0 ]; then
  echo "ERROR: 读不出原包的通道列表"
  exit 1
fi
REC_INCLUDE=()
CAM_PRESENT=()
for c in "${ALL_CH[@]}"; do
  skip=0
  for h in "${HEADERLESS[@]}"; do
    [ "$c" = "$h" ] && { skip=1; break; }
  done
  if [ "$skip" -eq 1 ]; then CAM_PRESENT+=("$c"); else REC_INCLUDE+=("$c"); fi
done

echo "[2/5] 开始录制（use_header_time，${#REC_INCLUDE[@]} 个通道；相机 ${#CAM_PRESENT[@]} 个走合并）..."
rsclbag record -o "${OUT}_raw" --use_header_time true --compress lz4 \
  --included "${REC_INCLUDE[@]}" >"$LOG_DIR/fix_record.log" 2>&1 &
REC_PID=$!
sleep 2

# 3. 回放原包，屏蔽旧输出
echo "[3/5] 回放原包（屏蔽旧 mapless/odom）..."
PLAY_ARGS=(--excluded /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online /localization/odomstate_info --relative_start_sec 0)
[ "$RUN_SEC" -gt 0 ] && PLAY_ARGS+=(--duration_sec "$RUN_SEC")
rsclbag play "$BAG" "${PLAY_ARGS[@]}" >"$LOG_DIR/fix_play.log" 2>&1 &
PLAY_PID=$!

# 4. 等回放结束
if [ "$RUN_SEC" -gt 0 ]; then
  WAIT_SEC="$RUN_SEC"
else
  WAIT_SEC="$(rsclbag info "$BAG" 2>/dev/null | grep -oP 'Duration\(sec\):\s*\K[0-9.]+' | head -1)"
  WAIT_SEC="${WAIT_SEC:-120}"
fi
echo "[4/5] 回放中，预计 ${WAIT_SEC} 秒..."
# 等回放进程真正退出（含启动延迟），而不是睡固定时长；
# 否则会提前停录，尾几秒数据全丢（相机丢帧即由此来）。超时 60 s 兜底。
for _ in $(seq 1 $(( ${WAIT_SEC%.*} + 60 ))); do
  kill -0 "$PLAY_PID" 2>/dev/null || break
  sleep 1
done
sleep 5

# 5. 收尾
echo "[5/5] 收尾..."
kill -INT "$REC_PID" >/dev/null 2>&1 || true
sleep 3
kill -9 "$REC_PID" "$PLAY_PID" "$MB_PID" >/dev/null 2>&1 || true
wait 2>/dev/null || true
sleep 1

RAW_FILE="$(ls "${OUT}_raw".*.rsclbag 2>/dev/null | head -1)"
if [ -z "$RAW_FILE" ]; then
  echo "ERROR: 没有产出录制包"
  exit 2
fi

# 把无 header 的相机通道从原包取出来，再合进录制包。
FIX_FILE="${OUT}.rsclbag"
if [ "${#CAM_PRESENT[@]}" -gt 0 ]; then
  CAM_FILTER_ARGS=()
  if [ "$RUN_SEC" -gt 0 ]; then
    echo "合并相机通道（从原包原样取，前后各给 5 s 余量）..."
    B_NS="$(rsclbag info "$RAW_FILE" 2>/dev/null | grep -oP 'BeginTime\(ns\):\s*\K[0-9]+' | head -1)"
    E_NS="$(rsclbag info "$RAW_FILE" 2>/dev/null | grep -oP 'EndTime\(ns\):\s*\K[0-9]+' | head -1)"
    B_NS=$((B_NS - 5000000000))
    E_NS=$((E_NS + 5000000000))
    CAM_FILTER_ARGS=(--begin_time_ns "$B_NS" --end_time_ns "$E_NS")
  else
    # 全量回放直接取全部相机帧。即使前后放宽 5 s，时间窗过滤仍会裁掉开头数十帧。
    echo "合并相机通道（全量回放，从原包取全部相机帧）..."
  fi
  rm -f "${OUT}_cam"*
  rsclbag filter -i "$BAG" --included "${CAM_PRESENT[@]}" --out_compress lz4 \
    "${CAM_FILTER_ARGS[@]}" "${OUT}_cam" \
    >"$LOG_DIR/fix_filter_cam.log" 2>&1
  rm -f "$FIX_FILE"
  rsclbag filter -i "$RAW_FILE" -i "${OUT}_cam.rsclbag" --out_compress lz4 "${OUT%.rsclbag}" \
    >"$LOG_DIR/fix_filter_merge.log" 2>&1
  rm -f "${OUT}_cam"* "$RAW_FILE"
else
  mv "$RAW_FILE" "$FIX_FILE"
fi

if [ ! -f "$FIX_FILE" ]; then
  echo "ERROR: 没有产出 fix 包"
  exit 2
fi

echo
echo "=== fix 包 ==="
rsclbag info "$FIX_FILE" 2>&1 | grep -vE "rsclbag_00|fd_ ==" \
  | grep -E "BagPath|BeginTime|EndTime|Duration|DroppedCount|NumberOfChannel"
echo
echo "=== 与原包逐通道对比 ==="
python3 -I "$(dirname "$0")/compare_bag_channels.py" "$BAG" "$FIX_FILE"
CMP_RC=$?

# 输出频率：rsclbag info --detail 里每个通道自带 Msg Hz / Overall Hz，直接读，不用另算。
# Msg Hz = 通道首尾消息之间；Overall Hz = 除以整包时长（新版起步晚几秒，这个会略低）。
echo
echo "=== 输出话题频率（原包 vs fix） ==="
rsclbag info --detail "$BAG"      2>/dev/null | grep -vE "fd_ ==|rsclbag_00" >"$LOG_DIR/hz_orig.txt"
rsclbag info --detail "$FIX_FILE" 2>/dev/null | grep -vE "fd_ ==|rsclbag_00" >"$LOG_DIR/hz_fix.txt"
hz_line() { # $1=info 文本 $2=通道
  awk -v c="$2" '
    $0 ~ ("- " c " +[0-9]+$") { n=$NF; hit=1; printf "条数=%-7s ", n; next }
    hit && /Msg Hz/     { v=$0; sub(/.*\[ /,"",v); sub(/ \].*/,"",v); printf "Msg=%-8s ", v; next }
    hit && /Overall Hz/ { v=$0; sub(/.*\[ /,"",v); sub(/ \].*/,"",v); printf "Overall=%s", v; hit=0 }
  ' "$1"
}
for ch in /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online /localization/odomstate_info; do
  o="$(hz_line "$LOG_DIR/hz_orig.txt" "$ch")"
  n="$(hz_line "$LOG_DIR/hz_fix.txt" "$ch")"
  printf "%-34s 原包 %s\n" "$ch" "${o:-（无此通道）}"
  printf "%-34s fix  %s\n" "$ch" "${n:-（无此通道）}"
done
rm -f "$LOG_DIR/hz_orig.txt" "$LOG_DIR/hz_fix.txt"

exit "$CMP_RC"
