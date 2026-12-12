# RetailOps · 套餐图片、个人资料与智能经营展示更新

基准：`baiye24/retail-ops-platform` main，提交 `c5f7e284f0609d78bc40a6a6cd64c6ba3f071a5e`。

## 套餐拼图

`GET /stores/{store_id}/bundles` 的 `components` 增加 `sku`，按商品 ID 稳定排序。消费者页面从套餐组成动态引用 `/products/{sku}.jpg`；每个组成商品显示一格和数量角标。对于超过九种组成商品的套餐，拼图展示前八种并注明剩余数量，完整组成仍由原描述显示。缺失单品图片时展示商品名称占位，不借用不相符的图片。新增套餐无须为套餐 ID 制作静态 JPG。

## 个人资料

三类登录账号在页头可编辑自己的昵称和头像，消费者会员中心也有入口。浏览器将 JPG、PNG、WebP 原图裁剪压缩为 256×256 JPEG；仅上传压缩后的数据 URL，不依赖外部图片服务。

- `PATCH /auth/me`：昵称必填，去除首尾空白；`avatar_data_url` 省略时保留、传 null 时移除。接口只更新当前 JWT 用户自身。
- `GET /auth/me`、登录、注册的用户对象增加可空 `avatar_data_url`，旧调用方可以忽略新字段。
- 服务端限制 JPEG 数据 URL 类型、长度及 Base64 和 JPEG 首尾标记，不承诺完整图像解码验证；React 仅按图片资源处理。
- Alembic revision `20261212_0002` 在 `users` 增加可空 TEXT 字段 `avatar_data_url` 和 CHECK；现有账号默认 NULL。数据库中业务表总数仍为 23，外键不变，不修改旧迁移。原有 ER 图的关系仍成立；历史数据字典、DDL 参考、全字段 Mermaid 和 Excel 属于旧迁移快照，新增字段的定义以本说明和新迁移为准。
- 昵称为显示名称，不修改登录邮箱、角色或独立的 `employees.name` 员工档案。

## Agent 回答与轨迹

回答使用 React 文本节点渲染常用 Markdown（标题、加粗、斜体、列表、表格、引用、分隔线、代码块和行内代码），不执行原始 HTML，不自动加载模型给出的链接和图片。非完整 CommonMark 实现，无新增 npm 依赖。

回答下方显示 `工具调用记录（N 次）`，从已有 `agent_tool_calls` 返回值读取原始工具名、成功/失败、耗时、MCP 传输方式、MCP 请求 ID、调用参数、业务范围、结果表格和结构化 JSON。历史记录可查看对应轨迹。没有记录时明确显示 0 次，不伪造证据。

## 确定性经营规则

候选仍以真实 PostgreSQL 查询和原有规则为准。总部 `GET /hq/agent/rules` 的补货及调价模式新增 `diagnostics`：受检门店 SKU 总数、匹配数和逐 SKU 原因；默认展示前 100 条，候选仍保留原有前 50 条限制。原 MCP 工具返回合同及模型输入不变，不额外向模型传输诊断数据或原始成本。

- 补货目标库存 = ceil(本期实际 SKU 消耗 × 7 / 业务天数)，库存缺口 = max(目标库存 − 当前库存, 0)。零消耗不等同于库存健康。
- 调价仍使用本期和上期单品销量、覆盖天数、成本、毛利率、价格边界和 24 小时冷却规则，不改变原筛选或审批逻辑。
- 无候选时展示真实 SKU 及不符合的原因，不创建虚假建议或订单。只有符合条件的候选显示写入操作；历史补货范围仅供查看，截至昨天的完整业务日才可确认入库。

## 安装

保持原有项目目录、`.env`、Compose 项目名和数据库卷。源文件更新后运行已有 `start-retailops.ps1` 或 `docker compose -f docker-compose.yml -f compose.deploy.yml up -d --build`。Compose migrate 服务会执行增量升级，不能重新 seed 或删除数据卷。无需额外安装前端依赖。当前包没有在用户本地 Docker 环境进行运行验证。
