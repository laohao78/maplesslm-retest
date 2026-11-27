# 环境与版本检查

## 路径默认值（换机器只改环境变量）

所有复测脚本都 source `02_工具与脚本/retest/retest_env.sh`，默认值如下：

| 变量 | 默认 | 说明 |
|---|---|---|
| `SENSEAUTO_ACTIVE_ROOT` | `/opt/senseauto_active` | pkm 安装的模块根目录 |
| `MAPLESS_ACTIVE_LINK` | `$SENSEAUTO_ACTIVE_ROOT/senseauto-maplesslm` | active 软链 |
| `MAPLESS_DL_DIR` | 登录用户的 `~/下载` | 安装包目录（sudo 下自动按 `SUDO_USER` 推） |
| `PANGOLIN_LIB` | `<仓库>/.build/pangolin-install/lib` | 启动模块时的动态库路径 |
| `PKM_BIN` | PATH 里的 `senseauto-pkm`，否则 `~/rscl_install-V1.0_x86/...` | 安装工具 |

临时覆盖示例：

```bash
MAPLESS_DL_DIR=/data/软件包 bash 02_工具与脚本/retest/mapless_version.sh
PANGOLIN_LIB=/opt/pangolin/lib bash 02_工具与脚本/retest/make_fix_bag.sh "<包>"
```

sudo 不继承普通环境变量。需要时把赋值写在 sudo 后面：

```bash
sudo MAPLESS_DL_DIR=/data/软件包 bash 02_工具与脚本/retest/install/update_maplesslm.sh
```

## 版本闸门

```bash
bash 02_工具与脚本/retest/mapless_version.sh          # 人看
bash 02_工具与脚本/retest/mapless_version.sh --check  # 不一致退出码 2
```

- active 必须等于 `MAPLESS_DL_DIR` 里最新的 `senseauto-maplesslm-*.tar.gz`。
- 不一致时：先问用户要不要装；不要默默继续。
- 只有用户明确要求用旧版，才在命令前加 `ALLOW_OLD_VERSION=1`，并在报告「数据来源」写明。
- 版本短号规则：`0.261118.1526+83d834b.dirty` → `261118.1526`（去掉前导 `0.`，截到 `+`）。

## 其他前置检查

- `rsclbag`、`rscl_channel`、`mainboard`、`python3` 都在 PATH。
- `pgrep -af "rsclbag|mainboard|rscl_channel"` 无残留；有则先问用户，可能正在跑别的复测。
- 出 fix 包需要目标磁盘 ≥ 原包 1.5 倍空间；临时文件默认先写 `/tmp`（`STAGE_DIR`）。
- 相机缓存默认 `/tmp/maplesslm_cam_cache`，可复用；不要清理别人正在写的缓存。
