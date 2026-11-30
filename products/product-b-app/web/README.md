# Product B — web（预留，未开工）

B 的前端不共享 A 的 HTML/JS 构建产物，不读取 A 的 localStorage key，不引入 A 的组件库。

开工顺序（等 B PRD 批准后）：
1. 设备绑定与账号模型（一人多设备/换机迁移）
2. `GET /v1/today`：以设备时区 + 坐标取"今日"，由 gateway 的 InstantResolver 口径给出
3. 每日内容只取 `PRODUCTION_ADMITTED` 能力
4. 订阅、推送、邮件与 A 的订单/邮件完全分离
