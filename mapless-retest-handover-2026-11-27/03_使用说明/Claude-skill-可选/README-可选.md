# Claude skill（可选）

这是原来放在工作空间 `.claude/skills/mapless-retest/` 的 skill 副本，
**只对用 Claude Code 的人有用**。不用 Claude 的话整目录可以忽略。

## 它是什么

一份“让 Claude 按固定顺序跑复测”的说明：版本闸门、A/B/C 三条流、三份离线报告、
报告模板、已知坑。人的对等版本就是同级的 `03_使用说明/01-复测链路.md` 与
`02_三份离线报告.md`。

## 怎么用

- **在本交接包里直接读**：按 `SKILL.md` 的步骤把命令里的 `02_工具与脚本/` 当脚本目录即可；
- **放进仓库用**：把本目录拷到仓库的 `.claude/skills/mapless-retest/`，
  再把命令里的 `02_工具与脚本/retest/` 换回 `scripts/retest/`、
  `02_工具与脚本/reports/` 换回 `projects/visualizer_ws/src/mapless_scene_visualizer/scripts/`、
  `04_成果与报告/` 换回 `projects/`。

## 以谁为准

与 `03_使用说明/` 或 `02_工具与脚本/retest/README.md` 不一致时，**以后两者为准**。
skill 只是把这些内容组织成可执行的顺序，不引入新口径。
