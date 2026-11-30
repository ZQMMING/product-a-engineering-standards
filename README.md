# product-a-engineering-standards

规范基线 v1.0 + 两个独立产品的工程落点。共享一套冻结引擎，产品互不牵连（见 `10_ADR-000`）。

| 目录 | 是什么 | 状态 |
|---|---|---|
| `00–09_*.md` | 产品 A 的 PRD / UX / 前端 / 后端 / 报告 / 门禁 / 运维 / 任务 / 来源映射 | 规范基线（DRAFT） |
| `contracts/` | 共享 JSON 契约（gateway 请求/响应） | v0 |
| `engine-gateway/` | 共享计算层：唯一加载引擎的服务（stdlib HTTP） | 已实现，14 测试通过 |
| `platform/scripts/` | 启停与测试脚本 | 可用 |
| `products/product-a-web/` | 产品 A：英文站（免费排盘 + 年度报告预览），前端 + A 后端 | 已接真实引擎；支付/PDF/邮件未接 |
| `products/product-b-app/` | 产品 B：NFC / 每日指引 | 未开工，只有边界与待决项 |

## 快速起

```bash
export ENGINES_ROOT=/path/to/shuntian/engines
bash platform/scripts/run-gateway.sh      # 127.0.0.1:8710
bash platform/scripts/run-product-a.sh    # 127.0.0.1:8711（另开终端）
bash platform/scripts/test-gateway.sh     # 单测
```

## 硬边界

- 产品后端与前端**不得** import 引擎；只有 gateway 能。
- 前端**不得**排盘、选爻、判规则、判吉凶；只渲染 API 返回。
- gateway 无状态、不落库、不记录出生资料；只监听 loopback。
- A/B 的账号、订单、支付、邮件/推送、数据库、域名各自独立。
