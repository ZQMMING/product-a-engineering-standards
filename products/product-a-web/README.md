# LIORIN A — Web Product

Version: `A-Web 0.8.0`（原型 UI + 真实引擎接线 + 工作台信息打磨）
Status: 前端原型已接真实后端；支付/报告/邮件仍未接入。

本目录同时是 A 产品的静态前端与 A 后端入口：

```
products/product-a-web/
  index.html app.js live.js styles.css assets/   # 前端
  server/a_backend.py                            # A 业务后端（会话/代理）
  tests/validate.js                              # 静态校验
  docs/                                          # 前端设计/边界说明
```

## 运行

```bash
# 1) 共享引擎网关（Ubuntu，需 ENGINES_ROOT）
bash platform/scripts/run-gateway.sh

# 2) A 后端 + 前端
bash platform/scripts/run-product-a.sh
# open http://127.0.0.1:8711
```

前端只调用 A 后端；A 后端只调用 gateway。浏览器不重算四柱、不重排星曜、不选爻。

## 真实数据行为

- 提交出生资料 → `POST /v1/chart-sessions` → 后端向 gateway 请求三体系。
- 四柱、五行占比、大运、十二宫主星/大限、先天/后天/年卦与爻位全部来自 API。
- `canonical_input`（真太阳时、时区、校正、warnings）写入 "Calculation & source status" 面板。
- 工作台在四柱卡显示十神、紫微宫显示星曜亮度与长生、河洛详情显示上下卦与爻位事实；切换语言会重绘这些实时值，不回落到静态占位。
- 出生地支持 registry 城市名（793 城）；未知地点会返回 `unknown_location`，不会在前端猜。
- 出生时刻选 unknown 时按 12:00 计算，并在 warnings 明示"时柱不可靠"（ADR-004 未决）。
- 切换年份会重新请求流年卦；不缓存过期盘。

## 原型的限制（仍然成立）

- 订单、支付、报告生成、PDF、邮件投递未接入；`checkout` 仍是 review-only。
- 报告内容（结构 → 吉凶）不在 gateway 层产生；需按准入规则与证据链另建报告编排（08 的 A-08）。
- 所有页面仅显示 `BASIC_VALIDATED` 能力；PRODUCTION_ADMITTED 清单未定（ADR-008）。

## Original visual assets

`assets/hetu-master.svg` and `assets/liorin-logo-master.svg` are byte-identical copies of the uploaded master SVGs. The source SVG markup is not edited. The Hetu motion is applied to the `<img>` element through CSS `transform: rotate(...)`; the paths, nodes, colors, viewBox and proportions remain untouched. Motion can be paused and is disabled for `prefers-reduced-motion` users.

SHA-256:

- `hetu-master.svg`: `7bafbd74888912371660965896c81aa9e32e9475db545ffd1444c7d439e0bd28`
- `liorin-logo-master.svg`: `33b9c0dbababd0eabb16832da3c2936a94d0e8ebba53ecbfa70bde9bd68f8f4d`

## 校验

```bash
npm test                          # 前端静态校验
bash platform/scripts/test-gateway.sh   # 引擎网关单测（14 条）
```
