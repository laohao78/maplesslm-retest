#### 回放 + 实时频率，两个终端：
```sh
#终端 1 — 回放（只放 mapless 这一路，轻量）

rsclbag simple_play "/home/dfyx/下载/1117/00562-M18011.011.20261117142431_1794896671178723328-fix-261120.0905.rsclbag" \
  --included "/maplesslm/*" -r 1

#终端 2 — 实时频率

rscl_channel hz /maplesslm/scene_navi_map

```