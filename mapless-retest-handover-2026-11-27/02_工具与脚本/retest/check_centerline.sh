#!/usr/bin/env bash
# 扫一个包的 mapless 输出，找出车道中心线（centerPoints）点序异常，并给汇总。
#
# 用法：
#   bash scripts/retest/check_centerline.sh <包> [输出csv] [--whole | --shards N]
#   csv 省略时写到 <包所在目录>/maplesslm_run_logs/centerline_<包名>.csv
#
# 默认按时间切 4 段并行（比整包快 1.4–1.7 倍，结果逐行一致）。
# --whole 走整包：用于核对，或包尾几秒需要绝对完整时（分片有约 3 s 尾部截断）。
#
# 原包和 -fix 包各扫一遍就能 A/B：新版如果修好了，hits 应该显著变少或为空。
#
# 版本意识：开跑打印当前 maplesslm，跑完在 CSV 旁写 <csv>.provenance.txt；
# 如果被扫的包是 make_fix_bag.sh 产出的，会从那边的版本戳里取出生版本记下来。
#
# 判据见 check_centerline_order.py；汇总见 summarize_centerline.py。
set -uo pipefail

BAG=""
OUT=""
MODE=shard
N=4
while [ $# -gt 0 ]; do
  case "$1" in
    --whole) MODE=whole; shift ;;
    --shards)
      if [ $# -lt 2 ]; then echo "ERROR: --shards 后面要跟段数"; exit 1; fi
      N="$2"; MODE=shard; shift 2 ;;
    -h|--help)
      sed -n '2,15p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *)
      if [ -z "$BAG" ]; then BAG="$1"
      elif [ -z "$OUT" ]; then OUT="$1"
      else echo "ERROR: 多余的参数: $1"; exit 1
      fi
      shift ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=retest_env.sh
source "$SCRIPT_DIR/retest_env.sh"
if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then
  echo "ERROR: 找不到包: ${BAG:-（未指定）}"
  echo "用法: bash $0 <包> [输出csv] [--whole | --shards N]"
  exit 1
fi
BAG="$(cd "$(dirname "$BAG")" && pwd)/$(basename "$BAG")"
case "$N" in ''|*[!0-9]*) echo "ERROR: 段数要是数字"; exit 1;; esac

OUT="${OUT:-$(dirname "$BAG")/maplesslm_run_logs/centerline_$(basename "$BAG" .rsclbag).csv}"
mkdir -p "$(dirname "$OUT")"
MAPLESS_VER="$(bash "$SCRIPT_DIR/mapless_version.sh" --short)"
STARTED_AT="$(date -Iseconds)"
echo "maplesslm: $MAPLESS_VER（扫描解析版本）"
T0=$SECONDS
RC=0

if [ "$MODE" = shard ]; then
  bash "$SCRIPT_DIR/check_centerline_shard.sh" "$BAG" "$N" "$OUT" || RC=$?
else
  # rscl_channel 要 launcher 环境里的库路径，LOG_level=warn 压掉刷屏日志。
  # LOG_tostderr=1 让日志走 stderr，避免混进 JSON 流（脚本里也做了兜底过滤）。
  set +u
  # shellcheck disable=SC1091
  source "$SENSEAUTO_ACTIVE_ROOT/senseauto-config/launcher_resource/env/env.bash"
  export LOG_level=warn
  export LOG_tostderr=1
  set -u

  echo "扫描（整包）: $BAG"
  rscl_channel echo -b "$BAG" /maplesslm/scene_navi_map 2>/dev/null \
    | python3 -I "$SCRIPT_DIR/check_centerline_order.py" > "$OUT"
  echo "耗时 $((SECONDS - T0)) s，明细写入 $OUT"
  python3 -I "$SCRIPT_DIR/summarize_centerline.py" "$OUT" || RC=$?
fi

# ── 版本戳 ─────────────────────────────────────────────────────
# 和 CSV 放一起。原包在车上录制，包内不记版本；-fix 包取 make_fix_bag.sh 的版本戳。
if [ -f "$OUT" ]; then
  HITS=$(( $(wc -l <"$OUT") - 1 ))
  PROD="原包（车上版本，未记录）"
  if [ -f "${BAG}.provenance.txt" ]; then
    PROD="$(sed -n 's/^version=//p' "${BAG}.provenance.txt" | head -1)"
  fi
  {
    echo "scan_version=$MAPLESS_VER"
    echo "scan_mode=$MODE"
    [ "$MODE" = shard ] && echo "shards=$N" || echo "shards=1"
    echo "input_bag=$BAG"
    echo "producer_version=$PROD"
    echo "started=$STARTED_AT"
    echo "duration_s=$((SECONDS - T0))"
    echo "hits=$HITS"
  } >"${OUT}.provenance.txt"
  echo "版本戳: ${OUT}.provenance.txt（数据来自: $PROD）"
fi

exit "$RC"
