# th_workspace 工作区

行车融合定位的学习资料 + SenseAuto maplesslm 模块的本地运行环境。

## 目录结构

```
th_workspace/
├── README.md          ← 唯一入口
├── docs/              文档，按主题分 4 类
│   ├── 01-环境与工具/   9 篇
│   ├── 02-接口与数据/   4 篇
│   ├── 03-问题分析/     5 篇
│   └── 04-总结与要求/   3 篇
├── scripts/           可执行脚本（9 个）
├── projects/          可自由修改的工程与数据
├── refs/              只读基线
│   ├── 行车融合定位学习资料/   理论（第一天）
│   ├── 段钧珂交接/             交接材料（第二天）
│   ├── SenseautoViewer-*/      厂家可视化工具
│   └── 原始资料/              别人给的 4 个 xlsx + 1 张截图
└── .build/            Pangolin 编译产物
```

| 目录 | 内容 |
|---|---|
| [docs/](docs) | 全部文档，按主题分四类，见下表 |
| [scripts/](scripts) | 全部脚本，见下表 |
| [projects/](projects) | `visualizer_ws/`（可视化工作区）、`bags/`（转换后的 ROS 包）、`noa3_centerline_gap-2026-10-30/`、`smoke_test-tunnel_toolkit-2026-10-29/`、`我的改动.md`（对副本做过什么） |
| [refs/](refs) | [段钧珂交接/](refs/段钧珂交接)、[行车融合定位学习资料/](refs/行车融合定位学习资料)、[SenseautoViewer/](refs/SenseautoViewer-ubuntu2004-0.47.1-20251121)、[原始资料/](refs/原始资料) —— **只读基线，不修改** |
| `.build/` | Pangolin v0.6 源码与安装产物（用户目录，不污染系统） |

### 01-环境与工具（9 篇）

跑通环境、看懂数据要用的东西。**要动手时先看这一组。**

| 文档 | 内容 |
|---|---|
| [上手命令.md](docs/01-环境与工具/上手命令.md) | 本机已验证可执行的命令，按场景分节 |
| [接手工作手册.md](docs/01-环境与工具/接手工作手册.md) | 接手工作的执行记录：环境体检、RSCL→ROS 转换、可视化、各工具跑法 |
| [bag话题字典.md](docs/01-环境与工具/bag话题字典.md) | 包里 79 个话题的类型、频率、归属与是否该看 |
| [道路id说明.md](docs/01-环境与工具/道路id说明.md) | 路网/路段/车道/车道线四层 id 的位拼接规则（实测反推） |
| [工作总结-2026-10-29.md](docs/01-环境与工具/工作总结-2026-10-29.md) | maplesslm 升级与环境搭建的完整记录 |
| [A02-006与传感器方案说明.md](docs/01-环境与工具/A02-006与传感器方案说明.md) | 车辆号、三个 config、方案归属的完整解释 |
| [段钧珂工作解读.md](docs/01-环境与工具/段钧珂工作解读.md) | 交接材料的梳理：他做了什么、工具清单、接手顺序 |
| [对比-odom-2026-10-29.md](docs/01-环境与工具/对比-odom-2026-10-29.md) | 新旧版本定位结果的定量对比与结论 |
| [对比-scene_navi_map-2026-10-29.md](docs/01-环境与工具/对比-scene_navi_map-2026-10-29.md) | 两份地图车道线几何的一致性对比 |

### 02-接口与数据（4 篇）

字段是什么、从哪来、文档哪里写错了。**查字段看这一组。**

| 文档 | 内容 |
|---|---|
| [建图信息-2026-11-02.md](docs/02-接口与数据/建图信息-2026-11-02.md) | `scene_navi_map` 接口逐字段解读，19 个数组 + 序号错位等 5 处文档缺陷 |
| [道路语义-2026-11-02.md](docs/02-接口与数据/道路语义-2026-11-02.md) | `road_semantics` 接口逐字段解读，三套红绿灯枚举对照 |
| [推荐车道来源-2026-11-02.md](docs/02-接口与数据/推荐车道来源-2026-11-02.md) | 推荐车道哪一步是导航给的、哪一步是 mapless 算的 |
| [进一步学习.md](docs/02-接口与数据/进一步学习.md) | 术语层级：NOA / mapless / DLP / 组合导航，`longitudinalSlopes` 被当推荐标志用的问题 |

### 03-问题分析（5 篇）

哪一条是谁的、卡在哪、我判断是什么。**接新问题时看这一组。**

| 文档 | 内容 |
|---|---|
| [我的分析.md](docs/03-问题分析/我的分析.md) | 自己看包得出的四条判断：AD-01783 / 01815 / 01817 / 01798，已同步董杰 |
| [董杰问题盘点-2026-10-30.md](docs/03-问题分析/董杰问题盘点-2026-10-30.md) | V2.0 / NOA 两版测试表里董杰名下与根因指向 mapless 的问题 |
| [董杰问题提取-2026-11-02.md](docs/03-问题分析/董杰问题提取-2026-11-02.md) | 责任人列含「董」的 5 条原始提取（含只写「董」的 #137） |
| [董杰经办问题-2026-11-02.md](docs/03-问题分析/董杰经办问题-2026-11-02.md) | M18 / S31 集成缺陷表里经办人含「董」的 64 条全量 |
| [双黄线匹配错车道-2026-11-02.md](docs/03-问题分析/双黄线匹配错车道-2026-11-02.md) | 双黄线相关 22 条的四种归因 |

### 04-总结与要求（3 篇）

| 文档 | 内容 |
|---|---|
| [四天发展总结-2026-11-02.md](docs/04-总结与要求/四天发展总结-2026-11-02.md) | 四天（学原理 / 接工具 / 盘问题 / 定根因）的完整回顾与自评 |
| [第二天要求.md](docs/04-总结与要求/第二天要求.md) | 原始任务：第二天到手资料清单与启动命令 |
| [第三天要求.md](docs/04-总结与要求/第三天要求.md) | 原始任务：根据表格反馈与相应 bag 分析问题所在 |

> 第一天的材料在 [refs/行车融合定位学习资料/](refs/行车融合定位学习资料)，是只读基线，笔记不搬。

### 脚本（scripts/）

| 脚本 | 作用 |
|---|---|
| [update_maplesslm.sh](scripts/update_maplesslm.sh) | 用 pkm 安装新版 maplesslm 到 `/opt/senseauto_active/`，需 sudo |
| [run_new_maplesslm_test.sh](scripts/run_new_maplesslm_test.sh) | 回放 bag 并启动 maplesslm。用法：`bash run_new_maplesslm_test.sh <bag> [运行秒数]`，车辆号用 `VEHICLE_ID=A02-006` 覆盖 |
| [verify_maplesslm_outputs.sh](scripts/verify_maplesslm_outputs.sh) | 边跑边录制输出话题，跑完打印各通道条数 |
| [check_maplesslm_outputs.sh](scripts/check_maplesslm_outputs.sh) | 运行期间检查输出话题是否有数据 |
| [add_a02006_scheme.sh](scripts/add_a02006_scheme.sh) | 给 `vehicle_list.yaml` 补 `A02-006: GAC_A02` 映射，需 sudo |
| [rscl2ros.sh](scripts/rscl2ros.sh) | rsclbag → ROS bag 转换（封装 `msg_transform`，自动处理 6 个环境坑） |
| [run_visualizer.sh](scripts/run_visualizer.sh) | 起 RViz 看 `scene_navi_map`（自动 roscore + 回放 + 节点） |
| [compare_odom.py](scripts/compare_odom.py) | 对比两个包的定位结果 |
| [compare_maps.py](scripts/compare_maps.py) | 对比两个包的地图几何 |

## 版本管理

整个工作区是 git 仓库（2026-10-29 初始化）。入库的是文档、脚本、源码；`.build/`、`refs/段钧珂交接/`、`refs/SenseautoViewer-*/`、`projects/bags/`、catkin 编译产物、`dae/` 模型都在 `.gitignore` 里。

```bash
cd /home/dfyx/th_workspace && git status && git log --oneline
```

## 环境现状

| 项 | 状态 |
|---|---|
| maplesslm | `0.261029.0915+eb5b926.dirty`（`/opt/senseauto_active/senseauto-maplesslm`） |
| 运行 DAG | `rscl_maplesslm_nop_sdmap.dag` |
| libpangolin.so | 本机原本缺失，已编译 v0.6 到 [.build/pangolin-install/lib/](.build/pangolin-install/lib) |
| `/tmp/logs` | 已 `chmod 777`，之前满屏 `Permission denied` 的问题消失 |
| `vehicle_list.yaml` | 已补 `A02-006: GAC_A02`（vendored 配置，模块更新后需重跑脚本） |

## 快速开始

```bash
# 1. 跑模块（默认 A02-006，跑完整 bag）
bash /home/dfyx/th_workspace/scripts/run_new_maplesslm_test.sh \
  "/home/dfyx/下载/00004-car001.006.20261026173558_1793007358894233344.rsclbag"

# 2. 只跑 60 秒
bash /home/dfyx/th_workspace/scripts/run_new_maplesslm_test.sh "" 60

# 3. 换车辆标定
VEHICLE_ID=A02-612 bash /home/dfyx/th_workspace/scripts/run_new_maplesslm_test.sh "" 60
```

脚本内部已处理两个关键点：

1. **必须先 source `env.bash`，再把 pangolin 目录放到 `LD_LIBRARY_PATH` 最前面**（env.bash 会重写该变量）
2. 回放时用 `--excluded` 屏蔽包里已有的 `/localization/odomstate_info`、`/maplesslm/scene_navi_map*`，强制模块自己算

## 输出话题

| 话题 | 含义 |
|---|---|
| `/localization/odomstate_info` | 融合定位结果（`statusInfo: GOOD` + 位姿 + 协方差） |
| `/maplesslm/scene_navi_map` | 融合后的场景导航图（mapType 8，LD + 在线图） |
| `/maplesslm/scene_navi_map_online` | 纯在线建图（mapType 5） |
| `/maplesslm/sr_roadmarker` | 路面标记 |
| `/maplesslm/memory_route_nearby` | 记忆路线 |

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 启动即 `libpangolin.so: cannot open shared object file` | 本机无 Pangolin | 在 `LD_LIBRARY_PATH` 加 `.build/pangolin-install/lib` |
| `Load localization/ins_names failed` → init 失败 | 车辆号不在 `vehicle_list.yaml`，回退到不存在的 `LINCOLNMKZ` 方案 | 跑 `add_a02006_scheme.sh` 或换 `A02-612` |
| `Node name duplication!` | 上次进程没死透（框架忽略 SIGTERM） | `pkill -9 -f rscl-maplesslm_wrapper` |
| 满屏 `write /tmp/logs/... failed` | `/tmp/logs` 是 root 的 | `sudo chmod 777 /tmp/logs` |
| `rsclbag` 日志暴涨到 GB 级 | info 级日志逐条打印 | 跑完删 `maplesslm_run_logs/rsclbag.log` |

## 回滚

```bash
# maplesslm 回到旧版本
sudo /home/dfyx/rscl_install-V1.0_x86/l29_pkm_tools/build/senseauto-pkm active \
  1.20260129-131633-fa7f2.pilotmdc-rscl-x86.default.b4ce82.pilotrscl-thor-x86-dev-mp

# vehicle_list.yaml 回到加映射之前
sudo cp -a /opt/senseauto_active/senseauto-vehicle-config/sensor_scheme/vehicle_list.yaml.bak.20261029_103221 \
          /opt/senseauto_active/senseauto-vehicle-config/sensor_scheme/vehicle_list.yaml
```

## 验证结果（2026-10-29）

端到端跑完 120 s 并录制结果包后，与原始包做了两组定量对比：

### 位姿（odom）

详见 [odom对比结果_2026-10-29.md](docs/01-环境与工具/对比-odom-2026-10-29.md)

| 指标 | 结果 | 判读 |
|---|---|---|
| 弧长比（新/原） | 0.9995 | 尺度正确 |
| 速度剖面相关系数 | 1.0000 | 运动学完全对应 |
| 坐标系旋转 | -177.22° | 朝向约定差异，非方向错误 |
| 刚体对齐后残差 | 均值 1.81 m，max 5.33 m | 局部差异，无累积漂移 |
| `statusInfo` | GOOD 10809/10809 | 运行健康 |

### 地图几何（scene_navi_map）

详见 [scene_navi_map几何对比_2026-10-29.md](docs/01-环境与工具/对比-scene_navi_map-2026-10-29.md)

| 指标 | 结果 | 判读 |
|---|---|---|
| 逐帧中位点数偏差 | 0.110 m（最大 0.341 m） | 车道线几何一致 |
| 点的距离 ≤0.5 m 占比 | 87.6% | 分米级吻合 |
| 双方向对称性 | 0.110 / 0.114 m | 无系统性偏移 |
| 分段趋势 | 0.066–0.238 m 波动 | 无累积误差 |

**综合结论**：A02-006 标定可用于离线回放与验证 —— 位姿尺度正确、地图几何分米级一致。

**仍待验证**：
- 弯道、隧道、匝道等场景（本次只有一段直行 + 轻微转向）
- 绝对精度（需要 RTK 真值算 APE）
- 地图属性（车道线类型、颜色、置信度、关联 ID）未逐项对比
