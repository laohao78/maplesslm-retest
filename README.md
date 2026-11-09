# th_workspace 工作区

行车融合定位的学习资料 + SenseAuto maplesslm 模块的本地运行环境。

## 目录结构

```
th_workspace/
├── README.md          ← 唯一入口
├── docs/              文档，按主题分 6 类
│   ├── 01-环境与工具/    6 篇
│   ├── 02-接口与数据/    2 篇
│   ├── 03-问题分析/      2 篇 + 2 个专题目录（未解决问题统计、定位源对齐）
│   ├── 04-总结与要求/    3 篇
│   ├── 05-回归复测/      1 篇
│   ├── 06-工作日志/      1 篇（含前四天回看与任务原话附录）
│   ├── 06-工作日志/第一天-学习笔记/      8 篇 + 索引（第一天，自己整理）
│   └── figures/         文档引用的截图（15 张）
├── scripts/           可执行脚本（23 个）
├── projects/          可自由修改的工程与数据
│   └── binding_reports/  跑包出的绑定状态报告（md + 逐帧 CSV）
├── refs/              只读基线
│   ├── 行车融合定位学习资料/   设计文档 PDF（只读）
│   ├── 段钧珂交接/             交接材料（第二天）
│   ├── SenseautoViewer-*/      厂家可视化工具
│   └── 原始资料/              别人给的 xlsx（大表不入库）与截图
└── .build/            Pangolin 编译产物
```

> 目录约定：**不再按天建目录**。新文档按主题进 `docs/0N-xxx/`，截图统一放
> `docs/figures/`（不跟着某篇文档走，因为一张图常被几篇引用），原始表格进
> `refs/原始资料/`，脚本进 `scripts/`。

| 目录 | 内容 |
|---|---|
| [docs/](docs) | 全部文档，按主题分六类（01–06），见下表；截图在 [docs/figures/](docs/figures) |
| [scripts/](scripts) | 全部脚本，见下表 |
| [projects/](projects) | 代码、数据、产出物：`visualizer_ws/`（可视化 catkin 工作区）、`bags/`（转换后的 ROS 包，不入库）、`binding_reports/`、`我的改动.md`（对副本做过什么）。逐个目录干什么见 [projects/README.md](projects/README.md) |
| [refs/](refs) | [段钧珂交接/](refs/段钧珂交接)、[行车融合定位学习资料/](refs/行车融合定位学习资料)、[SenseautoViewer/](refs/SenseautoViewer-ubuntu2004-0.47.1-20251121)、[原始资料/](refs/原始资料) —— **只读基线，不修改** |
| `.build/` | Pangolin v0.6 源码与安装产物（用户目录，不污染系统） |

### 01-环境与工具（6 篇）

跑通环境、看懂数据要用的东西。**要动手时先看这一组。**

| 文档 | 内容 |
|---|---|
| [上手命令.md](docs/01-环境与工具/上手命令.md) | 本机已验证可执行的命令，按场景分节（含复测出包、可视化）；末尾附 A02-006 车辆号与三个 config 的解释 |
| [接手记录.md](docs/01-环境与工具/接手记录.md) | 接手全过程：段钧珂留下什么 → 环境怎么跑通（RSCL→ROS、可视化、各工具）→ 当天时间线、四个卡点、验证结果 |
| [bag话题字典.md](docs/01-环境与工具/bag话题字典.md) | 包里 79 个话题的类型、频率、归属与是否该看 |
| [道路id说明.md](docs/01-环境与工具/道路id说明.md) | 路网/路段/车道/车道线四层 id 的位拼接规则（实测反推） |
| [对比记录-2026-10-29.md](docs/01-环境与工具/对比记录-2026-10-29.md) | 新版与车端结果的定量对比：位姿 + 地图几何 |
| [可视化与标定.md](docs/01-环境与工具/可视化与标定.md) | 上篇：RViz 每处显示是谁发的，出问题先找谁；下篇：「mapless」为什么仍需车参与外参 |

### 02-接口与数据（2 篇）

字段是什么、从哪来、文档哪里写错了。**查字段看这一组。**

| 文档 | 内容 |
|---|---|
| [接口字段说明.md](docs/02-接口与数据/接口字段说明.md) | `scene_navi_map` 与 `road_semantics` 逐字段解读：19 个数组、三套红绿灯枚举、序号错位等 5 处文档缺陷 |
| [术语与推荐车道.md](docs/02-接口与数据/术语与推荐车道.md) | NOA / mapless / DLP / 组合导航的层级关系；推荐车道哪一步是导航给的、哪一步是 mapless 算的 |

### 03-问题分析（2 篇 + 2 个专题目录）

哪一条是谁的、卡在哪、我判断是什么。**接新问题时看这一组。**

| 文档 | 内容 |
|---|---|
| [董杰问题.md](docs/03-问题分析/董杰问题.md) | 两张原始表合订：上篇 M18-3 测试表（5 条责任 + 10 条根因指向 + 三个根因 + 版本时间线），下篇 M18/S31 集成缺陷表 64 条。**两套编号不通用**，篇首有对照说明 |
| [我的分析.md](docs/03-问题分析/我的分析.md) | 自己看包得出的四条判断（AD-01783 / 01815 / 01817 / 01798）+ 双黄线 22 条的四种归因 |
| [未解决问题统计/](docs/03-问题分析/未解决问题统计-2026-11-06/定位与mapless-未解决问题统计-2026-11-06.md) | S31 + M18 + L3 + L2.9 四表合并：定位/mapless 未解决 187 条，按 A–F 六类统计；含 187 条逐条明细（ID / 日期 / 状态 / 根因 / 对策 / bag） |
| [定位源对齐/](docs/03-问题分析/定位源对齐-2026-11-06/定位源作用时段可视化报告-2026-11-06.md) | 车号 901 遥测 3277 条：INS / 组合导航 / 里程计 / 融合位姿的作用时段、轨迹与偏差 |

### 04-总结与要求（3 篇）

| 文档 | 内容 |
|---|---|
| [foxglove可视化插件-需求说明书-2026-11-05.md](docs/04-总结与要求/foxglove可视化插件-需求说明书-2026-11-05.md) | 正式需求：绑定结论 R-01～R-10、判定规则、验收用例，附本机参考实现 |
| [foxglove可视化插件-中心线需求草案-2026-11-05.md](docs/04-总结与要求/foxglove可视化插件-中心线需求草案-2026-11-05.md) | **草案，未发出**：中心线按"现场分类"提（C-01 整图模式+覆盖率+中位差、C-02 跳变分类），C-03 逐段来源暂缓；附明天待办 |
| [好的分析与好的对策-2026-11-06.md](docs/04-总结与要求/好的分析与好的对策-2026-11-06.md) | 方法稿：分析六条标准、对策四元组（根因/改动/判据/验证包）、四档分档与结案口径；每条标准挂真实单号（AD-00918 / 01301 / 00238 / 00710 等），附三条单子的改写示范 |

> 第一天的原件只剩设计文档 PDF，在 [refs/行车融合定位学习资料/](refs/行车融合定位学习资料)；
> 同目录的 `第一天要求.md` / `说明.md` 已并入工作日志末尾的附录，
> 自己整理的笔记在 [docs/06-工作日志/第一天-学习笔记/](docs/06-工作日志/第一天-学习笔记/README.md)。

### 05-回归复测（1 篇）

长期任务：每版 maplesslm 拿一批问题包做复测。**要推进这项工作时看这一组。**

| 文档 | 内容 |
|---|---|
| [复测工作流.md](docs/05-回归复测/复测工作流.md) | 目标与任务拆解、案例库设计、五步流水线、三级评判；第十节是可直接照做的操作手册（装新版 → 出 fix 包），第十一节是 `00421` 复测案例 |

### 06-工作日志（1 篇 + 第一天的学习笔记）

**按天留痕**：每天干了什么、做到什么程度。具体结论都在上面各主题目录里，这里只记过程与结果。

| 文档 | 内容 |
|---|---|
| [工作日志.md](docs/06-工作日志/工作日志.md) | 第一天到第八天逐天记录（开头一张总表）；第四天后有"能力四个台阶"回看，文末是第 1～5 天任务原话附录 |

第一天的学习产出单独收在 `第一天-学习笔记/` 下——**它只服务第一天**，不跟 01–06 这些长期主题平级。
原件只剩设计文档 PDF，在 [refs/行车融合定位学习资料/](refs/行车融合定位学习资料)。

| 文档 | 内容 |
|---|---|
| [README](docs/06-工作日志/第一天-学习笔记/README.md) | 学习路线、"想查什么看哪篇"对照表 |
| [调研/轻图与基于轻图的自动驾驶系统架构.md](docs/06-工作日志/第一天-学习笔记/调研/轻图与基于轻图的自动驾驶系统架构.md) | 轻图是什么、基于轻图的系统架构（1 篇） |
| [学习/Socratic-自检全记录.md](docs/06-工作日志/第一天-学习笔记/学习/Socratic-自检全记录.md) | 自学过程六篇合一：骨架 → 自检答案 → 争议 → 拷问 → 答案 → 方法复盘 |
| [笔记/总览-地图与架构.md](docs/06-工作日志/第一天-学习笔记/笔记/总览-地图与架构.md) | 地图类型总览、定位建图总框图与边界、滤波还是优化、两条主线怎么交织 |
| [笔记/全局定位.md](docs/06-工作日志/第一天-学习笔记/笔记/全局定位.md) | 前端/后端、MSF、SMM、鲁棒 KF；INS 直通、DR、几何匹配 |
| [笔记/局部定位与建图.md](docs/06-工作日志/第一天-学习笔记/笔记/局部定位与建图.md) | ESKF/DR/伪观测、三个 Mapper、记忆建图、CNOP 与 EHR |
| [笔记/设计文档逐章笔记.md](docs/06-工作日志/第一天-学习笔记/笔记/设计文档逐章笔记.md) | 《5.7-2.11 行车融合定位详细设计文档 V4.0》逐章笔记 |
| [汇报/行车融合定位-讲解.md](docs/06-工作日志/第一天-学习笔记/汇报/行车融合定位-讲解.md) | 讲解稿 + 讲解提纲（上一轮汇报留的） |

### figures/

文档引用的截图（RViz 显示树、绑定结论三态、回放器、三路中心线对比、定位源时间线）。
各文档里用 `docs/figures/xxx.png` 引用；新增截图也放这里，不要建按天的子目录。

### 脚本（scripts/）

复测相关脚本（装新版 → 冒烟 → 出 `-fix` 包 → 判读）集中在
[scripts/retest/](scripts/retest/)，文件索引和流程见其 [README](scripts/retest/README.md)。

**跑模块 / 转包 / 看数据**

| 脚本 | 作用 |
|---|---|
| [update_maplesslm.sh](scripts/retest/install/update_maplesslm.sh) | 用 pkm 安装新版 maplesslm 到 `/opt/senseauto_active/`，需 sudo |
| [run_new_maplesslm_test.sh](scripts/retest/install/run_new_maplesslm_test.sh) | 回放 bag 并启动 maplesslm。用法：`bash run_new_maplesslm_test.sh <bag> [运行秒数]`，车辆号用 `VEHICLE_ID=A02-006` 覆盖 |
| [verify_maplesslm_outputs.sh](scripts/retest/install/verify_maplesslm_outputs.sh) | 边跑边录制输出话题，跑完打印各通道条数 |
| [check_maplesslm_outputs.sh](scripts/retest/install/check_maplesslm_outputs.sh) | 运行期间检查输出话题是否有数据 |
| [make_fix_bag.sh](scripts/retest/make_fix_bag.sh) | 用新版 maplesslm 重算一个包，产出"同输入、新输出"的 `-fix` 包 |
| [add_a02006_scheme.sh](scripts/retest/install/add_a02006_scheme.sh) | 给 `vehicle_list.yaml` 补 `A02-006: GAC_A02` 映射，需 sudo |
| [rscl2ros.sh](scripts/rscl2ros.sh) | rsclbag → ROS bag 转换（封装 `msg_transform`，自动处理 6 个环境坑） |
| [run_visualizer.sh](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer.sh) | 起 RViz 看 `scene_navi_map`（自动 roscore + 回放 + 节点） |
| [run_visualizer_player.sh](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer_player.sh) | 一键起"可视化节点 + RViz + 带进度条回放器" |

**分析 / 对比**

| 脚本 | 作用 |
|---|---|
| [bag_player_gui.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/bag_player_gui.py) | 带进度条的回放器：暂停/步进/调速/循环，显示包内时间与北京时间 |
| [extract_lane_context.py](scripts/retest/extract_lane_context.py) | 直接从 rsclbag 流式抽逐帧"自车上下文"表（不吃 ROS） |
| [compare_retest.py](scripts/retest/compare_retest.py) | 对比旧输出与新 fix 包的自车上下文，判定"这次重跑能不能用" |
| [analyze_laneline_jumps.py](scripts/analyze_laneline_jumps.py) | 分析车道线帧间跳动、是否横穿自车轨迹 |
| [compare_centerlines.py](scripts/compare_centerlines.py) | 三路中心线（maplessLM / 感知 / LDMap）横向偏差对比 |
| [compare_maps.py](scripts/retest/compare_maps.py) | 对比两个包的地图几何 |
| [compare_odom.py](scripts/retest/compare_odom.py) | 对比两个包的定位结果 |
| [compare_bag_channels.py](scripts/retest/compare_bag_channels.py) | 对比两个 rsclbag 的通道清单与各通道条数 |
| [map_census.py](scripts/map_census.py) | 对 `scene_navi_map` 做普查，可单包也可两包对比 |
| [binding_report.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/binding_report.py) | 喂 rsclbag 出「绑定状态报告」：概况 + 状态时间线 + 翻转点，附逐帧 CSV 和状态图（只复述 mapless 输出，不判对错） |
| [binding_report_chart.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/binding_report_chart.py) | 把逐帧 CSV 画成一张图：状态占比、状态时间线、地图里有无可绑要素；`binding_report.py --png` 会自动调它 |
| [merge_rsclbags.py](scripts/merge_rsclbags.py) | 用 `libad_bag_c` 直接归并两个 rsclbag（绕开 `rsclbag filter` 多输入丢帧） |
| [visualize_localization_sources.py](scripts/visualize_localization_sources.py) | 读 901 遥测 CSV，出定位源轨迹、作用时段时间线与偏差/时延证据三张图 |

## 版本管理

整个工作区是 git 仓库（2026-10-29 初始化）。入库的是文档、脚本、源码；`.build/`、`refs/段钧珂交接/`、`refs/SenseautoViewer-*/`、`projects/bags/`、catkin 编译产物、`dae/` 模型都在 `.gitignore` 里。

```bash
cd /home/dfyx/th_workspace && git status && git log --oneline
```

## 环境现状

| 项 | 状态 |
|---|---|
| maplesslm | `0.261102.1106+b0428d5.dirty`（`/opt/senseauto_active/senseauto-maplesslm`，2026-11-02 升级；旧版 `0.261029.0915+eb5b926.dirty` 保留可回滚） |
| 运行 DAG | `rscl_maplesslm_nop_sdmap.dag` |
| libpangolin.so | 本机原本缺失，已编译 v0.6 到 [.build/pangolin-install/lib/](.build/pangolin-install/lib) |
| `/tmp/logs` | 已 `chmod 777`，之前满屏 `Permission denied` 的问题消失 |
| `vehicle_list.yaml` | 已补 `A02-006: GAC_A02`（vendored 配置，模块更新后需重跑脚本） |

## 快速开始

```bash
# 1. 跑模块（默认 A02-006，跑完整 bag）
bash /home/dfyx/th_workspace/scripts/retest/install/run_new_maplesslm_test.sh \
  "/home/dfyx/下载/00004-car001.006.20261026173558_1793007358894233344.rsclbag"

# 2. 只跑 60 秒
bash /home/dfyx/th_workspace/scripts/retest/install/run_new_maplesslm_test.sh "" 60

# 3. 换车辆标定
VEHICLE_ID=A02-612 bash /home/dfyx/th_workspace/scripts/retest/install/run_new_maplesslm_test.sh "" 60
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

详见 [对比记录-2026-10-29.md（位姿部分）](docs/01-环境与工具/对比记录-2026-10-29.md#一位姿odom)

| 指标 | 结果 | 判读 |
|---|---|---|
| 弧长比（新/原） | 0.9995 | 尺度正确 |
| 速度剖面相关系数 | 1.0000 | 运动学完全对应 |
| 坐标系旋转 | -177.22° | 朝向约定差异，非方向错误 |
| 刚体对齐后残差 | 均值 1.81 m，max 5.33 m | 局部差异，无累积漂移 |
| `statusInfo` | GOOD 10809/10809 | 运行健康 |

### 地图几何（scene_navi_map）

详见 [对比记录-2026-10-29.md（地图几何部分）](docs/01-环境与工具/对比记录-2026-10-29.md#二地图几何scene_navi_map)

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
