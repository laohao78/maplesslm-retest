#!/usr/bin/env bash
# 更新 senseauto-maplesslm 到 0.261029.0915+eb5b926.dirty
# 用法：sudo bash /home/dfyx/th_workspace/update_maplesslm.sh
set -euo pipefail

PKM="/home/dfyx/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm"
TAR="/home/dfyx/下载/senseauto-maplesslm-0.261029.0915+eb5b926.dirty-Linux.tar.gz"
ACTIVE="/opt/senseauto_active/senseauto-maplesslm"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: 请用 sudo 运行："
  echo "  sudo bash $0"
  exit 1
fi

if [ ! -x "$PKM" ]; then
  echo "ERROR: senseauto-pkm 不存在或不可执行: $PKM"
  exit 1
fi

if [ ! -f "$TAR" ]; then
  echo "ERROR: 安装包不存在: $TAR"
  exit 1
fi

OLD_TARGET="$(readlink -f "$ACTIVE")"
OLD_VERSION="$(basename "$OLD_TARGET")"

echo "当前版本: $OLD_VERSION"
echo "目标安装包: $TAR"
echo

# 安装新模块。pkm 会保留旧版本目录，只切换 active 软链接。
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

echo "更新完成。"
echo "回滚命令："
echo "  sudo $PKM active $OLD_VERSION"
