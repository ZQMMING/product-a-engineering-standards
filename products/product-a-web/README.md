# LIORIN A — Web Product

Version: `Report Web 0.11.0`（订单 / 支付预留占位 / PDF 报告 / 邮件投递链路 + 前端整体优化）
Status: 排盘接真实后端与共享引擎；下单→支付占位→报告事实→PDF→邮件投递→安全下载链路已通；真实支付未接（预留占位），真实 SMTP 待配置。

本目录同时是 A 产品的静态前端与 A 后端入口：

```
products/product-a-web/
  index.html app.js live.js styles.css assets/   # 前端
  server/a_backend.py                            # A 业务后端（会话/代理/订单/报告下载）
  server/order_store.py                          # SQLite 订单与支付占位状态机
  server/report_content.py                       # 报告事实模型（只调 gateway，不 import 引擎）
  server/report_render.py                        # A4 打印 HTML 渲染
  server/report_pdf.py                           # headless Chrome 输出 PDF
  server/report_mail.py                          # SMTP 交付 / 未配置时写 outbox 预览
  server/report_pipeline.py                      # PAID→GENERATING→VALIDATING→READY→SENDING→DELIVERED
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

## API（product-a-web 后端）

- `POST /v1/chart-sessions`、`GET /v1/chart-sessions/{id}/{bazi|ziwei|heluo}`：内存会话，30 分钟 TTL，不落库不记日志。
- `POST /v1/orders`：校验出生资料 + 邮箱 + 双重确认；幂等键 `Idempotency-Key`（未传则按邮箱+出生资料+年份派生）。默认（未配 `PAYMENT_PROVIDER`）落到 `PENDING_PAYMENT`，`payment.status=NOT_CONFIGURED`，不扣款、不生成报告。
- `GET /v1/orders/{id}/status`：客户端安全视图（邮箱打码、无出生资料、无 download token 明文、含 `history` 进度）。
- `GET /v1/reports/{id}/download?token=...`：PDF 下载；校验状态/token/有效期（`PRODUCT_A_REPORT_LINK_TTL_HOURS`，默认 168 小时）。
- `POST /v1/orders/{id}/delivery-retry`：`READY` / `DELIVERY_FAILED` 时重试邮件投递；`DELIVERED` 返回 409。
- 未知 `/v1/*` 一律 JSON 404；访问日志中的订单号/报告路径做去标识。

## 支付（已预留，未接真实扣款）

- `PAYMENT_PROVIDER` 未设或空：占位模式。订单停在 `PENDING_PAYMENT`，`payment.status=NOT_CONFIGURED`，`provider=null`，不扣款。前端订单页明确显示“支付尚未接入”。
- `PAYMENT_PROVIDER=dev`：仅本地原型验证用的 bypass，直接把订单标成 `PAID`（`provider=dev-prototype`，`status=BYPASSED`），永不扣款；前端提示“测试跳过支付”。
- 真实支付接入时：在 `order_store` 增加 provider 下单/回调验签，将回调确认后的订单置 `PAID` 并调用 `report_pipeline.process_paid_order(order_id)`（或由后台任务扫描 `PAID` 订单）。`quotation` 价格字段在 ADR-001/003 定案前保持 `TBC`。

## 报告生成与 PDF

- 仅对 `PAID` 订单触发：调 gateway `/v1/compute/chart`（bazi/ziwei/heluo）→ `report_content.build_model` → `validate_model`（四柱/12 宫/三卦爻等硬校验，失败即 `GENERATION_FAILED`，绝不标记就绪）→ `report_render.render_report_html`（A4 打印 HTML）→ headless Chrome `--print-to-pdf` → 存 `DATA_DIR/reports/<order_id>.pdf`（0600）。
- PDF 内容仅 `BASIC_VALIDATED` 事实：计算口径（真太阳时/时区/日界/解析器版本）、子平四柱+五行占比+大运、紫微十二宫（含英文宫名注释）、河洛先后天/流年卦+元堂+天数地数、能力边界与未准入声明、引擎版本与 provenance。结构→吉凶的解读章节（A-08 / ADR-008）仍未准入，PDF 明示 `NOT_EVALUABLE`。
- 报告不落出生资料明文到 PDF 封面（仅打码邮箱、订单号、年份）；`DATA_DIR` 为 `PRODUCT_A_DATA_DIR`（默认 `~/.local/share/liorin-a`，0700 目录 / 0600 SQLite 与文件）。

## 邮件投递

- 安全链接交付（ADR-002 未决，当前不发附件）：`PRODUCT_A_PUBLIC_BASE_URL/v1/reports/{id}/download?token=...`，正文说明有效期；邮件不含出生资料，主题只含年份。
- 配置 `PRODUCT_A_SMTP_HOST`、`PRODUCT_A_SMTP_PORT`(587)、`PRODUCT_A_SMTP_USER`、`PRODUCT_A_SMTP_PASSWORD`、`PRODUCT_A_SMTP_FROM`、`PRODUCT_A_SMTP_STARTTLS`(1)、`PRODUCT_A_SMTP_TIMEOUT`(20) 后真实发送，成功才置 `DELIVERED`。
- 未配置 SMTP：订单保持 `READY`、`delivery.status=NOT_CONFIGURED`，预览 `.eml` 写入 `DATA_DIR/outbox/<order_id>.eml`；前端可下载 PDF，并可点“重试投递邮件”。SMTP 失败 → `DELIVERY_FAILED`，同样可重试。
- 本地渲染依赖：`PRODUCT_A_CHROME`（默认取 PATH 中 google-chrome/chromium）。

## 真实数据行为

- 提交出生资料 → `POST /v1/chart-sessions` → 后端向 gateway 请求三体系。
- 四柱、五行占比、大运、十二宫主星/大限、先天/后天/年卦与爻位全部来自 API。
- 紫微十二宫按 API 返回的地支落位到 4×4 固定格（layout only，不做规则推断）；引擎的「仆役」宫兼容映射到「交友」格。
- 大运条按 API 的年份区间高亮当前所选年份所在步，点击可切换选中态；年龄与年份区间取自引擎字段（四舍五入展示）。
- 河洛爻线按「初爻在下、上爻在上」排布；元堂、天数/地数直接取自 API 字段。
- 计算中禁用表单与图表交互并显示状态指示；失败保留上一次结果并给出原因、网关不可达提示与重试；页面不静默吞错。
- `canonical_input`（真太阳时、时区、校正、warnings）写入 "Calculation & source status" 面板。
- 出生地支持 registry 城市名（793 城）；未知地点会返回 `unknown_location`，不会在前端猜。
- 出生时刻选 unknown 时按 12:00 计算，并在 warnings 明示"时柱不可靠"（ADR-004 未决）。
- 切换年份会重新请求流年卦；不缓存过期盘。
- 订单页显示状态、支付占位说明、打码邮箱、报告年份、PDF/邮件状态与进度时间线；刷新可恢复（`sessionStorage` 存订单号，状态从 API 重取）；无下载 token 暴露。
- 界面支持 EN / 简体 / 繁體；`?lang=zh-Hans` 可直接切语言，`?sample=1` 用伦敦黄金盘走真实 API 做 QA。

## 原型的限制（仍然成立）

- 真实支付未接（占位已備）；价格/单次 vs 续费未定（ADR-001/003），订单 `quotation` 仍为 `TBC`。
- 真实 SMTP 未配置：生产默认 `NOT_CONFIGURED`，只写 outbox 预览并允许手动下载/重试。
- 报告内容（结构 → 吉凶）不在 gateway 层产生；需按准入规则与证据链另建报告编排（08 的 A-08）；`PRODUCTION_ADMITTED` 清单未定（ADR-008）。
- 无账号体系 / 历史订单找回（ADR-007）；订单仅按订单号 + 当前浏览器 `sessionStorage` 恢复。
- 退款、重新生成、可购年份范围（ADR-005）、交付附件 vs 链接（ADR-002）未裁决。

## Original visual assets

`assets/hetu-master.svg` and `assets/liorin-logo-master.svg` are byte-identical copies of the uploaded master SVGs. The source SVG markup is not edited. The Hetu motion is applied to the `<img>` element through CSS `transform: rotate(...)`; the paths, nodes, colors, viewBox and proportions remain untouched. Motion can be paused and is disabled for `prefers-reduced-motion` users.

SHA-256:

- `hetu-master.svg`: `7bafbd74888912371660965896c81aa9e32e9475db545ffd1444c7d439e0bd28`
- `liorin-logo-master.svg`: `33b9c0dbababd0eabb16832da3c2936a94d0e8ebba53ecbfa70bde9bd68f8f4d`

## 校验

```bash
npm test                          # 前端静态校验（id / i18n / 12 宫 / SVG 哈希 / reduced-motion）
bash platform/scripts/test-gateway.sh   # 引擎网关单测（15 条）
# 订单→PDF→邮件 E2E（隔离端口/临时数据目录，dev 支付 + 本地 SMTP sink；需 gateway 在跑）
python3 tests/test_order_e2e.py
```