# th_workspace 工作区

行车融合定位的学习资料 + SenseAuto maplesslm 的**复测链路**：

- **跑模块**：本地装/升级 maplesslm，回放 rsclbag 出 `-fix` 包（同输入、新输出）；
- **出报告**：点序、空中心线、绑定结论、中线偏差、帧间连续性五类，都能一条命令出 md + CSV + PNG；
- **能带走**：整套流程收在 [`.claude/skills/mapless-retest/`](.claude/skills/mapless-retest/SKILL.md)，
  换一台电脑 clone + 装好 rsclbag 工具链即可照同一顺序跑。

## 目录结构

```
th_workspace/
├── README.md          ← 唯一入口
├── docs/              文档，按主题分 7 类（01–07）+ figures/
├── mapless-retest-handover-2026-11-27/  交接包快照（交付件；内容与 docs/07 同源）
├── scripts/           通用脚本；复测链路（A 出包 / B 点序 / C 空中心线 / D 错车道）全在 scripts/retest/
├── projects/          代码、数据、产出物（报告都在这里）
├── refs/              只读基线（交接材料、设计文档、厂家工具）
├── .claude/skills/    mapless-retest：复测与三份离线报告的可执行说明
└── .build/            Pangolin 编译产物
```

> 目录约定：**不按天建目录**。文档按主题进 `docs/0N-xxx/`，截图统一放 `docs/figures/`，
> 原始表格进 `refs/原始资料/`，脚本进 `scripts/`，跑包产出的报告进 `projects/`。

| 目录 | 内容 |
|---|---|
| [docs/](docs) | 全部文档，按主题分七类（01–06 主题 + [07 交接](docs/07-交接-2026-11-27/00-交接总览.md)），见下表；截图在 [docs/figures/](docs/figures)（20 张） |
| [scripts/](scripts) | 通用脚本 + [scripts/retest/](scripts/retest/)（17 个文件 + `install/` 5 个），见下文 |
| [projects/](projects) | 工程与产出物：`visualizer_ws/`、`bags/`（不入库）、`binding_reports/`、`centerline_reports/`、`continuity_reports/`、`localization_data/`、[我的改动.md](projects/我的改动.md)。逐个目录见 [projects/README.md](projects/README.md) |
| [refs/](refs) | [段钧珂交接/](refs/段钧珂交接)、[行车融合定位学习资料/](refs/行车融合定位学习资料)、[SenseautoViewer/](refs/SenseautoViewer-ubuntu2004-0.47.1-20251121)、[原始资料/](refs/原始资料) —— **只读基线，不修改** |
| [.claude/skills/mapless-retest/](.claude/skills/mapless-retest/SKILL.md) | 复测 skill：版本闸门、A/B/C 三条流、三份离线报告、报告模板、已知坑 |
| `.build/` | Pangolin v0.6 源码与安装产物（用户目录，不污染系统） |

## 按任务找入口

| 我要… | 去哪 |
|---|---|
| **刚接手这摊工作** | [docs/07-交接-2026-11-27/00-交接总览.md](docs/07-交接-2026-11-27/00-交接总览.md)（资产地图、待跟踪、隐性知识、演练脚本） |
| 复测一个新版本 / 出 fix 包 | [复测工作流 §十 操作手册](docs/05-回归复测/复测工作流.md)，或直接用 skill |
| 扫点序 / 空中心线 | [中心线点序复测/](docs/05-回归复测/中心线点序复测/)、[scripts/retest/README.md](scripts/retest/README.md) |
| 出绑定结论 / 中线偏差 / 连续性报告 | [skill 的 three-reports.md](.claude/skills/mapless-retest/references/three-reports.md)，口径以[可视化包 README](projects/visualizer_ws/src/mapless_scene_visualizer/README.md) 为准 |
| 查字段、查话题、查 id 规则 | `docs/02-接口与数据/`、`docs/01-环境与工具/` |
| 接手新问题 / 看历史结论 | `docs/03-问题分析/`、`docs/06-工作日志/` |
| 看懂定位/建图框架 | [行车融合定位框架](docs/04-总结与要求/行车融合定位框架-2026-11-13.md) |
| 想知道比交接原件改了什么 | [projects/我的改动.md](projects/我的改动.md) |

### 01-环境与工具（6 篇）

跑通环境、看懂数据要用的东西。**要动手时先看这一组。**

| 文档 | 内容 |
|---|---|
| [上手命令.md](docs/01-环境与工具/上手命令.md) | 本机已验证可执行的命令，按场景分节（含复测出包、可视化）；末尾附 A02-006 与三个 config 的解释 |
| [接手记录.md](docs/01-环境与工具/接手记录.md) | 接手全过程：段钧珂留下什么 → 环境怎么跑通 → 当天时间线、四个卡点、验证结果 |
| [bag话题字典.md](docs/01-环境与工具/bag话题字典.md) | 包里各话题的类型、频率、归属与是否该看 |
| [道路id说明.md](docs/01-环境与工具/道路id说明.md) | 路网/路段/车道/车道线四层 id 的位拼接规则（实测反推） |
| [对比记录-2026-10-29.md](docs/01-环境与工具/对比记录-2026-10-29.md) | 新版与车端结果的定量对比：位姿 + 地图几何 |
| [可视化与标定.md](docs/01-环境与工具/可视化与标定.md) | 上篇：RViz 每处显示是谁发的；下篇：「mapless」为什么仍需车参与外参 |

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
| [董杰问题.md](docs/03-问题分析/董杰问题.md) | 两张原始表合订：上篇 M18-3 测试表（5 条责任 + 10 条根因指向 + 三个根因 + 版本时间线），下篇 M18/S31 集成缺陷表 64 条。**两套编号不通用** |
| [我的分析.md](docs/03-问题分析/我的分析.md) | 自己看包得出的四条判断（AD-01783 / 01815 / 01817 / 01798）+ 双黄线 22 条的四种归因 |
| [未解决问题统计/](docs/03-问题分析/未解决问题统计-2026-11-06/定位与mapless-未解决问题统计-2026-11-06.md) | S31 + M18 + L3 + L2.9 四表合并：定位/mapless 未解决 187 条，按 A–F 六类统计 + 逐条明细 |
| [定位源对齐/](docs/03-问题分析/定位源对齐-2026-11-06/定位源作用时段可视化报告-2026-11-06.md) | 车号 901 遥测 3277 条：INS / 组合导航 / 里程计 / 融合位姿的作用时段、轨迹与偏差 |

### 04-总结与要求（4 篇）

| 文档 | 内容 |
|---|---|
| [foxglove可视化插件-需求说明书-2026-11-05.md](docs/04-总结与要求/foxglove可视化插件-需求说明书-2026-11-05.md) | 正式需求：绑定结论 R-01～R-10、判定规则、验收用例，附本机参考实现 |
| [foxglove可视化插件-中心线需求草案-2026-11-05.md](docs/04-总结与要求/foxglove可视化插件-中心线需求草案-2026-11-05.md) | **草案，未发出**：中心线按「现场分类」提（C-01 整图模式、C-02 跳变分类），C-03 逐段来源暂缓 |
| [行车融合定位框架-2026-11-13.md](docs/04-总结与要求/行车融合定位框架-2026-11-13.md) | 按设计文档 V4.0 重绘：整体软件框架（图 3.2-1）+ 全局前端/后端 + 局部定位 + 在线建图 + INS/DR/EHR 参与关系，mermaid 图 |
| [好的分析与好的对策-2026-11-06.md](docs/04-总结与要求/好的分析与好的对策-2026-11-06.md) | 方法稿：分析六条标准、对策四元组、四档分档与结案口径 |

### 05-回归复测（1 篇 + 1 个专题目录）

长期任务：每版 maplesslm 拿一批问题包做复测。**要推进这项工作时看这一组。**

| 文档 | 内容 |
|---|---|
| [复测工作流.md](docs/05-回归复测/复测工作流.md) | 目标与任务拆解、五步流水线、三级评判；§5.2 是 A 主流 + B 点序两条流与成本；§十是可直接照做的操作手册；§十一 `00421` 案例 |
| [中心线点序复测/](docs/05-回归复测/中心线点序复测/README.md) | 点序垂直测试：判据、分片/整包、成本拆解，7 份报告（023 原包 539 行 → 1526 fix 0 行；20 包批量） |

### 06-工作日志（按天留痕）

具体结论都在上面各主题目录里，这里只记过程与结果。

| 文档 | 内容 |
|---|---|
| [工作日志.md](docs/06-工作日志/工作日志.md) | 第一天到第八天逐天记录（开头一张总表），文末是第 1～5 天任务原话附录 |
| [第9-15天-总结/](docs/06-工作日志/第9-15天-总结/总结-第9-15天.md) | 七天原始日志 + 一页总结（报告、复测流、框架、两个现场专题、遗留） |
| [第14天-右转场景分析报告/](docs/06-工作日志/第14天-右转场景分析报告/右转场景分析报告-简易版-2026-11-17.md) | 右转后错车道 / 横加速度：分析报告、图表、录屏截图、杰哥正式稿 |
| [第16天.md](docs/06-工作日志/第16天.md) / [第17天.md](docs/06-工作日志/第17天.md) / [第18天.md](docs/06-工作日志/第18天.md) / [第19天.md](docs/06-工作日志/第19天.md) | 复测流程 skill 化、空中心线流、V1.27 准出报告等 |
| [第一天-学习笔记/](docs/06-工作日志/第一天-学习笔记/README.md) | 只服务第一天：学习路线、调研、Socratic 自检、六篇笔记、汇报稿 |

### 07-交接-2026-11-27（5 篇）

2026-11-27 交接给杰哥 / 后续接手人。**刚接手先看这里**。

| 文档 | 内容 |
|---|---|
| [00-交接总览](docs/07-交接-2026-11-27/00-交接总览.md) | 负责什么、现在能/不能做什么、D+1/D+3/D+7 路线、五条约定、联系人 |
| [01-资产地图](docs/07-交接-2026-11-27/01-资产地图.md) | 文档/脚本/报告逐项状态（活跃/参考/历史/待验/已废弃），含已废弃口径清单 |
| [02-未完成与待跟踪](docs/07-交接-2026-11-27/02-未完成与待跟踪.md) | 场景库、判据、故障码、V1.27 验证、点序/空中心线/00375/00262/00260、导航六类 |
| [03-只有我知道的事](docs/07-交接-2026-11-27/03-只有我知道的事.md) | 口径为什么这么定、数字何时不能引用、哪一层的判断口诀、环境坑、协作方式 |
| [04-演练脚本](docs/07-交接-2026-11-27/04-演练脚本.md) | 60 分钟实操 + 验收清单 + 常见失败对照；接手人亲手跑通才算交接完成 |

### figures/

文档引用的截图（RViz、回放器、定位源时间线等 20 张）。各文档里用 `docs/figures/xxx.png` 引用；
新增截图也放这里，不要建按天的子目录。

## 脚本

复测链路集中在 [scripts/retest/](scripts/retest/)，完整说明见其 [README](scripts/retest/README.md)
和 [复测工作流](docs/05-回归复测/复测工作流.md)。

### 复测（scripts/retest/）

| 脚本 | 作用 |
|---|---|
| [mapless_version.sh](scripts/retest/mapless_version.sh) | 当前版本 / 安装路径 / `~/下载` 里最新包；`--check` 不一致退出码 2 |
| [make_fix_bag.sh](scripts/retest/make_fix_bag.sh) | 回放原包 + 新版重算 → `-fix-<版本短号>.rsclbag`，结束自动逐通道对比、写 `provenance` |
| [check_centerline.sh](scripts/retest/check_centerline.sh) | 点序复测入口：默认 4 段分片（`--whole` 整包） |
| [check_empty_centerline.sh](scripts/retest/check_empty_centerline.sh) | 空中心线复测入口：单包 / `--whole` / `--batch <目录>` |
| [check_lane_match.sh](scripts/retest/check_lane_match.sh) | 错车道检测（流 D）：LD 同 id 车道 vs mapless 自车车道，出偏移事件表 + 曲线 |
| [compare_retest.py](scripts/retest/compare_retest.py) | 旧输出 vs fix 包的自车上下文对比，「这次重跑能不能用」 |
| [compare_bag_channels.py](scripts/retest/compare_bag_channels.py) | 两个 rsclbag 的通道清单与条数对比（`make_fix_bag.sh` 自动调） |
| [compare_maps.py](scripts/retest/compare_maps.py) / [compare_odom.py](scripts/retest/compare_odom.py) | 两包的地图几何 / 定位结果对比 |
| [extract_lane_context.py](scripts/retest/extract_lane_context.py) | 从 rsclbag 流式抽逐帧自车上下文表 |
| [retest_env.sh](scripts/retest/retest_env.sh) | 路径默认值（不写死用户名/仓库位置），被上面脚本 source |
| [install/](scripts/retest/install/) | `update_maplesslm.sh`（pkm 安装，需 sudo）、`add_a02006_scheme.sh`、`run_new_maplesslm_test.sh`、`verify_*` / `check_*` 冒烟脚本 |

### 离线报告与可视化

| 脚本 | 作用 |
|---|---|
| [binding_report.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/binding_report.py) | ①-B 绑定状态报告：每帧状态、时间线、RViz 逐字播报、翻转点 |
| [centerline_report.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/centerline_report.py) | ②-B 中线偏差报告：三组 ±10 m 窗口平均差 + 三组曲线 |
| [centerline_continuity.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/centerline_continuity.py) | ②-C 连续性报告：INS 搬运后帧间残差、平移/形状分解、LD 底噪、绿黄红 |
| [run_visualizer.sh](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer.sh) / [run_visualizer_player.sh](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/run_visualizer_player.sh) | 一键起 RViz（+ 带进度条回放器） |
| [bag_player_gui.py](projects/visualizer_ws/src/mapless_scene_visualizer/scripts/bag_player_gui.py) | 回放器：暂停/步进/调速/循环，顶栏播报①的绑定结论与②的中线偏差 |

### 通用分析

| 脚本 | 作用 |
|---|---|
| [rscl2ros.sh](scripts/rscl2ros.sh) | rsclbag → ROS bag（封装 `msg_transform`，自动处理 6 个环境坑） |
| [merge_rsclbags.py](scripts/merge_rsclbags.py) | 直接归并两个 rsclbag（绕开 `rsclbag filter` 多输入丢帧） |
| [analyze_laneline_jumps.py](scripts/analyze_laneline_jumps.py) | 车道线帧间跳动、是否横穿自车轨迹 |
| [compare_centerlines.py](scripts/compare_centerlines.py) | 三路中心线横向偏差对比（早期版本，现以 ②-B 为准） |
| [map_census.py](scripts/map_census.py) | `scene_navi_map` 普查，可单包或两包对比 |
| [visualize_localization_sources.py](scripts/visualize_localization_sources.py) | 901 遥测 CSV → 定位源轨迹、时间线、时延证据三张图 |

## projects/

| 目录 / 文件 | 入 git | 是什么 |
|---|---|---|
| [visualizer_ws/](projects/visualizer_ws/) | 是（`build/`、`devel/`、`dae/` 除外） | ROS Noetic catkin 工作区：可视化节点 + 三个离线报告脚本。见[包 README](projects/visualizer_ws/src/mapless_scene_visualizer/README.md) |
| [binding_reports/](projects/binding_reports/) | 是 | ①-B 报告（00356 / 00421 / 00219 / 00055，各 md + CSV + PNG） |
| [centerline_reports/](projects/centerline_reports/) | 是 | ②-B 报告，按包的完整文件名分文件夹，`原跑-*` / `复测-*` 各一套（00205、00375） |
| [continuity_reports/](projects/continuity_reports/) | 是 | ②-C 报告，同上（00375） |
| [bags/](projects/bags/) | **否** | 转好的 ROS 包 + 原始 rsclbag（约 15 G，换机器重放） |
| [localization_data/](projects/localization_data/) | **否** | 901 定位源遥测 CSV（52 M） |
| [smoke_test-tunnel_toolkit-2026-10-29/](projects/smoke_test-tunnel_toolkit-2026-10-29/) | 是 | 隧道工具包冒烟测试产出（不是隧道结论） |
| [noa3_centerline_gap-2026-10-30/](projects/noa3_centerline_gap-2026-10-30/) | 是 | 00346 中心线偏置两张图，无配套文字结论 |
| [我的改动.md](projects/我的改动.md) | 是 | 对交接副本做过的每一处改动：改了什么、为什么、怎么验证 |

## 版本管理

整个工作区是 git 仓库（2026-10-29 初始化），远端 `git@github.com:laohao78/maplesslm-retest.git`。

入库：文档、脚本、源码、跑包报告。不入库（`.gitignore`）：`.build/`、`refs/段钧珂交接/`、
`refs/SenseautoViewer-*/`、`projects/bags/`、`projects/localization_data/`、catkin 编译产物、
`dae/` 模型、`*.rsclbag` / `*.bag`、`*.webm` 录屏、`docs/**/*.xlsx`、大体积原始表。

```bash
cd /home/dfyx/th_workspace && git status && git log --oneline
```

## 环境现状（2026-11-24）

| 项 | 状态 |
|---|---|
| maplesslm | `0.261124.0838+4982d4e.dirty`，`/opt/senseauto_active/senseauto-maplesslm` → `/opt/senseauto/senseauto-maplesslm/active`（2026-11-24 装） |
| 版本闸门 | 复测前跑 `bash scripts/retest/mapless_version.sh --check`；不是最新就停，`ALLOW_OLD_VERSION=1` 才放行 |
| 运行 DAG | `rscl_maplesslm_nop_sdmap.dag` |
| libpangolin.so | 本机原本缺失，已编译 v0.6 到 [.build/pangolin-install/lib/](.build/pangolin-install/lib) |
| `/tmp/logs` | **root:root 775**（2026-11-24 起），普通用户不可写，会刷 `fd_ == nullptr`，不影响结果；需要时可 `sudo chmod 777 /tmp/logs` |
| `vehicle_list.yaml` | 已补 `A02-006: GAC_A02`；**每次装新版后要重跑 `add_a02006_scheme.sh`** |
| Python 读包 | source `env.bash` 后 `import numpy` 会崩在 `libgfortran.so.3`（新版 3rdparty 里旧 `liblapack.so.3` 抢先）；先 `export LD_LIBRARY_PATH=/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH` |

## 快速开始

```bash
cd /home/dfyx/th_workspace

# 0. 看当前版本是不是 ~/下载 里最新的
bash scripts/retest/mapless_version.sh --check

# 1. 出一个 fix 包（默认 M18 / A02-006；S31A 用 VEHICLE_ID=epai8-001）
bash scripts/retest/make_fix_bag.sh "<原包.rsclbag>"

# 2. 点序 / 空中心线扫 fix 包
bash scripts/retest/check_centerline.sh "<fix 包>" --whole
bash scripts/retest/check_empty_centerline.sh "<fix 包>"

# 3. 三份离线报告（需要先 source env + 前移系统库）
source /opt/senseauto_active/senseauto-config/launcher_resource/env/env.bash
export LD_LIBRARY_PATH=/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH
cd projects/visualizer_ws/src/mapless_scene_visualizer/scripts
python3 -I binding_report.py "<包>" --out /tmp/绑定.md --csv /tmp/绑定.csv --png /tmp/绑定.png
```

脚本内部已处理的关键点：先 source `env.bash`、再把 pangolin 目录放到 `LD_LIBRARY_PATH` 最前；
回放时用 `--excluded` 屏蔽包里的 `/localization/odomstate_info`、`/maplesslm/scene_navi_map*`，强制模块自己算；
回放倍速只能是 1（1.5×/2× 会掉输出）。细节见 [复测工作流 §十](docs/05-回归复测/复测工作流.md)。

## 话题速查

| 话题 | 含义 |
|---|---|
| `/localization/odomstate_info` | **局部定位输出**（DR：IMU + 轮速 ESKF，~100 Hz），mapless 前端把它当预测的控制输入；不是全局融合结果 |
| `/sensor/ins_location` | INS 位姿（经纬度 + 本地 x/y/z），全局定位前端的观测输入 |
| `/maplesslm/scene_navi_map` | 融合后的场景导航图（LD + 在线建图，mapType 8） |
| `/maplesslm/scene_navi_map_online` | 纯在线建图（mapType 5） |
| `/ehr/ldmap`、`/ehr/sdmap` | EHR 下发的 LD / SD 地图（各 1 Hz） |
| `/amap/nav_realtime/info`、`/amap/nav_route/info` | 导航实时指引 / 路线（指引信息，不含位姿） |

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 启动即 `libpangolin.so: cannot open shared object file` | 本机无 Pangolin | `LD_LIBRARY_PATH` 加 `.build/pangolin-install/lib` |
| `Load localization/ins_names failed` → init 失败 | 车辆号不在 `vehicle_list.yaml` | 跑 `add_a02006_scheme.sh` 或换车参 |
| `Node name duplication!` | 上次进程没死透（框架忽略 SIGTERM） | `pkill -9 -f rscl-maplesslm_wrapper` |
| 满屏 `write /tmp/logs/... failed` | `/tmp/logs` 是 root 的 | `sudo chmod 777 /tmp/logs`；不影响结果 |
| `import numpy` 报 `libgfortran.so.3` | 3rdparty 旧 `liblapack.so.3` 抢先 | `export LD_LIBRARY_PATH=/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH` |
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

## 附录：2026-10-29 端到端验证（历史）

旧版 `0.261029.0915` 跑 120 s 并与原包定量对比，结论是 A02-006 标定可用于离线回放与验证：

- 位姿：弧长比 0.9995，速度剖面相关 1.0000，刚体对齐残差均值 1.81 m / max 5.33 m，`statusInfo` GOOD 10809/10809；
- 地图几何：逐帧中位点偏差 0.110 m（max 0.341 m），≤0.5 m 占 87.6%，双方向对称。

详见 [对比记录-2026-10-29.md](docs/01-环境与工具/对比记录-2026-10-29.md)。

**仍待验证**：弯道/隧道/匝道场景、绝对精度（需 RTK 真值算 APE）、地图属性逐项对比。
