# visualizer_ws：mapless 场景可视化 catkin 工作区

ROS Noetic 工作区，用来把 bag 里的 `scene_navi_map`、感知车道线、LDMap 中心线画出来看。
干活的那个包 2026-11-09 从 `scene_traffic_light_visualizer` 改名为 `mapless_scene_visualizer`
——它现在管三路输入 + 功能①②，不只画红绿灯；节点名和话题名没改，理由见包 README 开头。
**怎么用、画的是什么，看包自己的 README**：
[`src/mapless_scene_visualizer/README.md`](src/mapless_scene_visualizer/README.md)。
这里只讲工作区层面的事：包里有什么、怎么编、哪些东西不入库。

## 三个包

| 包 | 版本 | 是什么 | 入 git |
|---|---|---|---|
| [`scene_navimap/`](src/scene_navimap/) | 2.0.8 | 从 rscl 消息转来的 ROS 消息定义：`SceneNaviMap`（车道、路段、红绿灯、停止线、交通牌…） | 是 |
| [`road_geometry/`](src/road_geometry/) | 0.1.0 | 感知侧消息定义：`RoadGeometryFrame`（`centerlineResults`、`laneLines`、`stopLines`…） | 是 |
| [`mapless_scene_visualizer/`](src/mapless_scene_visualizer/) | 0.1.0 | 干活的那个包：C++ 节点（功能① 结论播报）+ Python 功能脚本（功能② 中心线横向差）+ RViz 配置/插件 + 回放器工具 | 是（`dae/` 除外） |

消息包是**拷进来的副本**，不是从别处链接过来的：本地要能反序列化 bag，消息的 MD5 必须和
bag 里的对得上。`road_geometry` 与 bag 一致；`scene_navimap` 的 `RoadStruct` 与 bag 里的
MD5 对不上，所以 LD 中心线不能直接订阅 `/ehr/ldmap`，得用包里的 `prepare_viz_bag.py`
先离线转成派生点云——原因和取舍见包 README 的「三路输入与中心线分组」。

## 编译

```bash
cd /home/dfyx/th_workspace/projects/visualizer_ws
source /opt/ros/noetic/setup.bash
catkin_make
source devel/setup.bash
```

## 跑

```bash
# 一条命令：roscore + 回放 + 节点 + RViz（功能①②都在）
# 不带参数默认放 bags/original/00004…；传 "" 则只接在线话题、不回放
bash src/mapless_scene_visualizer/scripts/run_visualizer.sh [bag 路径]

# 或者自己拼，参数都在 yaml 里
roslaunch mapless_scene_visualizer visualize.launch bag_path:=/绝对路径/xxx.bag
```

launch 默认的 `bag_path` 指向 `../bags/maplesslm_out_check.000.bag`，而 `projects/bags/`
**不入库**——换机器后这个文件不存在，必须用 `bag_path:=` 指定本机的包。

## 目录与入库范围

| 路径 | 入 git | 说明 |
|---|---|---|
| `src/` | 是 | 三个包的源码 |
| `build/`、`devel/`、`install/` | 否 | `catkin_make` 产物，可随时重建 |
| `src/mapless_scene_visualizer/dae/` | 否 | 自车模型（88 MB），交接原件里有 |
| `src/mapless_scene_visualizer/scripts/__pycache__/` | 否 | Python 缓存 |

工作区里**不放数据包**。bag / rsclbag 一律放 `../../projects/bags/`（同样不入库）。

## 加东西的时候

- **加一个可视化功能**：新写 `scripts/feature3_*.py`，几何和画图函数直接用 `scripts/viz_common.py`，
  RViz 里加一个「功能③」分组，launch 里加一个 `with_feature3` 开关——
  包 README 的「功能地图」一节有表，照着编号走。
- **加一个消息包**：放到 `src/` 下，`catkin_make` 会自动带上。改名/加包后如果发现
  `catkin_make` 根本没编它，先看下面第 3 坑。
- **改 C++ 节点**：代码按包内 `.clang-format`（Google 风格、2 空格、100 列）。

## 三个坑（踩过，别再踩）

1. `visualize.launch` 会设全局 `use_sim_time=true`，launch 退出后这个参数**还留在 master 上**。
   之后单独 `rosrun` 功能节点会以为在用仿真时间，时钟不走、`Timer` 不触发，表现是"节点起来了但不出图"。
   单跑前先 `rosparam set /use_sim_time false`。
2. `viz_common.py` 是模块，不能放进 `catkin_install_python(PROGRAMS …)`——生成的 devel wrapper
   只是 `exec` 源文件的壳，被 `import` 时拿不到任何定义。要用 `install(FILES …)`，
   脚本里再按 `__file__` 把同目录插进 `sys.path`。
3. `build/CMakeCache.txt` 里可能留着 `CATKIN_WHITELIST_PACKAGES` 白名单。改名/加包后
   `catkin_make` 一声不响地跳过新包（`build/` 下连目录都不建），就是因为白名单里还是旧包名。
   清掉再编：`catkin_make -DCATKIN_WHITELIST_PACKAGES=""`。

更多改动记录见 [`../../我的改动.md`](../我的改动.md)。
