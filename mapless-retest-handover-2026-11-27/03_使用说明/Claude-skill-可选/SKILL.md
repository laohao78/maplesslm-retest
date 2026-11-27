---
name: mapless-retest
description: 复测 maplesslm：把 .rsclbag 原包重放成 -fix 包、逐通道对比、扫点序/空中心线/错车道，并按模板出带版本号的报告；也覆盖三个离线缺陷报告（绑定结论、中线偏差、帧间连续性）。当用户提到复测、回归、出 fix 包、重放包、点序、折返、空中心线、错车道、centerline、绑定结论、中线偏差、连续性、装/升级 maplesslm 时使用。
---

# mapless 复测

> 交接包内的**可选**副本：仅在用 Claude Code 时有用。内容和 `03_使用说明/` 的文档重复，
> 两者不一致时以 `03_使用说明/` 与 `02_工具与脚本/retest/README.md` 为准。
> 本副本里的路径按交接包改写；要放回仓库，见下方第 2 段说明。

四条流，可单独跑也可串起来：

- **A 出 fix 包**：原包回放 → 新版重算 → 录成 `<原包>-fix-<版本短号>.rsclbag` → 与原包逐通道对比。
- **B 点序复测**：扫 `/maplesslm/scene_navi_map` 的 `centerPoints`，找相邻段夹角 >120° 的折返，出原包 vs fix 对比。
- **C 空中心线**：找「车道存在但 `centerPoints` 为空」的帧，合并成事件。
- **D 错车道**：LD 同 id 车道与 mapless 自车车道的窗口平均 |Δy|，>1.5 m 持续 ≥2 s 记一段偏移。

复测之外还有**三个离线缺陷报告**（①-B 绑定结论、②-B 中线偏差、②-C 帧间连续性）：
输入单个包，回答「包里发生了什么」，见 [references/three-reports.md](references/three-reports.md)。

脚本在 `<包根>/02_工具与脚本/retest/`（若把本目录拷进仓库使用，放在 `.claude/skills/mapless-retest/`，
并把命令里的 `02_工具与脚本/` 换回 `scripts/`、报告产物换回 `projects/`）。细节以 `02_工具与脚本/retest/README.md` 为准；两份不一致时以 README 为最新。

## 0. 开工前（每次都要做）

```bash
bash 02_工具与脚本/retest/mapless_version.sh     # active 版本、安装路径、最新安装包
command -v rsclbag rscl_channel mainboard python3
pgrep -af "rsclbag|mainboard|rscl_channel" # 有残留先确认，别和复测抢资源
df -h <包所在磁盘>                          # 出 fix 包要 ~1.5 倍原包大小的空间
```

- **版本不等于 `~/下载` 里最新安装包 → 不要开跑**。先问用户是否安装/升级，走
  [references/install.md](references/install.md)。装完必须重跑 `add_a02006_scheme.sh`。
- 只有用户明确说「就用旧版」时才 `ALLOW_OLD_VERSION=1`，并在报告里注明。
- 路径与本机不同时不用改脚本，用环境变量覆盖（见 [references/preflight.md](references/preflight.md)）。

## 1. 选流

| 用户要的 | 跑 |
|---|---|
| 用新版重算、出 fix 包、看通道差异 | A（[references/flow-a.md](references/flow-a.md)） |
| 点序、折返、中心线、`centerPoints` | B（[references/flow-b.md](references/flow-b.md)） |
| 空中心线、车道在但 `centerPoints` 为空、下游崩溃 | C（[references/flow-c.md](references/flow-c.md)） |
| 错车道、匹配错车道、车道偏移 | D（[references/flow-d.md](references/flow-d.md)） |
| 完整复测（A 的结果再验点序/空中心线/错车道） | 先 A，再对原包和 fix 包各跑 B、C、D |
| 绑定结论、红绿灯-停止线-车道绑没绑上 | [three-reports.md](references/three-reports.md) ①-B |
| 中线偏差、中心线贴着感知还是 LD | [three-reports.md](references/three-reports.md) ②-B |
| 连续性、帧间跳变、中心线抖不抖 | [three-reports.md](references/three-reports.md) ②-C |

## 2. A：出 fix 包

```bash
bash 02_工具与脚本/retest/make_fix_bag.sh "<原包.rsclbag>"
# 输出默认 <原包去掉 .rsclbag>-fix-<版本短号>.rsclbag
# 显式指定输出时写名字，不要带 .rsclbag
```

- 耗时约 190 s/包（回放 120 s 是硬下限）；用后台跑 + 日志，别在 2 s 超时里等。
- 包名里的车号与 `vehicle` 配置对不上时脚本会停下并要求 `VEHICLE_ID=...`，按提示给。
- 结束会打印逐通道对比；相机 encode 各少约 100 条、包边界各少 1 条属正常形态，
  其余通道数量应逐条一致。`DroppedCount` 应为 0。
- 产出包旁会写 `.provenance.txt`（版本、安装路径、输入包、耗时、回放倍速）。

## 3. B：点序复测

```bash
bash 02_工具与脚本/retest/check_centerline.sh "<包.rsclbag>"      # 默认 4 段分片，92–135 s
bash 02_工具与脚本/retest/check_centerline.sh "<包>" --whole      # 整包，154–238 s，只用于核对
```

- 默认分片；分片在包尾约 3 s 有截断风险，命中落在包尾 3 s 内会告警，此时按
  [references/flow-b.md](references/flow-b.md) 用 `--whole` 复核。
- CSV 与 `.provenance.txt` 默认写在 `<包目录>/maplesslm_run_logs/`。
- 判据与读法：折返 = 相邻段夹角 >120°；`rev_m` = 后撤距离；`retrace_m` = 重走长度。
  **长段、侧别不是点序结论**，不要混进结论。

## 4. C：空中心线检查

针对「车道在 `lanes` 里但 `centerPoints` 为空」导致下游崩溃。

```bash
bash 02_工具与脚本/retest/check_empty_centerline.sh "<包>"        # 默认 4 段分片，~2 min
bash 02_工具与脚本/retest/check_empty_centerline.sh "<包>" --whole # 整包核对
bash 02_工具与脚本/retest/check_empty_centerline.sh --batch "<目录>"  # 批量，原包/fix 各一行
```

- 判据：连续（间隔 ≤0.5 s）≥3 帧 `centerPoints` 为空才算事件；1–2 点短桩、
  边界线空、整帧 `lanes=0` 不算命中。
- 输出 `<包目录>/maplesslm_run_logs/empty_centerline_<包名>.tsv`，一行一个事件
  （lane_id、起止、时长、帧数、墙钟）。
- 原包和 fix 包要成对跑：fix 侧事件归零才算修复，原包基线记进报告。

## 5. D：错车道检测

```bash
bash 02_工具与脚本/retest/check_lane_match.sh "<包>"          # 事件表 + 曲线图，约 3 min/包
bash 02_工具与脚本/retest/check_lane_match.sh "<包>" --events /tmp/lm.tsv --png /tmp/lm.png
```

- 判据：LD 同 id 车道（按 lane.id 取、INS 摆进自车系）vs mapless 自车车道，
  ±10 m 每 2 m 插值相减；平均 \|Δy\| >1.5 m 且持续 ≥2 s 记一段（`TH`/`MIN_S` 可调）。
- **只报偏移段，不判对错**；换道时 `curLaneId` 会跳、横向差会短暂超阈，当前会误报，
  事件表要人工复核。判据阈值待用错车道类问题包校准。
- 细节见 [references/flow-d.md](references/flow-d.md)。

## 6. 三个离线缺陷报告（非复测）

输入单个包（原包或 fix 包均可），直接出缺陷报告；脚本在
`02_工具与脚本/reports/`，`python3 -I` 跑，不需要 source ROS：

| 报告 | 脚本 | 产物目录 |
|---|---|---|
| ①-B 绑定结论 | `binding_report.py` | `04_成果与报告/01_绑定结论/` |
| ②-B 中线偏差 | `centerline_report.py` | `04_成果与报告/02_中线偏差/<包名>/` |
| ②-C 帧间连续性 | `centerline_continuity.py` | `04_成果与报告/03_帧间连续性/<包名>/` |

- 跑之前 source 模块 env 并 `export LD_LIBRARY_PATH=/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH`
  （否则 numpy 崩在 `libgfortran.so.3`，见 troubleshooting）。
- 三份报告都**只复述输出、不判对错、不归因**；LD 一律按 `lane.id` 取，不看 `mapHeader` 时间戳。
- 回答「lane X 绑定情况」时筛逐帧 CSV 的 `cur_lane=X` 分段汇报，并说明「部分绑定」是哪一种
  （缺一侧 / nodeID 0:0）。
- 原包与 fix 包各跑一遍就是同一口径的 A/B 对照，文件名前缀写 `原跑` / `复测`。
- 命令、口径、判据、读法全部见 [references/three-reports.md](references/three-reports.md)。

## 7. 报告

默认写到 `<包目录>/reports/`，文件名带版本短号：

- A：`复测报告-<包号>-<版本短号>.md`
- B：`中心线点序复测报告-<包号>-<版本短号>.md`
- C：`空中心线复测报告-<包号>-<版本短号>.md`

必须包含「软件版本」表（复测软件、安装路径、数据来源、原包版本、扫描工具）；
B 报告必须给「原包 / fix」两列的行数、帧数、车道数、最大后撤/重走，并写明口径。
模板见 [references/report.md](references/report.md)。

## 8. 成本与批量

| 步骤 | 单包 |
|---|---|
| A 出 fix 包 | ~190 s |
| B 点序（分片） | 92–135 s |
| C 空中心线（分片） | ~110 s（整包 ~190 s） |
| 单包 A+B+C | 约 7 min |

批量（>1 包）先跟用户确认包清单和是否流水线（出第 N+1 包时扫第 N 包，约 3.5 min/包）。
日志按包分开写，别用一个日志互相覆盖。

## 9. 红线

- **sudo 密码、token 一律不写进任何文件、命令历史或报告**。需要 sudo 时把命令交给用户执行，
  或逐条确认后再跑；安装类命令必须先经用户同意。
- 不 `rm -rf`，不覆盖已有的 fix 包、CSV、报告；重跑换版本短号或加后缀。
- `PLAY_RATE>1` 只用于冒烟，正式结果一律 1 倍速（1.5/2 倍会掉输出）。
- 旧 CSV 若没有 `rev_m`/`retrace_m` 两列，只能报行数/车道，不得声称「亚米级」「无几何重复」。
- 结论不确定就写不确定；不要把长段、侧别算作点序错位。

## 参考

- [references/preflight.md](references/preflight.md) — 环境变量、换机器、版本闸门
- [references/install.md](references/install.md) — 装/升级 maplesslm、A02-006 映射、回滚
- [references/flow-a.md](references/flow-a.md) — 出 fix 包细节与对比判读
- [references/flow-b.md](references/flow-b.md) — 点序扫描、分片/整包、尾截断复核
- [references/flow-c.md](references/flow-c.md) — 空中心线：判据、事件表、A/B、批量
- [references/flow-d.md](references/flow-d.md) — 错车道：口径、判据、事件表、已知误报
- [references/three-reports.md](references/three-reports.md) — ①-B 绑定 / ②-B 中线偏差 / ②-C 连续性
- [references/report.md](references/report.md) — 报告模板与命名
- [references/troubleshooting.md](references/troubleshooting.md) — 已知坑
