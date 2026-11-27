#!/usr/bin/env bash
# 把 A02-006 映射到 GAC_A02 传感器方案
# 用法：sudo bash scripts/retest/install/add_a02006_scheme.sh
#
# 注意：修改的是 vendored 配置，更新 senseauto-vehicle-config 模块后可能被覆盖，需要重跑。
set -euo pipefail

# shellcheck source=../retest_env.sh
source "$(cd "$(dirname "$0")" && pwd)/../retest_env.sh"
YAML="$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config/sensor_scheme/vehicle_list.yaml"
VEHICLE_ID="A02-006"
SCHEME="GAC_A02"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: 请用 sudo 运行："
  echo "  sudo bash $0"
  exit 1
fi

if [ ! -f "$YAML" ]; then
  echo "ERROR: 找不到 $YAML"
  exit 1
fi

# 解析软链，确认改的是哪个版本目录
echo "配置文件（解析后）：$(readlink -f "$YAML")"

if grep -qE "^${VEHICLE_ID}:" "$YAML"; then
  echo "已存在 ${VEHICLE_ID} 的映射，无需修改："
  grep -E "^${VEHICLE_ID}:" "$YAML"
  exit 0
fi

if [ ! -d "$SENSEAUTO_ACTIVE_ROOT/senseauto-vehicle-config/vehicle/${VEHICLE_ID}" ]; then
  echo "WARN: vehicle/${VEHICLE_ID} 目录不存在，方案可能仍不可用"
fi

BAK="${YAML}.bak.$(date +%Y%m%d_%H%M%S)"
cp -a "$YAML" "$BAK"
echo "已备份：$BAK"

# 插到 A02-009 后面（同一批 GAC_A02 车），找不到就追加到文件末尾
if grep -qE '^A02-009:' "$YAML"; then
  sed -i "/^A02-009:/a ${VEHICLE_ID}: ${SCHEME}" "$YAML"
else
  printf '\n%s: %s\n' "$VEHICLE_ID" "$SCHEME" >> "$YAML"
fi

echo
echo "修改后："
grep -nE "^(${VEHICLE_ID}|A02-009|default):" "$YAML"

echo
echo "完成。回滚："
echo "  sudo cp -a $BAK $YAML"
