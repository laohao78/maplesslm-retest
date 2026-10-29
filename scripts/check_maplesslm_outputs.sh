#!/usr/bin/env bash
# 在 maplesslm 运行期间检查输出话题是否真的有数据
set -uo pipefail

source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash >/dev/null 2>&1

echo "=== rscl_channel list（maplesslm / odom 相关） ==="
for i in $(seq 1 40); do
  OUT="$(rscl_channel list 2>/dev/null | grep -E 'maplesslm|odomstate' || true)"
  if [ -n "$OUT" ]; then
    echo "$OUT"
    break
  fi
  sleep 1
done

echo
echo "=== 话题是否有数据 ==="
for t in /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online /localization/odomstate_info; do
  echo "--- $t ---"
  timeout 15 rscl_channel echo "$t" -n 1 2>&1 | head -20
  echo
done
