#!/usr/bin/env bash
# 安装 senseauto-maplesslm 到 /opt/senseauto_active/（pkm 保留旧版本，只切软链）
#
# 用法：
#   sudo bash update_maplesslm.sh                     # 自动取 ~/下载 下最新的 -Linux.tar.gz
#   sudo bash update_maplesslm.sh <安装包路径>        # 指定安装包
#
# 装完记得重跑 add_a02006_scheme.sh：新模块自带一份 vehicle_list.yaml，
# 会把 A02-006 的映射覆盖掉。
set -euo pipefail

# shellcheck source=../retest_env.sh
source "$(cd "$(dirname "$0")" && pwd)/../retest_env.sh"
PKM="$PKM_BIN"
ACTIVE="$MAPLESS_ACTIVE_LINK"
DOWNLOAD_DIR="$MAPLESS_DL_DIR"

if [ -z "${PKM:-}" ]; then
  echo "ERROR: 找不到 senseauto-pkm，可用 PKM_BIN=/path/to/senseauto-pkm 指定"
  exit 1
fi

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: 请用 sudo 运行："
  echo "  sudo bash $0 ${1:-}"
  exit 1
fi

if [ ! -x "$PKM" ]; then
  echo "ERROR: senseauto-pkm 不存在或不可执行: $PKM"
  exit 1
fi

if [ $# -ge 1 ]; then
  TAR="$1"
else
  TAR="$(ls -t "$DOWNLOAD_DIR"/senseauto-maplesslm-*-Linux.tar.gz 2>/dev/null | head -1 || true)"
fi

if [ -z "${TAR:-}" ] || [ ! -f "$TAR" ]; then
  echo "ERROR: 找不到安装包: ${TAR:-（$DOWNLOAD_DIR 下无 senseauto-maplesslm-*-Linux.tar.gz）}"
  exit 1
fi

OLD_TARGET="$(readlink -f "$ACTIVE")"
OLD_VERSION="$(basename "$OLD_TARGET")"

echo "当前版本: $OLD_VERSION"
echo "目标安装包: $TAR"
echo

"$PKM" install --module "$TAR"

echo
NEW_TARGET="$(readlink -f "$ACTIVE")"
NEW_VERSION="$(basename "$NEW_TARGET")"

echo "更新后 active: $NEW_TARGET"
echo "版本信息:"
cat "$ACTIVE/release.conf.json"

echo
if [ "$NEW_TARGET" = "$OLD_TARGET" ]; then
  echo "WARN: active 没有变化，安装可能没有生效。"
  exit 2
fi

echo "更新完成。下一步："
echo "  1) 重跑车辆方案映射：sudo bash $(dirname "$0")/add_a02006_scheme.sh"
echo "  2) 跑一遍验证：      bash $(dirname "$0")/run_new_maplesslm_test.sh \"\" 60"
echo
echo "回滚命令："
echo "  sudo $PKM active $OLD_VERSION"
