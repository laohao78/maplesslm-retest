#!/usr/bin/env bash
# 错车道检测（流 D）：LD map 同 id 车道 vs mapless 自车车道，逐帧平均 |Δy|。
#
# 用法：bash scripts/retest/check_lane_match.sh <包> [--events tsv] [--png 图]
# 判据：平均 |Δy| > TH（默认 1.5 m）持续 ≥ MIN_S（默认 2 s）→ 一段偏移。
# LD 用该帧最近 INS 位姿（lat/lon/yaw）转到自车系；LD 按 lane.id 取，不用其时间戳。
set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=retest_env.sh
source "$SCRIPT_DIR/retest_env.sh"
BAG=""; OUT=""; PNG=""
while [ $# -gt 0 ]; do
  case "$1" in
    --events) OUT="$2"; shift 2 ;;
    --png) PNG="$2"; shift 2 ;;
    -h|--help) sed -n '2,6p' "$0" | sed 's/^# \?//'; exit 0 ;;
    *) if [ -z "$BAG" ]; then BAG="$1"; else echo "ERROR: 多余参数 $1"; exit 1; fi; shift ;;
  esac
done
if [ -z "$BAG" ] || [ ! -f "$BAG" ]; then echo "ERROR: 找不到包: ${BAG:-（未指定）}"; exit 1; fi
BAG="$(cd "$(dirname "$BAG")" && pwd)/$(basename "$BAG")"
OUT="${OUT:-$(dirname "$BAG")/maplesslm_run_logs/lane_match_$(basename "$BAG" .rsclbag).tsv}"
PNG="${PNG:-${OUT%.tsv}.png}"
mkdir -p "$(dirname "$OUT")"
# 注意：不要用 `rsclbag info | grep -q` —— grep -q 提前退出会让 rsclbag 写满管道后阻塞。
INFO="$(rsclbag info "$BAG" 2>/dev/null || true)"
for ch in /ehr/ldmap /sensor/ins_location; do
  case "$INFO" in
    *"$ch"*) ;;
    *) echo "ERROR: 包里没有 $ch"; exit 2 ;;
  esac
done
TMP="$(mktemp -d "${TMPDIR:-/tmp}/lane_match.XXXXXX")"
trap 'rm -f "$TMP"/* 2>/dev/null; rmdir "$TMP" 2>/dev/null || true' EXIT
T0=$SECONDS
echo "maplesslm: $(bash "$SCRIPT_DIR/mapless_version.sh" --short)"
echo "扫描: $(basename "$BAG")"
echo "  并行导出 LD / INS / mapless ..."
rscl_channel echo -b "$BAG" -o "$TMP/ld.txt" /ehr/ldmap >/dev/null 2>&1 &
P1=$!
rscl_channel echo -b "$BAG" -o "$TMP/ins.txt" /sensor/ins_location >/dev/null 2>&1 &
P2=$!
rscl_channel echo -b "$BAG" -o "$TMP/map.txt" /maplesslm/scene_navi_map >/dev/null 2>&1 &
P3=$!
wait "$P1" "$P2" "$P3"
echo "  逐帧比对 ..."
export LD_DUMP="$TMP/ld.txt" INS_DUMP="$TMP/ins.txt" SERIES_OUT="$TMP/series.csv"
python3 -I "$SCRIPT_DIR/check_lane_match.py" <"$TMP/map.txt" >>"$OUT"
echo "  画图 ..."
python3 -I "$SCRIPT_DIR/lane_match_chart.py" "$TMP/series.csv" "$OUT" "$PNG" \
  "$(basename "$BAG" .rsclbag | cut -d. -f1-2) · lane offset" || echo "  画图失败"
echo "  完成，$((SECONDS - T0)) s"
echo "  事件表 $OUT"
echo "  曲线图 $PNG"
cat "$OUT"
