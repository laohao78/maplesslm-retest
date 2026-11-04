# SceneNaviMap 红绿灯 RViz 可视化

节点为原生 C++（`traffic_light_visualizer_node`），直接订阅
`/maplesslm/scene_navi_map`，使用工作区内的 `scene_navimap` 消息包。输出为
`/traffic_light_visualizer/markers` (`visualization_msgs/MarkerArray`)。

地图车道线也由该 MarkerArray 绘制，不再显示 bag 中的车道线 PointCloud。中心线为绿色，
普通车道线根据协议显示为白色或黄色，墙、栏栅、路沿等道路边界显示为红色；虚线会按
2.0 米线段和 1.5 米间隔真实切分。

节点还直接订阅 `/perception/nv_cameras/road_geometry`，将感知车道线发布到
`/traffic_light_visualizer/perception_lane_markers`。工作区内的 `road_geometry` 消息包与 bag
中的消息 MD5 一致，使用原始 `worldPointsReproj`、`colorId`、`lanelineTypeId` 和
`edgeTypeId` 字段进行显示，不依赖 bag 中的空 `marker_results` 或派生 PointCloud。

## 三路输入与中心线分组

车道中心线有三家来源，回归时要能分开看，所以节点按输入分成三组发布，RViz 配置里
也是三个分组，组名就是数据责任人：

| 分组 | 订阅 | 输出话题 | 颜色 |
|---|---|---|---|
| maplessLM | `/maplesslm/scene_navi_map` | `centerline_mapless_markers` | 绿 `(0.05,1,0.12)` |
| 感知 | `/perception/nv_cameras/road_geometry` | `centerline_perception_markers` | 橙 `(1,0.55,0.05)` |
| LDMap | `/ehr/ldmap/centerline`（参数 `ldmap_centerline_topic`） | `centerline_ldmap_markers` | 青 `(0.10,0.85,1.0)` |

- maplessLM 中心线取 `lanes[].centerLocalPoints`（空则 `centerPoints`），强制压到 z=0；
- 感知中心线取 `roadGeometry.centerlineResults[].pointsBv`；
- LDMap 用的是设备侧从 `roadstruct/RoadStruct` 拆出来的中心线点云：`roadstruct` 消息包
  不在本工作区，且 `scene_navimap/RoadStruct` 的 md5 与 bag 里的对不上，不能直接订阅
  `/ehr/ldmap`。点云按顺序连成折线，相邻点水平距离超过 `centerline_jump_threshold`
  （默认 3.0 m）就断开另起一段，再按虚线参数切片。
- 三路都按 `centerline_dash_length` / `centerline_dash_gap` 画虚线，线宽 0.16 m。

## 编译与运行

```bash
cd /media/djk/Djk/yx_work/traffic_light_visualizer_ws
source /opt/ros/noetic/setup.bash
catkin_make
source devel/setup.bash
roslaunch scene_traffic_light_visualizer visualize.launch
```

只接在线话题、不播放 bag：

```bash
roslaunch scene_traffic_light_visualizer visualize.launch play_bag:=false
```

可配置参数：`~input_topic`、`~perception_topic`、`~ldmap_centerline_topic`、`~frame_id`、
`~centerline_jump_threshold`、`~flash_hz`、`~dark_alpha`、`~front_gap`、`~face_offset_sign`、
`~show_base_link_axes` 和 `~axes_length`。
默认绘制 `base_link` 红色 X、绿色 Y、蓝色 Z 坐标轴。

节点的全部运行参数统一写在 `config/visualizer.yaml`，`visualize.launch` 会将它加载到节点
私有命名空间。也可以使用另一份配置文件启动：

```bash
roslaunch scene_traffic_light_visualizer visualize.launch config_file:=/绝对路径/visualizer.yaml
```

本体车通过 YAML 默认使用包内可稳定渲染的原始 `dae/models/Audi_R8.dae`，通过
`MESH_RESOURCE` Marker 加载。可用 `ego_vehicle_mesh`、`ego_vehicle_mesh_scale` 和
`ego_vehicle_mesh_z` launch 参数更换模型、调整缩放及离地高度。

状态映射：3 绿、4 黄、5 红、6/7/8 分别为绿/黄/红闪，9 为暗灯。
Marker 使用消息的 `centroid` 和 `quaternion`，尺寸使用 `length/width/height`；默认坐标系为
bag 中其他可视化话题使用的 `base_link`。

灯型映射中，2 为圆灯，4/5/6 分别绘制左转/直行/右转箭头，7 为掉头箭头，
8/9/10 分别绘制左转+直行、左转+掉头、右转+直行组合形状。

## 交通标志覆盖范围

`TrafficSign.type` 的 0～109 全部按协议表解析。即使某个类型没有出现在当前 bag 中，
节点也会显示标志底板、ID 和协议名称，不会丢弃。限速、车道方向、禁停、限高/限重/限宽等
常见类型使用专用的程序化图案；其余类型目前使用通用底板作为兜底。图案由 RViz Marker
离线生成，不依赖网络图片。

代码统一遵循包内 `.clang-format`（Google 风格、2 空格缩进、100 列限制）。

灯面和箭头不会放在黑色灯壳中心，而是沿红绿灯局部 X 法向移动到灯壳前表面之外。
前移间隙由 `~front_gap` 控制（默认 0.10 m）；若某批数据的正面法向相反，可设置
`~face_offset_sign:=-1.0`。
