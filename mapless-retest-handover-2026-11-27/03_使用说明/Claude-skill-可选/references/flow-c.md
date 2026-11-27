# C：空中心线检查

针对问题：车道出现在 `roadStructure.lanes`，但 `centerPoints` 为空，
下游拿到「存在但没有点」的车道壳后 deref 崩溃。

## 判据

| 形态 | 算不算命中 |
|---|---|
| lane 在 `lanes` 里，`centerPoints` 长度 = 0，连续 ≥3 帧 | **算**（结论级） |
| 同上但 <3 帧（单帧抖动） | 不算，只计入「短命事件」 |
| `centerPoints` 只有 1–2 个点（短桩车道，如 lane 42346500，length 16 m） | 不算 |
| 左右边界线 `lineSegments` 为空 | 不算，另行统计 |
| 整帧 `lanes=0`（整张图空） | 不算，这是另一类故障 |
| 点在但全重合 / 坐标 NaN | 暂不判，后续可加 |

事件合并：同一 lane 相邻命中帧间隔 ≤ `GAP_NS`（默认 0.5 s）算连续；
断开的再起一个事件。`MIN_FRAMES` 默认 3。

## 命令

```bash
bash 02_工具与脚本/retest/check_empty_centerline.sh "<包>"           # 4 段分片，~110 s
bash 02_工具与脚本/retest/check_empty_centerline.sh "<包>" --whole    # 整包，~190 s
bash 02_工具与脚本/retest/check_empty_centerline.sh --batch "<目录>"  # 目录下所有 *.rsclbag
```

环境变量：`GAP_NS`、`MIN_FRAMES`、`OVERLAP_S`（分片重叠，默认 4）、
`KEEP_SHARDS=1`（保留中间分片包，排查用）。

## 输出

- 单包：`<包目录>/maplesslm_run_logs/empty_centerline_<包名>.tsv`
- 批量：`<目录>/maplesslm_run_logs/empty_centerline/summary.tsv`
  （bag / frames / events / longest_s / lane），每包另有同名 `.tsv` 事件表

事件表列：`lane_id  start_rel_ns  end_rel_ns  duration_s  frames  start_wall  end_wall`，
相对时间是相对包 `BeginTime`。

## A/B

```bash
bash 02_工具与脚本/retest/check_empty_centerline.sh "<原包>"   # 基线
bash 02_工具与脚本/retest/check_empty_centerline.sh "<fix>"    # 新版
```

判定：fix 侧事件数/最长时长归零或显著下降 = 修复；两边都出现同一 lane、同一时段 = 复现。
报告里必须给两列（原包 / fix），不能只报 fix。

## 已确认案例（2026-11-23）

`00099-M1808.002.20261120174204_1795167724974071552.rsclbag`

- lane `42346499`：`17:42:55.290–17:43:24.330`（包内 50.32–79.36 s）连续 562 帧
  `centerPoints` 为空，29.0 s；
- 其余时间该 lane 根本不在 `lanes` 里 —— 即「要么没有，要么空壳」；
- 日志报障时刻 `17:43:11.987` 落在该窗口内；
- 同帧 `lanes=23`、`centerPoints` 总计 1084，只有这一条为空；
- 相邻 lane `42346500` 全程 3 点（16 m 短桩），是正常形态，不是本问题。

## 耗时

| 方式 | 单包 |
|---|---|
| 4 段分片 | ~110 s（实测 00099：1m52s） |
| 整包 | ~190 s（实测 00099：3m10s） |

分片与整包结果逐帧一致（00099 两边都是 562 帧 / 1 事件 / 29.0 s）；
分片同样有包尾约 3 s 的 filter 截断风险，事件贴包尾时用 `--whole` 复核。
