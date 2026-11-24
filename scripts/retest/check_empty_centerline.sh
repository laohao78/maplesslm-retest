#!/usr/bin/env bash
# 扫一个（或一批）包，找「车道存在但 centerPoints 为空」的帧，并合并成事件。
#
# 用法：
#   bash scripts/retest/check_empty_centerline.sh <包> [--whole | --shards N] [--events tsv]
#   bash scripts/retest/check_empty_centerline.sh --batch <目录> [--shards N]
#
#   事件 tsv 省略时写到 <包目录>/maplesslm_run_logs/empty_centerline_<包名>.tsv
#
# 判据（结论级）：lane 在 roadStructure.lanes 里，但 centerPoints 长度 == 0，
# 且连续（间隔 ≤ GAP_NS，默认 0.5 s）≥ MIN_FRAMES 帧（默认 3）。
# 其余退化形态（1–2 点的短桩、边界线空、整帧 lanes=0）不算命中，需要时另行统计。
#
# 原包和 -fix 包各扫一遍就是 A/B：新版修好了 → 事件数/最长时长应明显下降或归零。
#
# 默认按时间切 4 段并行（同 check_centerline.sh），--whole 走整包用于核对。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=retest_env.sh
source "$SCRIPT_DIR/retest_env.sh"

BAG=""
BATCH_DIR=""
OUT=""
MODE=shard
N=4
while [ $# -gt 0 ]; do
  case "$1" in
    --whole) MODE=whole; shift ;;
    --shards)
      if [ $# -lt 2 ]; then echo "ERROR: --shards 后面要跟段数"; exit 1; fi
      N="$2"; MODE=shard; shift 2 ;;
    --events)
      if [ $# -lt 2 ]; then echo "ERROR: --events 后面要跟 tsv 路径"; exit 1; fi
      OUT="$2"; shift 2 ;;
    --batch)
      if [ $# -lt 2 ]; then echo "ERROR: --batch 后面要跟目录"; exit 1; fi
      BATCH_DIR="$2"; shift 2 ;;
    -h|--help) sed -n '2,18p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *) if [ -z "$BAG" ]; then BAG="$1"; else echo "ERROR: 多余的参数: $1"; exit 1; fi; shift ;;
  esac
done

case "$N" in ''|*[!0-9]*) echo "ERROR: 段数要是数字"; exit 1;; esac
[ "$N" -lt 1 ] && N=1
[ "$N" -gt 8 ] && N=8
export GAP_NS="${GAP_NS:-500000000}"
export MIN_FRAMES="${MIN_FRAMES:-3}"

scan_one() {  # $1=bag  $2=events tsv；最后一行输出 STATS
  local bag="$1" out="$2"
  local info b0 e0 dur step work hits total k s e n
  local -a pids
  info="$(rsclbag info "$bag" 2>/dev/null)"
  b0=$(grep -oP 'BeginTime\(ns\):\s*\K[0-9]+' <<<"$info" | head -1)
  e0=$(grep -oP 'EndTime\(ns\):\s*\K[0-9]+' <<<"$info" | head -1)
  if [ -z "$b0" ] || [ -z "$e0" ]; then
    echo "ERROR: 读不到包的起止时间: $bag" >&2
    return 1
  fi
  export B0_NS="$b0"
  dur=$((e0 - b0))
  mkdir -p "$(dirname "$out")"
  hits="$(mktemp "$(dirname "$bag")/.ec_hits_XXXXXX")"
  total=0

  if [ "$MODE" = whole ] || [ "$N" -le 1 ]; then
    rscl_channel echo -b "$bag" /maplesslm/scene_navi_map 2>/dev/null \
      | grep -v '^write /tmp/logs' \
      | python3 -I "$SCRIPT_DIR/check_empty_centerline.py" >"$hits" 2>"$hits.err"
    total=$(grep -oP 'frames=\K[0-9]+' "$hits.err" | head -1)
    rm -f "$hits.err"
    echo "  整包扫描 ${total:-?} 帧"
  else
    local overlap_ns=$(( ${OVERLAP_S:-4} * 1000000000 ))
    work="$(mktemp -d "$(dirname "$bag")/.ec_XXXXXX")"
    step=$((dur / N))
    pids=()
    for k in $(seq 0 $((N - 1))); do
      s=$((b0 + k * step - (k > 0 ? overlap_ns : 0)))
      e=$((b0 + (k + 1) * step + (k < N - 1 ? overlap_ns : 0)))
      [ "$s" -lt "$b0" ] && s=$b0
      [ "$e" -gt "$e0" ] && e=$e0
      rsclbag filter "$work/sh$k" -i "$bag" --out_compress lz4 \
        --begin_time_ns "$s" --end_time_ns "$e" >"$work/filter$k.log" 2>&1 &
      pids+=($!)
    done
    for p in "${pids[@]}"; do wait "$p"; done
    pids=()
    for k in $(seq 0 $((N - 1))); do
      if [ ! -f "$work/sh$k.rsclbag" ]; then : >"$work/hits$k.csv"; : >"$work/frames$k.txt"; continue; fi
      rscl_channel echo -b "$work/sh$k.rsclbag" /maplesslm/scene_navi_map 2>/dev/null \
        | grep -v '^write /tmp/logs' \
        | python3 -I "$SCRIPT_DIR/check_empty_centerline.py" >"$work/hits$k.csv" \
          2>"$work/frames$k.txt" &
      pids+=($!)
    done
    for p in "${pids[@]}"; do wait "$p"; done
    cat "$work"/hits*.csv >"$hits" 2>/dev/null || : >"$hits"
    for k in $(seq 0 $((N - 1))); do
      n=$(grep -oP 'frames=\K[0-9]+' "$work/frames$k.txt" 2>/dev/null | head -1)
      total=$((total + ${n:-0}))
    done
    echo "  ${N} 段并行扫描，合计 ${total} 帧（含重叠）"
    if [ "${KEEP_SHARDS:-0}" != "1" ]; then
      rm -f "$work"/* 2>/dev/null; rmdir "$work" 2>/dev/null
    fi
  fi

  sort -t, -k1,2n -u "$hits" >"$hits.sorted"
  FRAMES="$total" python3 -I "$SCRIPT_DIR/summarize_empty_centerline.py" "$hits.sorted" "$out"
  rm -f "$hits" "$hits.sorted"
}

if [ -n "$BATCH_DIR" ]; then
  [ -d "$BATCH_DIR" ] || { echo "ERROR: 目录不存在: $BATCH_DIR"; exit 1; }
  OUTDIR="$BATCH_DIR/maplesslm_run_logs/empty_centerline"
  mkdir -p "$OUTDIR"
  SUMMARY="$OUTDIR/summary.tsv"
  printf "bag\tframes\tevents\tlongest_s\tlane\n" >"$SUMMARY"
  for f in "$BATCH_DIR"/*.rsclbag; do
    [ -f "$f" ] || continue
    name="$(basename "$f" .rsclbag)"
    echo "[$(date +%H:%M:%S)] $name"
    ev="$OUTDIR/${name}.tsv"
    res="$(scan_one "$f" "$ev" 2>&1)"
    echo "$res" | grep -v '^  整包扫描\|^  [0-9]* 段并行'
    echo "$res" | awk -v n="$name" '/^STATS/{line=""; for(i=2;i<=NF;i++){split($i,a,"="); line=line (i>2?"\t":"") a[2]}; print n"\t"line}' \
      >>"$SUMMARY"
  done
  echo
  echo "批量汇总: $SUMMARY"
  column -t -s $'\t' "$SUMMARY" 2>/dev/null || cat "$SUMMARY"
  exit 0
fi

if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到包: ${BAG:-（未指定）}"
  echo "用法: bash $0 <包> [--whole | --shards N] [--events tsv]"
  echo "      bash $0 --batch <目录> [--shards N]"
  exit 1
fi
BAG="$(cd "$(dirname "$BAG")" && pwd)/$(basename "$BAG")"
OUT="${OUT:-$(dirname "$BAG")/maplesslm_run_logs/empty_centerline_$(basename "$BAG" .rsclbag).tsv}"
echo "maplesslm: $(bash "$SCRIPT_DIR/mapless_version.sh" --short)"
echo "扫描: $(basename "$BAG")"
scan_one "$BAG" "$OUT"
echo "事件表: $OUT"
