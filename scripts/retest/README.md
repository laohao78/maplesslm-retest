# 复测相关脚本

从装新版到产出 `-fix` 包、再到判读结果，所有脚本都在这。
完整步骤、判定标准和踩过的坑见 [复测工作流](../../docs/05-回归复测/复测工作流.md)。

## 在别的电脑上跑（skill）

仓库自带 skill：`.claude/skills/mapless-retest/`。另一台电脑 clone 本仓库、装好 `rsclbag`
等工具链后，让 Claude 使用这个 skill，就能按同一套顺序跑 A/B 两条流并出报告，
不用照文档手工拼命令。报告默认写到包旁的 `reports/`。

脚本里不再写死用户名和仓库位置，默认值集中在 `retest_env.sh`，全部可用环境变量覆盖：

| 变量 | 默认 | 用途 |
|---|---|---|
| `SENSEAUTO_ACTIVE_ROOT` | `/opt/senseauto_active` | pkm 模块根目录 |
| `MAPLESS_ACTIVE_LINK` | `$SENSEAUTO_ACTIVE_ROOT/senseauto-maplesslm` | active 软链 |
| `MAPLESS_DL_DIR` | 登录用户的 `~/下载` | 安装包目录（sudo 下按 `SUDO_USER` 推） |
| `PANGOLIN_LIB` | `<仓库>/.build/pangolin-install/lib` | 启动模块的动态库路径 |
| `PKM_BIN` | PATH 里的 `senseauto-pkm`，否则 rscl_install 常见位置 | 安装工具 |

## 复测流（A/B 两条为主，C/D 为垂直测试）

| | A 主流复测 | B 点序复测（垂直测试） |
|---|---|---|
| 回答的问题 | 新版输出整体能不能用 | 中心线 `centerPoints` 点序有没有断 |
| 输入 | 原包 → `-fix` 包 | 原包（基线）或 `-fix` 包 |
| 工具 | `make_fix_bag.sh` → `compare_retest.py` / `compare_*` | `check_centerline.sh`（默认 4 段分片） |
| 判定 | 通道清单/条数、自车上下文表（车参、频率、mapType） | 折返 + `rev_m` / `retrace_m` |
| 单包成本 | 约 190 s（回放 120 s 是硬成本） | 整包约 3 min；4 段分片约 1.5 min |

两条主流程共用 fix 包：A 产出它，B 复用它；B 也可以直接扫原包取「改前」基线。

另有两条垂直测试，都复用 A 的 fix 包，也可直接扫原包取基线：

| | C 空中心线 | D 错车道 |
|---|---|---|
| 回答 | 车道在但 `centerPoints` 为空 | mapless 自车车道偏离 LD 同 id 车道 |
| 判据 | 连续（≤0.5 s）≥3 帧为空才算事件 | 窗口平均 \|Δy\| >1.5 m 且持续 ≥2 s |
| 工具 | `check_empty_centerline.sh` | `check_lane_match.sh` |
| 成本 | 约 110 s/包（分片） | 约 3 min/包 |
**点序流只判点序**——长段、侧别不在它的结论范围内。

三个离线缺陷报告（①-B 绑定结论 / ②-B 中线偏差 / ②-C 帧间连续性）**不属于复测流**：
输入单个包、回答「包里发生了什么」。命令与判据见
[skill 的 three-reports.md](../../.claude/skills/mapless-retest/references/three-reports.md)，
以可视化包的 README 为准。

### 时间构成

**A 出 fix 包（实测 190–191 s）**

| 阶段 | 耗时 | 说明 |
|---|---|---|
| 模块启动 | ~20 s | |
| 实时回放 + 录制 | **120 s** | 硬下限，1.5×/2× 回放会丢输出 |
| 相机通道合并 | ~39 s | |
| 逐通道对比 | ~17 s | 脚本自动调用 |
| 整理 / 拷贝 fix 包 | ~30 s | |

**B 点序扫描**：默认 4 段分片，fix 包 92–118 s、原包 135 s；整包 154–238 s。
成本在 echo 的节流——每帧约 100–145 ms，其中 ~70 ms 是 echo 按时间轴主动 sleep，
python 解析只占 26 ms（约 21%），CPU 闲置约 70%。加 CPU 没用，只能分片。

串行单包合计约 5 min（整包扫描时 20 包实测 6.3 min/包）；流水线（出包与扫描重叠）
瓶颈回落到 190 s/包，20 包约 65 min。详见
[中心线点序复测/README.md](../../docs/05-回归复测/中心线点序复测/README.md)。

### 0. 版本检查（每次复测前）

```bash
bash scripts/retest/mapless_version.sh          # 当前版本、安装路径、最新包
bash scripts/retest/mapless_version.sh --check  # 不是 ~/下载 里最新则退出码 2
```

`make_fix_bag.sh` 开跑前自动做这个检查：**当前装的不是最新的包时直接停止**，
避免又产出一批旧版结果；确认要用旧版时加 `ALLOW_OLD_VERSION=1`。

版本落在三个地方：

| 位置 | 内容 |
|---|---|
| fix 包名 | `<原包>-fix-<版本短号>.rsclbag`，短号是日期+构建号（`0.261118.1526+83d834b.dirty` → `261118.1526`） |
| 包旁 `<fix 包>.provenance.txt` | 完整版本、安装路径、原包、时长、回放倍速、车参 |
| CSV 旁 `<csv>.provenance.txt` | 扫描版本、模式/段数、数据来源包的版本、命中数 |

点序报告文件名带同一个短号（`…-023-261118.1526.md`），头部必须有「软件版本」表；
原包扫描没有生产版本，文件名只写「原包」，版本在头部说明。

### 1. 装新版（`install/`，需 sudo）

```bash
sudo bash scripts/retest/install/update_maplesslm.sh [包]   # 装到 /opt/senseauto_active/
sudo bash scripts/retest/install/add_a02006_scheme.sh       # 一次性：补 A02-006 的传感器 scheme
bash scripts/retest/install/run_new_maplesslm_test.sh "" 60 # 装完空跑冒烟
```

### 2. 主流复测（出 `-fix` 包）

```bash
bash scripts/retest/make_fix_bag.sh "<原包>"                      # M18，默认 A02-006
VEHICLE_ID=epai8-001 bash scripts/retest/make_fix_bag.sh "<原包>" # S31A
```

产物 `-fix-<版本短号>.rsclbag` 落在原包同目录；脚本最后自动跑逐通道对比和原包/fix 输出频率对比
（`compare_bag_channels.py` 由脚本自动调用，不用手动跑）。

判读：

```bash
# 新旧各抽一份自车上下文表，再对比（抓车参选错）
rscl_channel echo -b "<包>" /maplesslm/scene_navi_map 2>/dev/null \
  | python3 -I scripts/retest/extract_lane_context.py > /tmp/old.csv
python3 -I scripts/retest/compare_retest.py /tmp/old.csv /tmp/new.csv
```

### 3. 点序复测

```bash
# 默认：按时间切 4 段并行（92–135 s/包，结果与整包逐行一致）
bash scripts/retest/check_centerline.sh "<原包>"
bash scripts/retest/check_centerline.sh "<fix 包>"       # A/B：新版命中应显著变少

# 整包：核对用，或包尾几秒需要绝对完整（分片有约 3 s 尾部截断）
bash scripts/retest/check_centerline.sh "<包>" --whole

# 改段数
bash scripts/retest/check_centerline.sh "<包>" --shards 6
```

分片实测 1.4–1.7 倍（fix 包 156 → 92 s，原包 193 → 135 s），
详见 [分片并行验证](../../docs/05-回归复测/中心线点序复测/分片并行点序复测验证-023-261118.1526.md)。
默认把命中明细写到 `<包目录>/maplesslm_run_logs/centerline_<包名>.csv`。

#### 判据

对每条车道（`centerPoints` ≥4 点）逐帧检查：

| 标志 | 含义 | 是否点序 |
|---|---|---|
| `turn_>120` | 相邻两段方向夹角 >120°，方向掉头 | **是** |
| `rev_m` | 掉头那一段有多长，即「退了多少」（只在有 `turn` 时输出） | **是** |
| `retrace_m` | 退完之后继续画的线里，有多少米压在退之前画过的位置上（0.5 m 内） | **是** |
| `lane_vs_ego_>100` | `vehicleStateMnop.curLaneId` 那条车道首→尾方向与 yaw 差 >100° | **是**（20 包未出现） |
| `gap_XXm@k` | 第 k 点之前有一段 >5× 中位段长且 >3 m 的长段 | 否，采样稀疏 |
| `left_on_right` / `right_on_left` | 中点处左右线叉积符号反了，线 ID 绑错 | 否 |

`rev_m` 和 `retrace_m` 一起看才分得清两种折返：

| `rev_m` | `retrace_m` | 含义 |
|---|---|---|
| 25.5 m | 25.7 m | 后半段副本接在中段，同一段路画了两遍 |
| 0.5–1.0 m | 0.00 m | 点插错位置（或两个重合点），几何不重复 |

两个数缺一不可：若倒车段正好是整条线的最后一个点，`retrace_m` 会是 0 而 `rev_m` 仍是米级。

阈值依据：已量过的包（003、023）里，亚米级折返（≤1.00 m）和「副本接上」（≥19.8 m）
之间没有样本，所以不需要再用长段阈值去分级；`gap` 只表示采样稀疏。

#### 已知形态

`00562-M18011.008`，lane `177334275`，14:20:02：点 0–12 已是完整中心线，
点 13 从车道中段（x=51.69）重新起头，倒退 25.5 m，再走一遍后半段到终点 —— 表现为
`turn_180|gap_25.5m@13`，同帧相邻车道成片出现。
**不是整条倒序，是后半段副本接在了中段上。**

自车车道取的是 `vehicleStateMnop.curLaneId`，不是 `vehicleState.curLaneId`。

### 4. 空中心线检查（车道存在但 centerPoints 为空）

针对「中心线偶发存在空值导致下游崩溃」：车道出现在 `roadStructure.lanes`，
但 `centerPoints` 长度为 0，下游拿到空壳车道后 deref 崩溃。

```bash
# 单包，默认 4 段分片（~2 min/包）
bash scripts/retest/check_empty_centerline.sh "<包>"

# 整包核对
bash scripts/retest/check_empty_centerline.sh "<包>" --whole

# 批量：目录下所有 *.rsclbag（原包和 -fix 包各自成行）
bash scripts/retest/check_empty_centerline.sh --batch "<目录>"
```

输出：事件表 `<包目录>/maplesslm_run_logs/empty_centerline_<包名>.tsv`，
一行一个事件（lane_id、起止相对时间、时长、帧数、起止墙钟）。
判据：连续（间隔 ≤0.5 s）≥3 帧才算事件；1–2 点的短桩、边界线空、整帧 `lanes=0`
都不算命中。原包和 fix 包各扫一遍就是 A/B。

已确认案例：`00099-M1808.002.20261120174204`，lane `42346499`，
`17:42:55.290–17:43:24.330` 连续 562 帧（29.0 s）`centerPoints` 为空。

### 5. 错车道检测（流 D）

针对「左右转后匹配错车道」：LD 同 id 车道 vs mapless 自车车道，逐帧窗口平均 |Δy|。

```bash
# 单包；默认事件表与曲线图写到 <包目录>/maplesslm_run_logs/
bash scripts/retest/check_lane_match.sh "<包>"

# 指定产物位置
bash scripts/retest/check_lane_match.sh "<包>" --events /tmp/lane_match.tsv --png /tmp/lane_match.png
```

- 口径：自车车道取 `roadStructure.lanes` 中 x 跨 0 且 |y| 最小者；LD 按 `lane.id` 取，
  用该帧之前最近的 INS（lat/lon/yaw）从 GCJ-02 转到自车系；两条线在 x∈[−10,10] 每 2 m 插值相减。
- 判据：平均 |Δy| **>1.5 m** 且持续 **≥2 s** 记一段偏移（`TH` / `MIN_S` 可用环境变量调）。
- 输出：事件表（start/end/dur/mean/max/frames/lane）+ 曲线图（逐帧 |Δy| + 阈值 + 偏移段底色）。
- **已知局限**：换道时 `curLaneId` 会跳、横向差会短暂超阈，当前会误报；
  换道与错道尚未自动区分，事件表要人工复核（与 00262 的人工分析对照过一次）。
- 已在 00002 等包上跑通；判据阈值待用 6 个错车道包校准。

## 文件索引

| 文件 | 作用 |
|---|---|
| `mapless_version.sh` | 当前 mapless 版本、安装路径；`--check` 与最新安装包比对 |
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
| `check_centerline_order.py` | 流式判据脚本：解析 echo 文本流，输出命中 CSV |
| `check_centerline.sh` | 点序复测入口：默认 4 段分片，`--whole` 走整包 |
| `check_centerline_shard.sh` | 分片引擎：按时间切 N 段并行扫，合并去重后汇总（结果与整包逐行一致） |
| `summarize_centerline.py` | 汇总 CSV：点序命中、异常时段、车道清单；非点序标记单独计数 |
| `check_empty_centerline.sh` | 空中心线入口：单包 / `--whole` / `--batch <目录>`，默认 4 段分片 |
| `check_lane_match.sh` | 错车道入口（流 D）：事件表 + 曲线图；`check_lane_match.py` 判据、`lane_match_chart.py` 画图 |
| `check_empty_centerline.py` | 流式判据：输出「lane 存在但 centerPoints 为空」的命中行 |
| `summarize_empty_centerline.py` | 把命中行合并成事件（lane_id、起止、时长、帧数），过滤短命事件 |
