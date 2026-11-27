#!/usr/bin/env bash
# 复测脚本共用的路径默认值。只被 source，不单独执行。
#
# 换机器时不用改脚本：同名环境变量优先，其次按下面的默认值推断。
#   SENSEAUTO_ACTIVE_ROOT  pkm 的模块根目录（默认 /opt/senseauto_active）
#   MAPLESS_ACTIVE_LINK    active 软链（默认 $SENSEAUTO_ACTIVE_ROOT/senseauto-maplesslm）
#   MAPLESS_DL_DIR         安装包目录（默认 登录用户 的 ~/下载）
#   PANGOLIN_LIB           pangolin 库（默认 <仓库>/.build/pangolin-install/lib）
#   PKM_BIN                senseauto-pkm（默认先找 PATH，再找 rscl_install 的常见位置）
#
# sudo 下运行安装脚本时，HOME 是 /root，所以 ~/下载 要按 SUDO_USER 的 home 推。
set -u

RETEST_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RETEST_ROOT="$(cd "$RETEST_DIR/../.." && pwd)"

if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
  _retest_home="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
else
  _retest_home="${HOME:-/root}"
fi
[ -n "${_retest_home:-}" ] || _retest_home="${HOME:-/root}"

SENSEAUTO_ACTIVE_ROOT="${SENSEAUTO_ACTIVE_ROOT:-/opt/senseauto_active}"
MAPLESS_ACTIVE_LINK="${MAPLESS_ACTIVE_LINK:-$SENSEAUTO_ACTIVE_ROOT/senseauto-maplesslm}"
MAPLESS_DL_DIR="${MAPLESS_DL_DIR:-$_retest_home/下载}"
PANGOLIN_LIB="${PANGOLIN_LIB:-$RETEST_ROOT/.build/pangolin-install/lib}"

PKM_BIN="${PKM_BIN:-$(command -v senseauto-pkm 2>/dev/null || true)}"
if [ -z "${PKM_BIN:-}" ]; then
  for c in \
    "$_retest_home/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm" \
    "/opt/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm" \
    "$SENSEAUTO_ACTIVE_ROOT/../rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm"; do
    if [ -x "$c" ]; then PKM_BIN="$c"; break; fi
  done
fi

export RETEST_ROOT SENSEAUTO_ACTIVE_ROOT MAPLESS_ACTIVE_LINK MAPLESS_DL_DIR PANGOLIN_LIB PKM_BIN
: