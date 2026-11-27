#!/usr/bin/env bash
# 用新版 maplesslm 重算一个包，产出“同输入、新输出”的 -fix 包。
#
#   原包：传感器输入 + 旧版输出（含 /maplesslm/scene_navi_map、/localization/odomstate_info）
#   fix：同一份传感器输入 + 新版全部输出，其余通道原样，时间轴沿用原包
#
# 用法：
#   bash make_fix_bag.sh <原包> [输出包] [回放秒数]
#   输出包写名字即可，不要带 .rsclbag（带了也会被去掉；脚本收尾自己补）
#   输出包省略时 → 原包同目录下 <原包名去掉 .rsclbag>-fix-<版本短号>.rsclbag
#     版本短号取日期+构建号，如 0.261118.1526+83d834b.dirty → 261118.1526；
#     换版本重跑同一包不会再互相覆盖，也不会把两版结果混在一起。
#   回放秒数省略时 → 整个包放完
#
# 关键点：
#   1) 回放时屏蔽包里旧的 mapless/odom，逼模块自己算
#   2) 模块先起、再放包，让它在 t=0 就是热的（否则开头十几秒没输出）
#   3) record 用 --use_header_time，模块输出沿用原包的仿真时间，不用事后平移
#
# 可选环境变量（省时间用）：
#   SKIP_CAMERA_MERGE=1  不合并两个相机编码通道，省 ~30 s（fix 包少这两个通道）
#   SKIP_COMPARE=1       跳过逐通道对比和频率统计，省 ~25 s
#   PLAY_RATE=x           回放倍速。实测 1.5/2 倍都会让模块掉输出（odom 到 62~94 Hz、
#                        mapless 少 12%~40%），**只能用于冒烟，不要用于正式复测**
#   STAGE_DIR=            置空关闭根盘暂存（默认先写 /tmp 再移回目标目录）
#   CAM_CACHE_DIR=        相机流缓存目录（默认 /tmp/maplesslm_cam_cache，置空关闭）
#   ALLOW_OLD_VERSION=1   当前版本不是 ~/下载 里最新的安装包时仍然继续（默认直接停止）
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=retest_env.sh
source "$SCRIPT_DIR/retest_env.sh"

BAG="${1:-}"
OUT="${2:-}"
RUN_SEC="${3:-0}"
# 回放倍速。模块按仿真时间处理，回放快于实时时输出时间轴不变，只是给它算的墙钟时间变少。
# 1.5~2 倍通常没问题，超过 2 倍要看当时的 CPU 负载（mapless 算不过来会丢帧）。
PLAY_RATE="${PLAY_RATE:-1}"

if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到原包: ${BAG:-（未指定）}"
  echo "用法: bash $0 <原包> [输出包] [回放秒数]"
  exit 1
fi
BAG_DIR="$(dirname "$BAG")"
LOG_DIR="${MAPLESS_LOG_DIR:-$BAG_DIR/maplesslm_run_logs}"
DAG="$MAPLESS_ACTIVE_LINK/dag/rscl_maplesslm_nop_sdmap.dag"
mkdir -p "$LOG_DIR"
T0=$SECONDS
STARTED_AT="$(date -Iseconds)"

# ── 版本闸门 ───────────────────────────────────────────────────
# 复测最容易犯的错：装的是旧版，却当成新版在跑。开跑前先对一次：
# 当前 active 版本必须等于 ~/下载 里最新的安装包（MAPLESS_DL_DIR 可改）。
# 版本对不上直接停，避免又产出一批旧版结果；确认要用旧版时加 ALLOW_OLD_VERSION=1。
VER_TOOL="$(dirname "$0")/mapless_version.sh"
MAPLESS_VER="$(bash "$VER_TOOL" --short)"
MAPLESS_DIR="$(readlink -f "$MAPLESS_ACTIVE_LINK" 2>/dev/null)"
VER_CHECK="$(bash "$VER_TOOL" --check 2>&1)"
VER_RC=$?
echo "$VER_CHECK"
if [ "$VER_RC" -eq 2 ]; then
  if [ "${ALLOW_OLD_VERSION:-0}" = "1" ]; then
    echo "警告: ALLOW_OLD_VERSION=1，用旧版 $MAPLESS_VER 继续。"
  else
    echo "ERROR: 当前装的不是最新的 mapless，已停止（避免又出一批旧版结果）。"
    echo "       安装新版: sudo bash scripts/retest/install/update_maplesslm.sh"
    echo "       确认要用旧版: ALLOW_OLD_VERSION=1 bash $0 ..."
    exit 3
  fi
fi

# 版本短号进包名：0.261118.1526+83d834b.dirty → 261118.1526
VER_TAG="${MAPLESS_VER#0.}"
VER_TAG="${VER_TAG%%+*}"
case "$VER_TAG" in ''|unknown) FIX_SUFFIX="-fix" ;; *) FIX_SUFFIX="-fix-$VER_TAG" ;; esac
# 显式给了输出名时去掉 .rsclbag：rsclbag filter 的 output 位不收扩展名，
# 收尾又统一补一次，不剥就会变成 xxx.rsclbag.rsclbag、最后找不到成品（2026-11-18 踩过）。
if [ -n "$OUT" ]; then
  OUT="${OUT%.rsclbag}"
fi
if [ -z "$OUT" ]; then
  OUT="$BAG_DIR/$(basename "$BAG" .rsclbag)$FIX_SUFFIX"
fi
CAM_CACHE_DIR="${CAM_CACHE_DIR-/tmp/maplesslm_cam_cache}"

# 录制/合成的中间文件一律先写在根盘（NVMe），成品最后再移回目标目录。
# 目标目录现在在 /mnt/data（sda，机械盘）：整场写 1.4 GB 包会让内核脏页回写
# 卡住写线程，同进程 100 Hz 的定位预测线程被拖死，odom 中途掉到 10~20 Hz
# （2026-11-11 实测：同一条命令、同一个 072 包，写 sda 是 57~75 Hz，写根盘是 100 Hz）。
# STAGE_DIR= 置空可关闭暂存（退回直写目标目录）。
STAGE_DIR="${STAGE_DIR-/tmp/maplesslm_stage}"
FINAL_OUT="$OUT"
STAGED=0
if [ -n "$STAGE_DIR" ] && \
   [ "$(df --output=source "$(dirname "$OUT")" 2>/dev/null | tail -1)" != "$(df --output=source /tmp 2>/dev/null | tail -1)" ]; then
  mkdir -p "$STAGE_DIR"
  WORK_DIR="$(mktemp -d "$STAGE_DIR/$(basename "$OUT").XXXXXX")"
  OUT="$WORK_DIR/$(basename "$OUT")"
  STAGED=1
fi
# 模块 stdout 单独写到根盘（NVMe）。包一般写在 /mnt/data（HDD），
# 日志和包同盘会让 recorder 和模块线程互相拖慢（见上面 LOG_level 的注释）。
MB_LOG_DIR="${MAINBOARD_LOG_DIR:-/tmp/maplesslm_run_logs}"
mkdir -p "$MB_LOG_DIR"
MB_LOG="$MB_LOG_DIR/fix_mainboard.log"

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
VCFG="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config/vehicle"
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

# 框架只认 warn / error，不认 warning（2026-11-11 实测：warning 会回退到 info，
# 整场刷 950 万行 / 1.4 GB 日志，和录制包抢同一块盘，odom 后半段掉到 ~20 Hz）。
# 现用 error：更安静，但 `cost over` 是 warn 级，调成 error 后日志里统计不到它
# （2026-11-20 实测对比：只影响日志内容，是否影响输出频率看当次复测结果）。
export LOG_level=error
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
export launcher_config_folder="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config"
export launcher_senseauto_vehicle_config_dir="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config"
export launcher_use_ehr_map=true
export launcher_use_hd_map=false

set +u
source "$SENSEAUTO_ACTIVE_ROOT/senseauto-config/launcher_resource/env/env.bash"
set -u
export LD_LIBRARY_PATH="${PANGOLIN_LIB}:${LD_LIBRARY_PATH}"

cleanup() {
  for p in "${REC_PID:-}" "${PLAY_PID:-}" "${MB_PID:-}"; do
    [ -n "$p" ] && kill -9 "$p" >/dev/null 2>&1 || true
  done
}
trap cleanup EXIT

echo "原包: $BAG"
echo "输出: ${FINAL_OUT}.rsclbag"
[ "$STAGED" = 1 ] && echo "临时目录: $WORK_DIR（根盘，跑完自动移回）"
echo

# 1. 先起模块（此时无数据，它会空转等待）
echo "[1/5] 启动模块..."
mainboard -d "$DAG" -p maplesslm_wrapper >"$MB_LOG" 2>&1 &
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
echo "[3/5] 回放原包（屏蔽旧 mapless/odom，倍速 $PLAY_RATE）..."
PLAY_ARGS=(--excluded /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online /localization/odomstate_info --relative_start_sec 0)
[ "$RUN_SEC" -gt 0 ] && PLAY_ARGS+=(--duration_sec "$RUN_SEC")
[ "$PLAY_RATE" != "1" ] && PLAY_ARGS+=(--play_rate "$PLAY_RATE")
rsclbag play "$BAG" "${PLAY_ARGS[@]}" >"$LOG_DIR/fix_play.log" 2>&1 &
PLAY_PID=$!

# 4. 等回放结束
if [ "$RUN_SEC" -gt 0 ]; then
  WAIT_SEC="$RUN_SEC"
else
  WAIT_SEC="$(rsclbag info "$BAG" 2>/dev/null | grep -oP 'Duration\(sec\):\s*\K[0-9.]+' | head -1)"
  WAIT_SEC="${WAIT_SEC:-120}"
fi
echo "[4/5] 回放中，预计壁钟 $(awk -v w="$WAIT_SEC" -v r="$PLAY_RATE" 'BEGIN{printf "%.0f", w/r}') 秒..."
# 等回放进程真正退出（含启动延迟），而不是睡固定时长；
# 否则会提前停录，尾几秒数据全丢（相机丢帧即由此来）。超时 60 s 兜底。
for _ in $(seq 1 $(( ${WAIT_SEC%.*} + 60 ))); do
  kill -0 "$PLAY_PID" 2>/dev/null || break
  sleep 1
done
sleep 5
echo "回放结束（累计 $((SECONDS-T0)) s）"

# 模块正常情况下要活到收尾才被 kill。回放还没结束时它就没了 = 崩了，
# 这种情况一定要把日志留下（默认日志在 /tmp，重启就没了）。
if kill -0 "$MB_PID" 2>/dev/null; then
  if [ "${KEEP_MAINBOARD_LOG:-0}" = "1" ]; then
    cp "$MB_LOG" "$LOG_DIR/fix_mainboard.log"
  fi
else
  # 每次崩溃单独留一份，避免连着跑多个包时互相覆盖。
  CRASH_LOG="$LOG_DIR/fix_mainboard_$(basename "$BAG" .rsclbag)_$(date +%Y%m%d_%H%M%S).log"
  echo "警告: 模块在回放结束前退出（疑似崩溃），日志已保存到 $CRASH_LOG"
  cp "$MB_LOG" "$CRASH_LOG"
  cp "$MB_LOG" "$LOG_DIR/fix_mainboard.log"
fi

# 5. 收尾
echo "[5/5] 收尾..."
kill -INT "$REC_PID" >/dev/null 2>&1 || true
# 录制包 1 GB 上下，封口（写完 buffer、写索引、.active → .rsclbag 改名）可能要十几秒。
# 以前固定 sleep 3 就 kill -9，偶尔会把封口打断，只剩 .active、没有成品
# （2026-11-11 的 00322 就踩到）。等进程自己退出，最多 30 s，再兜底 kill -9。
for _ in $(seq 1 30); do
  kill -0 "$REC_PID" 2>/dev/null || break
  sleep 1
done
kill -9 "$REC_PID" "$PLAY_PID" "$MB_PID" >/dev/null 2>&1 || true
wait 2>/dev/null || true
sleep 1

RAW_FILE="$(ls "${OUT}_raw".*.rsclbag 2>/dev/null | head -1)"
if [ -z "$RAW_FILE" ]; then
  ACT="$(ls "${OUT}_raw".*.rsclbag.active 2>/dev/null | head -1)"
  echo "ERROR: 没有产出录制包${ACT:+（残留未封口文件: $ACT）}"
  if [ -n "$ACT" ]; then
    echo "       recorder 封口被打断，通常是 /tmp/logs 写不进去（root:root）导致；"
    echo "       sudo chmod 777 /tmp/logs 后重跑即可。"
  fi
  exit 2
fi

# 把无 header 的相机通道从原包取出来，再合进录制包。
# 相机流只由原包决定、和模块版本无关，所以全量回放时按“原包路径+大小+mtime”缓存
# 抽出来的相机包，换版本重跑同一包时直接复用，省掉一次读 1.3 GB（约 15~20 s）。
# CAM_CACHE_DIR= 置空可关闭缓存。
FIX_FILE="${OUT}.rsclbag"
if [ "${#CAM_PRESENT[@]}" -gt 0 ] && [ "${SKIP_CAMERA_MERGE:-0}" != "1" ]; then
  CAM_SRC=""
  if [ "$RUN_SEC" -gt 0 ]; then
    echo "合并相机通道（从原包原样取，前后各给 5 s 余量）..."
    B_NS="$(rsclbag info "$RAW_FILE" 2>/dev/null | grep -oP 'BeginTime\(ns\):\s*\K[0-9]+' | head -1)"
    E_NS="$(rsclbag info "$RAW_FILE" 2>/dev/null | grep -oP 'EndTime\(ns\):\s*\K[0-9]+' | head -1)"
    B_NS=$((B_NS - 5000000000))
    E_NS=$((E_NS + 5000000000))
    rm -f "${OUT}_cam"*
    rsclbag filter -i "$BAG" --included "${CAM_PRESENT[@]}" --out_compress lz4 \
      --begin_time_ns "$B_NS" --end_time_ns "$E_NS" "${OUT}_cam" \
      >"$LOG_DIR/fix_filter_cam.log" 2>&1
    CAM_SRC="${OUT}_cam.rsclbag"
  else
    # 全量回放直接取全部相机帧。即使前后放宽 5 s，时间窗过滤仍会裁掉开头数十帧。
    CAM_CACHE=""
    if [ -n "$CAM_CACHE_DIR" ]; then
      CAM_KEY="$(basename "$BAG" .rsclbag).$(stat -c '%s-%Y' "$BAG" 2>/dev/null).cam.rsclbag"
      CAM_CACHE="$CAM_CACHE_DIR/$CAM_KEY"
    fi
    if [ -n "$CAM_CACHE" ] && [ -f "$CAM_CACHE" ]; then
      echo "复用相机缓存: $CAM_CACHE"
      CAM_SRC="$CAM_CACHE"
    else
      echo "合并相机通道（全量回放，从原包取全部相机帧）..."
      rm -f "${OUT}_cam"*
      rsclbag filter -i "$BAG" --included "${CAM_PRESENT[@]}" --out_compress lz4 \
        "${OUT}_cam" >"$LOG_DIR/fix_filter_cam.log" 2>&1
      if [ -n "$CAM_CACHE" ] && [ -f "${OUT}_cam.rsclbag" ] && \
         mkdir -p "$CAM_CACHE_DIR" && mv -f "${OUT}_cam.rsclbag" "$CAM_CACHE"; then
        CAM_SRC="$CAM_CACHE"
      else
        CAM_SRC="${OUT}_cam.rsclbag"
      fi
    fi
  fi
  rm -f "$FIX_FILE"
  rsclbag filter -i "$RAW_FILE" -i "$CAM_SRC" --out_compress lz4 "${OUT%.rsclbag}" \
    >"$LOG_DIR/fix_filter_merge.log" 2>&1
  rm -f "${OUT}_cam"* "$RAW_FILE"
else
  [ "${SKIP_CAMERA_MERGE:-0}" = "1" ] && echo "跳过相机合并（SKIP_CAMERA_MERGE=1），fix 包不含相机编码通道"
  mv "$RAW_FILE" "$FIX_FILE"
fi
echo "合成结束（累计 $((SECONDS-T0)) s）"

if [ ! -f "$FIX_FILE" ]; then
  echo "ERROR: 没有产出 fix 包"
  exit 2
fi

echo
echo "=== fix 包 ==="
rsclbag info "$FIX_FILE" 2>&1 | grep -vE "rsclbag_00|fd_ ==" \
  | grep -E "BagPath|BeginTime|EndTime|Duration|DroppedCount|NumberOfChannel"
CMP_RC=0
# SKIP_COMPARE=1 跳过逐通道对比和频率统计（要再读两遍包，约 20~40 s）；
# 平时批量复测可以只留生成包，最后统一校验，省掉每包一次。
if [ "${SKIP_COMPARE:-0}" != "1" ]; then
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
fi
echo "校验结束（累计 $((SECONDS-T0)) s）"

# 暂存模式下把成品移回目标目录（模块和录制都已退出，这一步不影响结果）。
if [ "$STAGED" = 1 ]; then
  echo
  echo "=== 移回目标目录 ==="
  if mv -f "$FIX_FILE" "${FINAL_OUT}.rsclbag"; then
    rmdir "$WORK_DIR" 2>/dev/null || echo "注意: 临时目录没清干净，剩余文件在 $WORK_DIR"
    echo "已生成: ${FINAL_OUT}.rsclbag"
  else
    echo "ERROR: 移回 $FINAL_OUT 失败，成品仍在: $FIX_FILE"
    exit 2
  fi
fi

# ── 版本戳 ─────────────────────────────────────────────────────
# 固定包旁边，扫描脚本和报告都以它为准，不靠记忆。
PROV="${FINAL_OUT}.rsclbag.provenance.txt"
{
  echo "version=$MAPLESS_VER"
  echo "version_tag=$VER_TAG"
  echo "active_dir=$MAPLESS_DIR"
  echo "input_bag=$BAG"
  echo "fix_bag=${FINAL_OUT}.rsclbag"
  echo "started=$STARTED_AT"
  echo "duration_s=$((SECONDS - T0))"
  echo "play_rate=$PLAY_RATE"
  echo "vehicle_id=$VID"
  echo "allow_old_version=${ALLOW_OLD_VERSION:-0}"
} >"$PROV"
echo "版本戳: $PROV"

exit "$CMP_RC"
