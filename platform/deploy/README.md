# Ubuntu 部署（Product A + 共享网关）

面向换机、迁移、重装后的可复现部署。前提：仓库在 `shuntian-products/`，引擎七包在同级 `engines/`。

## 0. 依赖

```bash
# Python 3.12 由 uv 管理；node 只影响紫微 iztro 对账与前端 npm test
curl -LsSf https://astral.sh/uv/install.sh | sh
sudo apt-get install -y nodejs npm --no-install-recommends
```

## 1. 建运行时（唯一入口）

```bash
cd ../engines
ENGINES_ROOT=$PWD bash ../shuntian-products/platform/deploy/bootstrap-runtime.sh
```

产物：`engines/.venv`（七包 + pytest + timezonefinder），各包 `time_engine|bazi_paipan|ziwei|heluo|luming|mangpai|huangli/.venv` 均指向它。
`.venv` 不入 git、不入备份，换机后必须重建这一层。

## 2. 装服务

```bash
ENGINES_ROOT=/home/<user>/项目/shuntian/engines \
  bash platform/deploy/install-services.sh
```

生成两个 systemd 单元（路径按当前仓库自动生成）：

| 单元 | 端口 | 绑定 | 说明 |
|---|---|---|---|
| `shuntian-gateway.service` | 8710 | `127.0.0.1` | 唯一 `import` 引擎进程，不对外 |
| `shuntian-product-a.service` | 8711 | `0.0.0.0` | A 后端 + 静态站，依赖网关 |

两者的 `Restart=always`，`Requires=shuntian-gateway` 保证 A 不会先于网关启动。

## 3. 验收

```bash
curl -s http://127.0.0.1:8710/healthz                       # {"status":"ok",...}
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8711/
cd ../shuntian-products && ENGINES_ROOT=../engines bash platform/scripts/test-gateway.sh   # 15 tests
cd products/product-a-web && npm test                        # 静态校验
```

黄金盘（1988-06-15 08:30 London，女）应得到真太阳时 `07:28`、四柱 `戊辰 戊午 辛丑 壬辰`。

## 4. 运维

```bash
journalctl -u shuntian-gateway -f      # 网关日志（JSON 行）
journalctl -u shuntian-product-a -f    # A 站日志
sudo systemctl restart shuntian-product-a
sudo systemctl disable --now shuntian-product-a shuntian-gateway   # 下线
```

## 5. 变更发布

代码改动直接改仓内文件，然后 `sudo systemctl restart shuntian-product-a`（前端是静态文件，刷新即生效）；
网关改动 `sudo systemctl restart shuntian-gateway`。**不要**再用 `setsid` 手工起进程，会与 systemd 抢端口。

## 6. 回滚

`git -C shuntian-products checkout <tag>` 后重启对应单元；运行时层不随代码回滚，必要时重跑 `bootstrap-runtime.sh`。
## 7. 本地备份（每日）

```bash
sudo bash platform/deploy/install-backup-timer.sh    # 装填并立即跑一次
systemctl list-timers shuntian-backup.timer
```

- 默认目标 `/run/media/wisdom/500G/backups/auto/<时间戳>`，`--link-dest` 硬链接增量，只留最近 7 份，纯源码（排除 `.venv`/`node_modules`/`__pycache__`）。
- 目标盘未挂载时服务直接失败退出，不会把快照写到系统盘。
- 手动跑一次：`SRC=$HOME/项目/shuntian DST=/run/media/wisdom/500G/backups/auto bash platform/deploy/backup-local.sh`。
- 首次全量约 471M，后续增量只占变化文件。
