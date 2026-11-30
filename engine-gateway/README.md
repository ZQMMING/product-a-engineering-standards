# Engine Gateway

共享计算层：唯一加载冻结引擎七包的进程。产品 A 与产品 B 都只通过 JSON 访问它。

- 依赖：Ubuntu `shuntian/engines`（time_engine / bazi_paipan / ziwei / heluo）
- 运行环境：`engines/bazi_paipan/.venv`（已含 timezonefinder、lunar_python、sxtwl）
- 无第三方 Web 框架：stdlib `http.server`，避免框架升级牵动冻结引擎

## 启动

```bash
export ENGINES_ROOT=/run/media/dpx/57243014-92a3-4d13-9c1d-f9d6f87fc2a2/shuntian/engines
bash platform/scripts/run-gateway.sh          # 默认 127.0.0.1:8710
```

## 端点

| 方法 | 路径 | 用途 |
|---|---|---|
| GET | `/healthz` | 存活 |
| GET | `/v1/capabilities` | 能力矩阵（只报 BASIC_VALIDATED） |
| POST | `/v1/compute/chart` | 一次算三体系 |
| POST | `/v1/compute/bazi|ziwei|heluo` | 单体系 |

请求：

```json
{
  "birth": {
    "date": "1988-06-15",
    "time": "08:30",
    "time_accuracy": "exact",
    "location": "London",
    "timezone": "Europe/London",
    "calendar": "solar"
  },
  "gender": "female",
  "systems": ["bazi", "ziwei", "heluo"],
  "year": 2027
}
```

`birth.location` 支持 registry 城市名（793 城）或 `"lon,lat"` 经纬度；带国家后缀的 `"London, United Kingdom"` 会取首段解析。`time_accuracy=unknown` 时按 12:00 计算并返回 warning（时柱不可靠）。

响应要点：

- `canonical_input`：`effective_date/time`、`true_solar_time`、`civil_time`、`corrections`、`warnings`、`location`、`resolver_version/policy_version`
- `systems.{bazi|ziwei|heluo}`：`availability`、`engine`、`engine_version`、`result`（不可用时为 `UNAVAILABLE + reason`，不拖垮整单）
- `provenance`：gateway 版本与生成时间
- 错误体：`{code,message,correlation_id,field_errors,retryable}`

## 已验证

- 黄金盘 1988-06-15 08:30 London（female）→ 戊辰 / 戊午 / 辛丑 / 壬辰
- 真太阳时：London 6 月 BST，08:30 → 约 07:36（经度 + 均时差）
- 紫微 12 宫、河洛先天/后天/流年三卦，`year` 切换年卦
- 14 条单测：`bash platform/scripts/test-gateway.sh`

## 不做的事

- 不判吉凶：只产盘与事实，报告层的"结构 → 吉凶"由产品侧按准入规则处理。
- 不落库、不写文件、不记录出生资料；日志只留 method/path/status。
- 不对外网暴露。
