# 顺天 · 发布与版本卫生（RELEASE.md）

更新：2026-12-15 · 换机迁移后（wisdom-ubuntu / 192.168.3.64）

## 1. 仓库与 remote（四仓）

| 仓 | 路径 | HEAD | remote (mirror) | tag |
|---|---|---|---|---|
| engines（七包） | ~/项目/shuntian/engines | b9d7c9d | /run/media/wisdom/500G/git-mirrors/engines.git | baseline-20261201 |
| engine（母仓） | ~/项目/shuntian/engine | 4aeb047 | /run/media/wisdom/500G/git-mirrors/engine.git | baseline-20261201 |
| ziping（子平） | ~/项目/shuntian/ziping | d7818a6 | /run/media/wisdom/500G/git-mirrors/ziping.git | baseline-20261201 |
| shuntian-products（产品层） | ~/项目/shuntian/shuntian-products | bdb79d2 | /run/media/wisdom/500G/git-mirrors/shuntian-products.git | baseline-20261201 |

所有 remote 仅指向本地 bare 镜像，无外部托管/云账号。

2026-12-15 迁移变更：项目根目录由 `/run/media/dpx/.../shuntian` 改为 `~/项目/shuntian`；镜像盘由 `/data/500G` 改为 `/run/media/wisdom/500G`（sdc1）；四仓 remote 已改指新路径。

## 2. 常用命令

```bash
# 验证 tag
git -C <repo> describe --tags
git -C <repo> rev-parse baseline-20261201

# 推送更新到本地镜像
git -C <repo> push mirror main
git -C <repo> push mirror --tags

# 一键发布检查
ENGINES_ROOT=$HOME/项目/shuntian/engines \
  bash $HOME/项目/shuntian/shuntian-products/platform/scripts/release_check.sh

# 运行时重建（换机/迁移后，.venv 不入 git 不入备份）
ENGINES_ROOT=$HOME/项目/shuntian/engines \
  bash $HOME/项目/shuntian/shuntian-products/platform/deploy/bootstrap-runtime.sh

# 安装/更新 systemd 服务（网关 127.0.0.1:8710 / A 站 0.0.0.0:8711）
ENGINES_ROOT=$HOME/项目/shuntian/engines \
  bash $HOME/项目/shuntian/shuntian-products/platform/deploy/install-services.sh
```

## 3. 回滚方式

- 代码回滚：`git -C <repo> checkout baseline-20261201`（只读）或新建分支 `git checkout -b rollback-<date> baseline-20261201`。
- 镜像恢复：`git clone /run/media/wisdom/500G/git-mirrors/<name>.git <dest>`。
- rsync 快照：/run/media/wisdom/500G/backups/pre-hardware-20261204（唯一含 content/qa 的全量快照，不含 .venv/node_modules）。
- 严禁 rebase/reset/force push；如需回退用 revert 提交。

## 4. CI / 发布检查单

脚本：platform/scripts/release_check.sh（手动一键，不接外部 CI）。
步骤：七包 verify_all → 母仓 verify_engines → ziping pytest + final_gate → gateway 测试 → product-a 静态校验。

## 5. .gitignore 要点

- ziping：data/、archive/、.venv/、__pycache__/、*.pyc、生成 dumps (scripts/_*.json, *_output.csv)。
- products：node_modules、.pytest_cache、__pycache__、生成物。
- engines/engine：沿用已有 ignore（如有）。

## 6. 未提交项（已报告，未动）

- engine 仓存在未跟踪 docs/（docs/audit/p1_2d_trace_data.json、docs/bots/BOT-TIME/PHASE0_COMPLETE_REPORT.md，共 24K）。未擅自提交/丢弃，等待总裁拍板是否纳入版本。

## 7. sdd2 自动卸载评估

证据：
- 挂载点：/run/media/dpx/57243014-92a3-4d13-9c1d-f9d6f87fc2a2，来源 /dev/sdd2（ext4），udisks2 自动挂载（fstab 无对应条目）。
- 选项 rw,nosuid,nodev,relatime,errors=remount-ro；sdd2 占用 6.7G/80%。
- 无 systemd mount unit、无 fstab 条目；卸载后需手动或 udisks 重新挂载，服务全断。

方案 A（推荐，需 root）：systemd mount/automount
- 新建 /etc/systemd/system/mnt-shuntian.mount + .automount，或 fstab 条目 `UUID=57243014-... /mnt/shuntian ext4 defaults,noatime 0 2` + `systemctl daemon-reload`。
- 风险：需 root/sudo 密码；挂载点变更需更新 ENGINES_ROOT 等环境变量与脚本；automount 在空闲时可能卸载（需设 TimeoutIdleSec=0）。

方案 B：迁移目录到 /home 或 /data（需 root + 风险高）
- rsync 全量复制到 /data/500G/shuntian，更新所有路径与脚本，保留旧挂载只读。
- 风险：停机窗口、路径引用多处、引擎 venv 绝对路径；未做前不执行。

结论：当前不迁移；建议先做方案 A（需总裁/root 授权），保持 /data/500G 作为异地备份与 bare 镜像。

## 8. 未决风险

- PostgreSQL 未安装 → auth/profile/personal 链路 503（需总裁决定是否装）。
- 子平岁运层 판别力不足（69.2%），不作为卖点。
- 未接外部托管，备份依赖本机数据盘 sdc1（/run/media/wisdom/500G）。

## 9. 服务运行形态（2026-12-15 起）

| 单元 | 端口 | 绑定 | 依赖 |
|---|---|---|---|
| shuntian-gateway.service | 8710 | 127.0.0.1 | 无（唯一 import 引擎的进程） |
| shuntian-product-a.service | 8711 | 0.0.0.0 | Requires=shuntian-gateway |

- 两单元均 `enabled` + `Restart=always`，重启机器自动恢复；已实测 `kill -9` 主进程后 4 秒内自动拉起。
- 运行时只有一份：`engines/.venv`，各包 `.venv` 是指向它的软链；`bootstrap-runtime.sh` 可幂等重建。
- 运维：`journalctl -u shuntian-gateway -f` / `journalctl -u shuntian-product-a -f`。
- 禁止再用 `setsid` 手工起进程——会与 systemd 抢同一端口导致 A 站 502。
