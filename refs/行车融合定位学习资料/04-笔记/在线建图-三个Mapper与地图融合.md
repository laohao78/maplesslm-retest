# 在线建图：Road / Object / Route 三个 Mapper 与地图融合

**来源**：《5.7-2.11 行车融合定位详细设计文档 V4.0》3.2 / 3.5.4
**配套**：[详细设计笔记](5.7-2.11行车融合定位-笔记.md) · [定位与建图-两条主线如何交织](定位与建图-两条主线如何交织.md) · [CNOP 策略切换与 EHR 职责](CNOP策略切换与EHR职责.md)

> **一句话：RoadMapper 画地面元素，ObjectMapper 标交通物体，RouteMapper 连道路拓扑，MapFusion 把多源地图对齐融合成 `SceneNaviMap`，MapManager 是数据总线。**

在线建图不是“建一张全局地图”，而是“当前场景的局部结构化地图工厂”。

---

## 1. 总体数据流

```text
感知几何 + OdomState + 历史地图
        │
        ▼
   RoadMapper ──▶ 车道线/停止线/斑马线/箭头/路沿/自由空间
        │
感知语义 + OdomState + 历史目标
        │
        ▼
   ObjectMapper ──▶ 红绿灯/交通牌/杆件
        │
道路元素 + 物体 + SDMap/LDMap + NavState
        │
        ▼
   RouteMapper ──▶ 车道/路段/前后继/分合流拓扑
        │
        ▼
   MapManager（数据整合）
        │
        ▼
   MapFusion（预处理/SDMap融合/线对齐/属性更新/地图切换）
        │
        ▼
   SceneNaviMap ──▶ 规控/预测
```

---

## 2. 三个 Mapper 各管什么

| Mapper | 中文 | 管什么 | 关键输入 | 关键输出 |
| --- | --- | --- | --- | --- |
| **RoadMapper** | 路面/地面元素建图 | 车道线、停止线、斑马线、路面箭头、路沿、减速带、自由空间 | 感知几何、`OdomState`、历史地图 | 车道线表、道路标识表、自由空间 |
| **ObjectMapper** | 物体建图 | 红绿灯、交通牌、杆件等静态交通物体 | 感知语义、`OdomState`、历史目标 | 物体位置、属性、状态 |
| **RouteMapper** | 拓扑建图 | 车道连接、路段、前后继、分合流 | `OdomState`/`NavState`、道路元素、SDMap | `RoadStructure`（语义 + 路径 + 拓扑） |

一句话区分：

- **RoadMapper 管“地上有什么”**；
- **ObjectMapper 管“空中/路侧有什么物体”**；
- **RouteMapper 管“这些元素怎么连成可行驶的路”**。

---

## 3. RoadMapper：画地面元素

### 3.1 子模块

- `LaneLineMapping`：车道线；
- `RoadObjectMapping`：停止线、斑马线、箭头、减速带等道路目标；
- `FreeSpaceMapping`：自由空间。

### 3.2 流程

```text
AddPerceptionGeometryData
  → InitMappingImpl
  → GroundObjectReconstruction
  → 并行：RoadMarker / StopLine / Crosswalk / SpeedBump 重建
  → GetAssociationData（感知与历史地图关联）
  → SmoothObject（滤波平滑）
  → EraseRemoteElement（删除远处元素）
  → ComputeRoadStructure（转 RoadStructure）
```

### 3.3 关键点

- 输入是**感知几何**，不是语义分类结果；
- `OdomState` 给感知数据赋予空间基准；
- 历史地图用于关联、更新、平滑；
- 输出通过 `MapManager` 流转，不是直接给规控。

---

## 4. ObjectMapper：标交通物体

### 4.1 子模块

- `ObjectInitializer`：目标初始化；
- `ObjectFusion`：多帧融合；
- `ObjectOptimizer`：优化，包含 **BA**；
- `CameraModel`：图像空间到世界空间的转换。

### 4.2 流程

```text
感知语义数据
  → ObjectInitializer（历史地图 + 感知，初始化目标）
  → ObjectFusion（多帧匹配与融合）
  → ObjectOptimizer（BA 优化）
  → RemoveObject（按时间/空间阈值移除无效目标）
  → 红绿灯状态校验
```

### 4.3 关键点

- 处理的是**静态交通物体**，不是动态障碍物；
- 多帧融合解决“同一红绿灯被多次检测”；
- BA 优化提升物体位置精度；
- 输出物体的位置、属性、状态。

> 这里的 BA 是**物体建图的 BA**，不是全局定位的因子图优化。

---

## 5. RouteMapper：连道路拓扑

### 5.1 子模块

- `RouteCut`：更新道路拓扑；
- `AssociateObject`：把停止线、斑马线等元素关联到路径。

### 5.2 流程

```text
UpdateMap
  → 是否需要重建？
      ├─ 否 → AssociateProcess
      └─ 是 → RouteCut
                → DetectCutPoint
                   （GetFrontLines / DetectQuantityPt /
                     DetectSplitMergePt / UnifiedUpdate /
                     GroupAndRefineCutInfos）
                → CreateTopoRelation
                   （Reset old route msg / CreateSectionTree /
                     BuildSectionsTopo / DestroySectionTree）
  → AssociateProcess
```

### 5.3 关键点

- 有 SDMap：转到车辆坐标系，用 SDMap 构建拓扑；
- 无 SDMap：基于实时感知生成；
- 支持新旧地图融合策略切换；
- 单次超过 **70ms** 输出告警；
- 输出 `RoadStructure`：语义地图 + 路径地图 + 拓扑。

### 5.4 RouteMapper 不是路径规划

它构建的是**道路/车道拓扑**，告诉下游“车道怎么连、哪里分合流”；不是“从 A 到 B 怎么走”的导航规划。

---

## 6. 地图融合：把三条产线合成一张图

`MapFusion` 在三个 Mapper 之后，做五件事：

| 步骤 | 作用 |
| --- | --- |
| **地图预处理** | 坐标/时间归一化、数据清洗、格式整理 |
| **SDMap 融合** | 用 SDMap 的道路级先验补全/约束路径与拓扑 |
| **线对齐** | 把感知车道线与地图车道线对齐，修正几何偏差 |
| **属性更新** | 更新车道、道路元素、交通物体的属性 |
| **地图切换** | 新旧地图/不同地图源切换 |

此外，LDMap 与在线地图还有两种 CNOP 策略：

- **重 LD**：以 LDMap 为基础，在线结果修正；
- **重感知**：以感知结果为核心，LDMap 仅作参考。

由 `Perception Line check` 和 `Scene Check` 决定侧重哪一边。

### 6.1 MapFusion 不是简单叠加

它不是把 Road/Object/Route 的结果直接拼在一起，而是：

- 先对齐坐标系和时间戳；
- 再处理冲突（同一条车道线有两个来源）；
- 再补全缺失（SDMap 给拓扑，感知给细节）；
- 最后打包成下游能直接用的结构。

---

## 7. MapManager 和最终输出

`MapManager` 是数据总线/仓库：

- RoadMapper、ObjectMapper、RouteMapper 都从它读历史地图；
- 处理完再写回；
- `ComputeRoadStructure` 把元素转成 `RoadStructure`；
- 最终交给 `MapFusion`。

最终输出 `SceneNaviMap` 包含三部分：

| 组成 | 内容 |
| --- | --- |
| **语义地图数据** | 车道线、路沿等几何元素的语义信息 |
| **路径地图数据** | 车道、路段、前后继、分合流拓扑 |
| **地图头信息** | 时间戳、坐标系类型等元数据 |

---

## 8. 它们用的都是 OdomState 吗？

**不全是。**

| 模块 | `OdomState` | `NavState` | 其他输入 |
| --- | --- | --- | --- |
| **RoadMapper** | ✅ | ❌ | 感知几何、历史地图 |
| **ObjectMapper** | ✅ | ❌ | 感知语义、历史目标 |
| **RouteMapper** | ✅ | ✅ | 道路元素、SDMap |
| **MapFusion** | 文档未列 | 文档未列 | Mapper 结果、SDMap/LDMap |
| **MapManager** | ❌ | ❌ | 地图数据流转 |

### 8.1 RoadMapper / ObjectMapper：局部建图，OdomState 够用

它们做的是当前场景的局部元素建图：

- 把感知到的车道线、停止线、红绿灯放到统一坐标系；
- 用 `OdomState` 查询每个感知帧对应的位姿；
- 再和历史地图做关联、融合、平滑。

所以它们主要需要**局部连续位姿**，`OdomState` 就够。

### 8.2 RouteMapper：要建全局拓扑，所以还要 NavState

RouteMapper 不只是画元素，它要：

- 构建车道/路段的前后继、分合流；
- 有 SDMap 时，把 SDMap 转到车辆坐标系后建拓扑；
- 关联道路元素与路径。

这些需要**全局导航状态**，所以输入是：

```text
OdomState + NavState + 道路元素 + SDMap
```

### 8.3 MapFusion：处理“已经整理好的地图”，不直接吃位姿

MapFusion 的输入是各 Mapper 和 MapManager 整理后的地图数据：

```text
地图预处理 → SDMap 融合 → 线对齐 → 属性更新 → 地图切换
```

文档没有把 `OdomState` 列为它的直接输入。它更多是在**地图层**做对齐和融合，而不是在感知层做坐标变换。

> 注意：这是按文档的输入列表判断；如果代码里 MapFusion 间接用了位姿或地图头信息，属于实现细节，需要查代码。

### 8.4 一句话

> **Road/Object 用局部 `OdomState` 建元素；Route 用 `OdomState + NavState` 建全局拓扑；MapFusion 不直接吃位姿，而是融合已经建好的地图数据。**

---

## 9. 一张表记住三个 Mapper

| 问题 | 谁回答 |
| --- | --- |
| 路上有哪些车道线、停止线、斑马线、箭头？ | **RoadMapper** |
| 红绿灯、交通牌、杆件在哪里？ | **ObjectMapper** |
| 这些车道怎么连、哪里分合流？ | **RouteMapper** |
| 多源地图怎么对齐、融合、切换？ | **MapFusion** |
| 数据存在哪、怎么流转？ | **MapManager** |

---

## 10. 常见误解

| 误解 | 正确理解 |
| --- | --- |
| RoadMapper 只建车道线 | 还包括停止线、斑马线、箭头、路沿、减速带、自由空间 |
| ObjectMapper 跟踪动态障碍物 | 它建的是静态交通物体地图 |
| RouteMapper 是做路径规划 | 它建的是道路拓扑，规划是下游的事 |
| MapFusion 就是简单叠加 | 还要预处理、对齐、属性更新、地图切换 |
| 三个 Mapper 必须严格串行 | 逻辑上有依赖，Road/Object 可相对独立，Route 依赖道路元素 |
| `SceneNaviMap` 是可视化图 | 它是给规控/预测的结构化地图 |

---

## 11. 文档缺口与待确认

1. 在线建图各 Mapper 的精确运行频率，文档没有像全局定位那样给出明确数字。
2. MapFusion 的线对齐算法细节未展开。
3. CNOP 策略切换的具体阈值、迟滞、状态机未展开。
4. `RoadObjectMapping` 与 `ObjectMapper` 在“交通牌/道路目标”上的口径是否有重叠，需结合代码确认。
5. MapFusion 是否直接或间接使用位姿，文档输入列表未写明。
6. 记忆地图与在线地图融合的具体接口和优先级未展开。
7. `RouteMapper` 的“新旧地图融合策略”具体指新旧地图版本还是新旧策略，原文不够明确。

---

## 12. 自测

1. RoadMapper、ObjectMapper、RouteMapper 各自解决什么问题？
2. 为什么说 RouteMapper 不是路径规划？
3. MapFusion 做了哪五件事？为什么不是简单叠加？
4. `MapManager` 是 Mapper 吗？它的作用是什么？
5. 为什么 RoadMapper/ObjectMapper 只需要 `OdomState`，RouteMapper 还要 `NavState`？
6. MapFusion 按文档为什么不直接吃 `OdomState`？
7. `SceneNaviMap` 由哪三部分组成？
8. 三个 Mapper 中，哪一个负责红绿灯和交通牌？哪一个负责车道连接？
