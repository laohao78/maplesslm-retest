#!/usr/bin/env bash
# 当前装的是哪版 maplesslm，和手上最新的安装包是不是同一版。
#
# 复测最常犯的错：装的是旧版，却当成新版在跑。出包和扫描脚本都调用这里，
# 把版本号打印出来并写进产物，版本对不上时直接拦住。
#
# 用法：
#   bash scripts/retest/mapless_version.sh          # 人看：版本、安装路径、最新包
#   bash scripts/retest/mapless_version.sh --short  # 只打印版本号（脚本里用）
#   bash scripts/retest/mapless_version.sh --check  # 与最新安装包比；不同则退出码 2
#   bash scripts/retest/mapless_version.sh --json   # 机器可读
#
# 安装包目录默认 ~/下载，可用 MAPLESS_DL_DIR 覆盖。
set -uo pipefail

# shellcheck source=retest_env.sh
source "$(cd "$(dirname "$0")" && pwd)/retest_env.sh"
LINK="$MAPLESS_ACTIVE_LINK"
DL_DIR="$MAPLESS_DL_DIR"

ACTIVE_DIR="$(readlink -f "$LINK" 2>/dev/null)"
ACTIVE_VER="$(basename "${ACTIVE_DIR:-unknown}")"
[ -z "$ACTIVE_VER" ] && ACTIVE_VER=unknown

LATEST_TAR="$(ls -t "$DL_DIR"/senseauto-maplesslm-*.tar.gz 2>/dev/null | head -1)"
LATEST_VER=""
if [ -n "$LATEST_TAR" ]; then
  LATEST_VER="$(basename "$LATEST_TAR" | sed -E 's/^senseauto-maplesslm-(.*)-Linux\.tar\.gz$/\1/')"
fi

case "${1:-}" in
  --short) echo "$ACTIVE_VER" ;;
  --json)
    printf '{"active":"%s","active_dir":"%s","latest":"%s","latest_tar":"%s"}\n' \
      "$ACTIVE_VER" "$ACTIVE_DIR" "$LATEST_VER" "$LATEST_TAR" ;;
  --check)
    if [ -z "$LATEST_VER" ]; then
      echo "当前 maplesslm: $ACTIVE_VER（$DL_DIR 下没有安装包，跳过最新版检查）"
      exit 0
    fi
    if [ "$ACTIVE_VER" = "$LATEST_VER" ]; then
      echo "当前 maplesslm: $ACTIVE_VER（= $DL_DIR 里最新）"
      exit 0
    fi
    echo "当前 maplesslm: $ACTIVE_VER"
    echo "最新安装包:     $LATEST_VER"
    echo "                $LATEST_TAR"
    exit 2 ;;
  ""|--help|-h)
    echo "当前 maplesslm: $ACTIVE_VER"
    echo "安装路径:       ${ACTIVE_DIR:-（读不到 active 软链）}"
    if [ -n "$LATEST_VER" ]; then
      if [ "$ACTIVE_VER" = "$LATEST_VER" ]; then
        echo "最新安装包:     $LATEST_VER（已装）"
      else
        echo "最新安装包:     $LATEST_VER（未装）"
      fi
    else
      echo "最新安装包:     $DL_DIR 下没有找到"
    fi ;;
  *) echo "ERROR: 不认识的参数: $1" >&2; exit 1 ;;
esac
