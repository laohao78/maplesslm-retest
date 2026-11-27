#!/usr/bin/env bash
# 分片并行扫点序：把一个包按时间切成 N 段，每段并行 echo+解析，合并去重后出汇总。
# 这是分片引擎；日常入口是 check_centerline.sh（默认就走 4 段分片）。
#
# 用法：
#   bash scripts/retest/check_centerline_shard.sh <包> [段数] [输出csv]
#   段数默认 4；csv 省略时写到 <包目录>/maplesslm_run_logs/centerline_<包名>.csv
#
# 为什么快：rscl_channel echo 每帧要睡 ~70 ms 来按时间轴节流，整包只能干等；
# 切成 N 段后 N 个进程各睡各的，等待时间叠起来。实测单帧成本不变，墙钟约降到 1/N。
#
# 两个已知的坑（脚本已处理）：
#   1. rsclbag filter 的 output 参数不带 .rsclbag，工具自己会加；同时它的退出码
#      可能是 1 但产物有效，所以不能和后续命令用 && 串。
#   2. filter 会丢包尾约 3 s，所以段间留 OVERLAP_S（默认 4 s）重叠，合并时按
#      (t_ns, lane_id) 去重；包最后一段的尾部仍然可能缺几秒。
#
# 环境变量：OVERLAP_S 段间重叠秒数；KEEP_SHARDS=1 保留中间分片包。
set -uo pipefail

BAG="${1:-}"
N="${2:-4}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=retest_env.sh
source "$SCRIPT_DIR/retest_env.sh"
OVERLAP_NS=$(( ${OVERLAP_S:-4} * 1000000000 ))

if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到包: ${BAG:-（未指定）}"
  echo "用法: bash $0 <包> [段数] [输出csv]"
  exit 1
fi
BAG="$(cd "$(dirname "$BAG")" && pwd)/$(basename "$BAG")"
OUT="${3:-$(dirname "$BAG")/maplesslm_run_logs/centerline_$(basename "$BAG" .rsclbag).csv}"
mkdir -p "$(dirname "$OUT")"
case "$N" in ''|*[!0-9]*) echo "ERROR: 段数要是数字"; exit 1;; esac
[ "$N" -lt 1 ] && N=1
[ "$N" -gt 8 ] && N=8

set +u
# shellcheck disable=SC1091
source "$SENSEAUTO_ACTIVE_ROOT/senseauto-config/launcher_resource/env/env.bash"
export LOG_level=warn
export LOG_tostderr=1
set -u

INFO="$(rsclbag info "$BAG" 2>/dev/null)"
B0=$(grep -oP 'BeginTime\(ns\):\s*\K[0-9]+' <<<"$INFO" | head -1)
E0=$(grep -oP 'EndTime\(ns\):\s*\K[0-9]+' <<<"$INFO" | head -1)
if [ -z "$B0" ] || [ -z "$E0" ]; then
  echo "ERROR: 读不到包的起止时间"; exit 1
fi
DUR=$((E0 - B0))
STEP=$((DUR / N))

# 1 段没有意义：filter 反而会丢包尾约 3 s，直接走整包。
if [ "$N" -eq 1 ]; then
  echo "  1 段 = 整包，直接扫（绕过 filter，避免包尾截断）"
  T0=$SECONDS
  rscl_channel echo -b "$BAG" /maplesslm/scene_navi_map 2>/dev/null \
    | python3 -I "$SCRIPT_DIR/check_centerline_order.py" > "$OUT"
  echo "  总耗时 $((SECONDS - T0)) s，明细写入 $OUT"
  python3 -I "$SCRIPT_DIR/summarize_centerline.py" "$OUT"
  exit 0
fi

WORK="$(mktemp -d "$(dirname "$BAG")/.shard_XXXXXX")"
echo "分片扫描: $BAG"
echo "  $N 段，每段约 $((STEP / 1000000000)) s，重叠 $((OVERLAP_NS / 1000000000)) s，临时目录 $WORK"

T0=$SECONDS
PIDS=()
for k in $(seq 0 $((N - 1))); do
  S=$((B0 + k * STEP - (k > 0 ? OVERLAP_NS : 0)))
  E=$((B0 + (k + 1) * STEP + (k < N - 1 ? OVERLAP_NS : 0)))
  [ "$S" -lt "$B0" ] && S=$B0
  [ "$E" -gt "$E0" ] && E=$E0
  # output 不带 .rsclbag；rc 可能非 0 但产物有效，所以单独跑再判断文件。
  rsclbag filter "$WORK/sh$k" -i "$BAG" --out_compress lz4 \
    --begin_time_ns "$S" --end_time_ns "$E" >"$WORK/filter$k.log" 2>&1 &
  PIDS+=($!)
done
for p in "${PIDS[@]}"; do wait "$p"; done
T1=$SECONDS
echo "  切分完成 $((T1 - T0)) s"

PIDS=()
for k in $(seq 0 $((N - 1))); do
  SH="$WORK/sh$k.rsclbag"
  if [ ! -f "$SH" ]; then
    echo "  [!] 段 $k 没有产物，跳过" >&2
    : >"$WORK/csv$k.csv"
    continue
  fi
  rscl_channel echo -b "$SH" /maplesslm/scene_navi_map 2>/dev/null \
    | python3 -I "$SCRIPT_DIR/check_centerline_order.py" >"$WORK/csv$k.csv" \
      2>"$WORK/frames$k.txt" &
  PIDS+=($!)
done
for p in "${PIDS[@]}"; do wait "$p"; done
T2=$SECONDS
echo "  并行扫描完成 $((T2 - T1)) s"

TOT=0
for k in $(seq 0 $((N - 1))); do
  n=$(grep -oP 'frames=\K[0-9]+' "$WORK/frames$k.txt" 2>/dev/null | head -1)
  printf "    段 %d: %s 帧\n" "$k" "${n:-0}"
  TOT=$((TOT + ${n:-0}))
done
echo "  合并前合计 $TOT 帧（含重叠区重复）"

# 合并：跳过表头，(t_ns, lane_id) 唯一。
{
  head -1 "$WORK/csv0.csv"
  for k in $(seq 0 $((N - 1))); do
    [ -s "$WORK/csv$k.csv" ] && tail -n +2 "$WORK/csv$k.csv"
  done | sort -t, -k1,2n -u
} >"$OUT"

echo "  总耗时 $((SECONDS - T0)) s，明细写入 $OUT"

# 分片的已知风险：包最后几秒没人兜。命中落在包尾时提示改用 --whole。
LAST=$(tail -n 1 "$OUT" | cut -d, -f1)
case "$LAST" in
  ''|*[!0-9]*) ;;
  *)
    if [ $((E0 - LAST)) -lt 3000000000 ]; then
      echo "  [!] 最后一条命中离包尾不到 3 s，分片可能丢尾；需要绝对完整时用 --whole 复核" >&2
    fi ;;
esac

if [ "${KEEP_SHARDS:-0}" != "1" ]; then
  rm -f "$WORK"/* 2>/dev/null
  rmdir "$WORK" 2>/dev/null
fi

python3 -I "$SCRIPT_DIR/summarize_centerline.py" "$OUT"
