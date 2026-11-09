# 复测相关脚本

从装新版到产出 `-fix` 包、再到判读结果，所有脚本都在这。

完整步骤、判定标准和踩过的坑见 [复测工作流](../../docs/05-回归复测/复测工作流.md)。

## 流程

```
装新版 → 冒烟 → 复测出 fix 包 → 判读
install/   install/   make_fix_bag.sh   compare_* / extract_lane_context
```

### 1. 装新版（`install/`，需 sudo）

```bash
sudo bash scripts/retest/install/update_maplesslm.sh [包]   # 装到 /opt/senseauto_active/
sudo bash scripts/retest/install/add_a02006_scheme.sh       # 一次性：补 A02-006 的传感器 scheme
bash scripts/retest/install/run_new_maplesslm_test.sh "" 60 # 装完空跑冒烟
```

### 2. 复测

```bash
bash scripts/retest/make_fix_bag.sh "<原包>"                      # M18，默认 A02-006
VEHICLE_ID=epai8-001 bash scripts/retest/make_fix_bag.sh "<原包>" # S31A
```

产物 `-fix.rsclbag` 落在原包同目录；脚本最后自动跑逐通道对比和原包/fix 输出频率对比
（`compare_bag_channels.py` 由脚本自动调用，不用手动跑）。

### 3. 判读

```bash
# 整体判定：新旧各抽一份自车上下文表，再对比（抓车参选错）
rscl_channel echo -b "<包>" /maplesslm/scene_navi_map 2>/dev/null \
  | python3 -I scripts/retest/extract_lane_context.py > /tmp/old.csv
python3 -I scripts/retest/compare_retest.py /tmp/old.csv /tmp/new.csv
```

## 文件索引

| 文件 | 作用 |
|---|---|
| `install/update_maplesslm.sh` | 用 pkm 装新版 maplesslm，保留旧版本只切软链 |
| `install/add_a02006_scheme.sh` | 把 A02-006 映射到 GAC_A02 传感器方案（一次性） |
| `install/run_new_maplesslm_test.sh` | 装完跑一段 bag 冒烟，确认模块能起来 |
| `install/verify_maplesslm_outputs.sh` | 边跑边录输出话题，跑完打印各通道条数 |
| `install/check_maplesslm_outputs.sh` | 运行期间检查输出话题是否真的有数据 |
| `make_fix_bag.sh` | 用新版重算原包，产出“同输入、新输出”的 `-fix` 包 |
| `compare_bag_channels.py` | 原包 vs fix 的通道清单/条数对比（主脚本自动调用） |
| `extract_lane_context.py` | 从 rsclbag 流式抽逐帧自车上下文表（yaw/curLane/mapType/车道线） |
| `compare_retest.py` | 对比两份上下文表，判定重跑结果能不能用 |
| `compare_maps.py` | 对比两个包的 scene_navi_map 几何 |
| `compare_odom.py` | 对比两个包的 odomstate 定位结果 |
