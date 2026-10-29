# 常用命令（本机已验证可执行）

记录 2026-10-29 在本机实际跑通的命令。每条都注明**前置条件**和**是否验证过**。

---

## 0. 每个新终端的第一步

```bash
source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash
```

**如果要用 maplesslm，还必须再加一行**（env.bash 会重写 LD_LIBRARY_PATH，所以顺序不能反）：

```bash
export LD_LIBRARY_PATH=/home/dfyx/th_workspace/.build/pangolin-install/lib:$LD_LIBRARY_PATH
```

验证依赖是否齐全：

```bash
ldd /opt/senseauto_active/senseauto-maplesslm/lib/libMaplessLM.so | grep -E 'not found|pangolin'
# 期望：只有 pangolin 一行，且指向 .build/pangolin-install/lib，无 "not found"
```

---

## 1. 看 bag 里有什么

```bash
rsclbag info /home/dfyx/下载/00004-car001.006.20261026173558_1793007358894233344.rsclbag
```

只看关心的通道：

```bash
rsclbag info <bag> | grep -E 'maplesslm|odomstate|camera|imu|ins|gnss'
```

看每个通道的**消息类型**（判断是什么数据、能不能在可视化里画出来）：

```bash
rsclbag info --detail <bag> | grep -A1 '/话题名'
```

一次性导出全表的写法见 [bag话题字典.md](bag话题字典.md) 附录 B。

---

## 2. 回放 bag

```bash
# 原样回放
rsclbag play <bag>

# 回放但屏蔽包里已有的定位/建图结果（让模块自己算）
rsclbag play <bag> \
  --excluded /localization/odomstate_info /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online

# 只放前 60 秒
rsclbag play <bag> --duration_sec 60
```

常用选项（来自 `rsclbag play --help`）：

| 选项 | 作用 |
|---|---|
| `--excluded <topic...>` | 不播放这些通道，支持通配符 `/sensor/*` |
| `--included <topic...>` | 只播放这些通道 |
| `--duration_sec N` | 播放时长 |
| `--relative_start_sec N` | 从第 N 秒开始 |
| `-r, --play_rate F` | 倍速 |
| `-l, --loop` | 循环 |

---

## 3. 跑 maplesslm

### 方式一：用脚本（推荐）

```bash
# 默认 A02-006，跑完整包（不会自动退出，Ctrl+C 结束）
bash /home/dfyx/th_workspace/run_new_maplesslm_test.sh

# 只跑 60 秒，自动超时退出
bash /home/dfyx/th_workspace/run_new_maplesslm_test.sh "" 60

# 指定 bag
bash /home/dfyx/th_workspace/run_new_maplesslm_test.sh /path/to/xxx.rsclbag 60

# 换车辆标定
VEHICLE_ID=A02-612 bash /home/dfyx/th_workspace/run_new_maplesslm_test.sh "" 60
```

### 方式二：手动两条命令

```bash
# 终端 A：回放
rsclbag play <bag> --excluded /localization/odomstate_info /maplesslm/scene_navi_map /maplesslm/scene_navi_map_online &

# 终端 B（先做第 0 节的环境准备）
mainboard -d /opt/senseauto_active/senseauto-maplesslm/dag/rscl_maplesslm_nop_sdmap.dag \
          -p maplesslm_wrapper
```

日志位置：

```
<bag 所在目录>/maplesslm_run_logs/
├── mainboard.log    ← 模块日志
└── rsclbag.log      ← 回放日志（可能涨到 GB，跑完删）
```

---

## 4. 看运行结果

```bash
# 当前有哪些通道（重点看 maplesslm / odomstate）
rscl_channel list | grep -E 'maplesslm|odomstate'

# 读一条消息
rscl_channel echo /localization/odomstate_info -n 1
rscl_channel echo /maplesslm/scene_navi_map -n 1
```

**结果不会自动落盘**，要保存必须录制：

```bash
# 模块起来后再执行，结束用 Ctrl+C（优雅退出才会封口）
rsclbag record -o /home/dfyx/下载/my_result \
  --included /maplesslm/scene_navi_map \
             /maplesslm/scene_navi_map_online \
             /localization/odomstate_info
```

或者直接用现成脚本（边跑边录）：

```bash
bash /home/dfyx/th_workspace/verify_maplesslm_outputs.sh "" 120
```

### 对比两个包的定位结果

```bash
source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash

# 1. 导出 odom（各 20000 条上限，够 120 s 的包用）
rscl_channel echo -b <原始包> /localization/odomstate_info -n 20000 -o /tmp/orig_odom.txt
rscl_channel echo -b <新结果包> /localization/odomstate_info -n 20000 -o /tmp/new_odom.txt

# 2. 算差值、尺度、运动学相关、刚体对齐残差
python3 -I /home/dfyx/th_workspace/compare_odom.py
```

判读要点：

| 现象 | 含义 |
|---|---|
| 弧长比明显偏离 1 | 尺度/轮速标定问题 |
| 速度相关 < 1 | 时间戳同步或数据对应有问题 |
| 残差随距离线性增长 | 外参或标定系数错误 |
| 残差上下波动 | 算法/输入差异，非标定问题 |
| 固定方向固定大小偏移 | 外参不对 |

### 对比两个包的地图几何

```bash
# 1. 各导出 800 帧 scene_navi_map（单帧 0.4–0.9 MB，全量会到 GB 级）
rscl_channel echo -b <原始包> /maplesslm/scene_navi_map -n 800 -o /tmp/map_orig.txt
rscl_channel echo -b <新结果包> /maplesslm/scene_navi_map -n 800 -o /tmp/map_new.txt

# 2. 逐帧点云最近邻距离（已含纵向运动补偿）
python3 -I /home/dfyx/th_workspace/compare_maps.py
```

**前提**：`scene_navi_map` 的 points 是自车坐标系（x 前、y 左），不要再减 odom 位姿，否则全部打到截断上限。

---

## 5. 版本管理

```bash
# 看当前生效版本
readlink -f /opt/senseauto_active/senseauto-maplesslm
cat /opt/senseauto_active/senseauto-maplesslm/release.conf.json

# 看本机装了什么（不加 sudo 也能列，但会报 /opt/senseauto_dump 权限警告，无害）
/home/dfyx/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm list

# 安装新版本
sudo /home/dfyx/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm install \
  --module /home/dfyx/下载/xxx.tar.gz

# 切回旧版本
sudo /home/dfyx/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm active \
  1.20260129-131633-fa7f2.pilotmdc-rscl-x86.default.b4ce82.pilotrscl-thor-x86-dev-mp
```

一键脚本（会打印回滚命令）：

```bash
sudo bash /home/dfyx/th_workspace/update_maplesslm.sh
```

---

## 6. 车辆方案配置

```bash
# 车号 → 方案 映射表
cat /opt/senseauto_active/senseauto-vehicle-config/sensor_scheme/vehicle_list.yaml

# 某车号当前归到什么方案
grep -E '^A02-006:' /opt/senseauto_active/senseauto-vehicle-config/sensor_scheme/vehicle_list.yaml

# 看方案内容（三个 config）
ls /opt/senseauto_active/senseauto-vehicle-config/sensor_scheme/GAC_A02/config/
cat /opt/senseauto_active/senseauto-vehicle-config/sensor_scheme/GAC_A02/config/localization_config.yaml

# 补 A02-006 映射（幂等、带备份）
sudo bash /home/dfyx/th_workspace/add_a02006_scheme.sh
```

---

## 7. 可视化

```bash
cd /home/dfyx/th_workspace/SenseautoViewer-ubuntu2004-0.47.1-20251121
./runSenseautoViewer.sh
```

注意：包里**自带** maplesslm 结果（`/maplesslm/scene_navi_map` 等），不跑模块也能直接看。

### 用 RViz 看车道线（段钧珂的可视化工具）

**前提**：数据必须是 ROS bag，rsclbag 要先转（见第 10 节）。

```bash
# 编译（只需一次）
cd /home/dfyx/th_workspace/projects/visualizer_ws
source /opt/ros/noetic/setup.bash && catkin_make

# 启动：自动起 roscore + 回放 bag + 节点 + RViz
bash /home/dfyx/th_workspace/projects/run_visualizer.sh

# 换包
bash /home/dfyx/th_workspace/projects/run_visualizer.sh /path/to/xxx.bag
```

画面内容：绿色中心线、白/黄车道线、红色边界（墙/栏栅/路沿）、车辆模型、base_link 坐标轴。

---

## 8. 故障处理

```bash
# 进程没死透（框架忽略 SIGTERM，会报 Node name duplication）
pkill -9 -f rscl-maplesslm_wrapper
ps -ef | grep -E 'maplesslm|rsclbag' | grep -v grep

# /tmp/logs 满屏 Permission denied
sudo mkdir -p /tmp/logs && sudo chmod 777 /tmp/logs

# rsclbag.log 暴涨（GB 级）
rm -f <bag目录>/maplesslm_run_logs/rsclbag.log

# 看模块初始化是否成功
grep -v '/tmp/logs' <bag目录>/maplesslm_run_logs/mainboard.log \
  | grep -iE 'ins_names|Mapless Param Init|component load error'
```

---

## 9. 诊断依赖问题

```bash
# 缺哪个 .so
ldd <某个.so> | grep 'not found'

# 是不是硬依赖（NEEDED）
readelf -d <某个.so> | grep NEEDED

# 缺哪些符号（判断能不能用 stub 顶）
nm -D --undefined-only <某个.so> | grep -i <库名>
```

---

## 10. RSCL → ROS 格式转换

交接过来的分析工具（隧道工具包、RViz 可视化、evo）都不认 rsclbag，必须先转成 ROS bag。

```bash
# 一条命令（自动起 roscore、补库路径、处理目录问题）
bash /home/dfyx/th_workspace/rscl2ros.sh <输入.rsclbag> [输出目录]

# 验证结果
source /opt/ros/noetic/setup.bash
rosbag info <输出目录>/xxx.bag
```

**注意：这一步不能 source `env.bash`** —— 它会引入需要 `libgfortran.so.3` 的旧库，转换工具直接起不来。和跑 maplesslm 的环境是互斥的，别放同一个 shell。

手动跑的话要满足：在工具 `bin/` 目录下、`-i` 传目录、有 roscore、`LD_LIBRARY_PATH` 含 senseauto-msgs 的 lib。详见 [接手工作手册.md](接手工作手册.md) 第 1 章。

---

## 11. 工作区版本管理（git）

整个 `th_workspace/` 是一个 git 仓库，2026-10-29 初始化。

```bash
cd /home/dfyx/th_workspace

git status                  # 看改了什么
git diff                    # 看具体改动
git log --oneline           # 提交历史
git add -A && git commit -m "说明"   # 提交
git show --stat HEAD        # 最近一次提交改了哪些文件
```

**不入库的东西**（见 `.gitignore`）：`.build/`、`SenseautoViewer/`、`段钧珂交接/`、`projects/bags/`、catkin 的 `build|devel|install`、88 M 的 `dae/` 车辆模型、所有 `*.bag` / `*.rsclbag`。入库的是文档、脚本、源码，约 3.7 MB。

> `段钧珂交接/` 被排除是刻意的 —— 它是只读基线，不该被本地改动污染。真要备份原件，单独打包更合适。

---

## 12. 相关文档

| 文档 | 内容 |
|---|---|
| [README.md](README.md) | 工作区总入口、脚本说明、常见问题表 |
| [2026-10-29-工作总结.md](2026-10-29-工作总结.md) | 环境搭建的完整记录与踩坑过程 |
| [A02-006与传感器方案说明.md](A02-006与传感器方案说明.md) | 车辆号、三个 config、方案归属 |
| [段钧珂工作内容与交接解读.md](段钧珂工作内容与交接解读.md) | 交接材料梳理、接手顺序 |
| [bag话题字典.md](bag话题字典.md) | 79 个话题的类型、频率、归属，看包时对着查 |
| [接手工作手册.md](接手工作手册.md) | 接手工作的执行记录与各工具跑法 |
| [行车融合定位学习资料/](行车融合定位学习资料/) | 设计文档笔记与框图 |
