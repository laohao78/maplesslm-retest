# 安装 / 升级 maplesslm

## 顺序

1. 确认安装包路径：默认取 `$MAPLESS_DL_DIR` 下最新的 `senseauto-maplesslm-*.tar.gz`。
2. 安装（需要 root；**命令交给用户执行，或逐条确认后再跑**）：

   ```bash
   sudo bash 02_工具与脚本/retest/install/update_maplesslm.sh            # 取最新包
   sudo bash 02_工具与脚本/retest/install/update_maplesslm.sh <tar.gz>   # 指定包
   ```

   - 依赖 `PKM_BIN`（默认自动找 `senseauto-pkm`）。
   - 只切 `senseauto-maplesslm` 软链，旧版本目录保留，可回滚。
3. **装完必须重跑车辆方案映射**（新模块自带的 `vehicle_list.yaml` 会覆盖 A02-006）：

   ```bash
   sudo bash 02_工具与脚本/retest/install/add_a02006_scheme.sh
   ```

   脚本会备份 yaml 到 `vehicle_list.yaml.bak.<时间>`。
4. 复核版本：

   ```bash
   bash 02_工具与脚本/retest/mapless_version.sh
   ```

   确认 active 已等于新版本。若没变，脚本会以退出码 2 提示。
5. 可选冒烟（会起模块、回放 60 s）：

   ```bash
   bash 02_工具与脚本/retest/install/run_new_maplesslm_test.sh "<包>" 60
   ```

## 回滚

```bash
sudo <PKM_BIN> active <旧版本目录名>
```

旧版本目录名即 `mapless_version.sh` 打印过的版本号，如 `0.261118.0958+83d834b.dirty`。

## 注意

- 不要把 sudo 密码写进任何文档、脚本或环境文件；需要时让用户自己输入。
- 安装后 `/tmp/logs` 可能变成 root 所有，导致模块刷 `fd_ == nullptr`；不影响结果，
  必要时 `sudo chmod 777 /tmp/logs`。
- 安装/升级属于对系统的改动：用户没点头就不要执行。
