# 官方 WPS / 金山文档 MCP 与凭据申请入口

核查日期：2026-10-16。标注“实测”的条目，是在 wps-mcp 开发环境里实际发请求验证过的；其余来自官方文档或官方仓库，均附链接。

## 一句话结论

- **个人 WPS 云盘**：唯一有官方文档的路线是 `kdocs-skill` + `kdocs-cli`，凭据是个人 token。没有面向开发者的“应用 Key”可以申请。
- **企业 WPS 365**：在 open.wps.cn 创建企业自建应用，拿到 AppID/AppKey，再用 OAuth 换取 access_token。官方提供 11 个 MCP 服务。个人账号无法创建企业应用。

## 一、个人账号（本项目使用的路线）

### 1. 金山文档 Skill token

- **入口**：登录 <https://www.kdocs.cn/latest>（个人 WPS 账号）→ 点右上角头像旁的主菜单 →「金山文档Skill」→ 复制 token。
  - 没有单独的申请页面，也不需要审核。
  - 旧版文档和论坛把这个入口叫「龙虾专属入口」。
  - 来源：[auth.md](https://github.com/kdocs-app/kdocs-skill/blob/master/references/auth.md)、[论坛 85760](https://bbs.wps.cn/topic/85760)、[论坛 86103](https://bbs.wps.cn/topic/86103)。
- **浏览器授权方式（实测）**：执行 `kdocs-cli auth login`，它会打印 `https://mcp-center.wps.cn/kdocs-auth/auth-guide?auth_code=...`。在浏览器打开、登录并确认后，token 会自动保存。
  - 在无桌面的 Linux 上（实测），token 保存在加密文件 `~/.config/kdocs-cli/token.enc`。
  - 本项目的 `/admin` 页面就是包装了这个流程。
- **token 的传入方式（实测）**：kdocs-cli 依次读取 `--token` 参数、`KINGSOFT_DOCS_TOKEN` 环境变量、系统密钥链或加密文件。
- **有效期**：官方没有写明。旧版获取脚本返回的 `expires_in` 按小时计，具体时长未核实。过期后的表现（实测）：kdocs-cli 输出 `Error: HTTP 401: {"code":401,"message":"Unauthorized"}`；按 SKILL.md，部分接口返回 `400006`。
- **撤销**：本地执行 `kdocs-cli auth logout`。服务端吊销的方法没有找到官方说明。
- **限制**：只支持个人账号，企业账号返回 `403` 或 `403001`。
- **能力**（实测，`kdocs-cli --help`）：614 个 action，分布如下：

  | 服务 | 内容 | action 数 |
  |---|---|---|
  | drive | 文件管理 | 52 |
  | sheet | 表格 | 49 |
  | otl | 智能文档 | 6 |
  | dbsheet | 多维表格 | 69 |
  | form | 智能表单 | 4 |
  | wpp | 演示文稿 | 126 |
  | aippt | AI 生成 PPT | 1 |
  | wps | 文字文档 | 287 |
  | pdf | PDF | 11 |
  | kwiki | 知识库 | 9 |

### 2. SkillHub MCP（旧版个人 MCP 端点）

| 项 | 内容 |
|---|---|
| 端点 | `https://mcp-center.wps.cn/skill_hub/mcp`，Streamable HTTP，`Authorization: Bearer <金山文档Skill token>` |
| 现状（实测） | `initialize` 返回 200，`serverInfo` 为 `SkillHub MCP 1.0.0`，服务仍在线 |
| 认证（实测） | 没有 OAuth 发现，`/.well-known/oauth-protected-resource` 返回 404。所以 **ChatGPT 网页无法直接接入**，因为 ChatGPT 要求 OAuth。LobeHub、Codex 这类能填 Bearer 的客户端理论上可以直连 |
| 官方态度 | 当前版 kdocs-skill 已改用 kdocs-cli，文档不再提这个端点；论坛原帖作者在 2026-08-20 标注其“已经失效过时”。另外，kdocs-cli 自身的后端就在同一域名：`mcp-center.wps.cn/skill_hub/api/v1/tool`（实测） |
| 建议 | 能用来快速试验，但不建议作为正式方案。用真实 token 直连是否仍然可用，尚未验证 |

### 3. 金山文档开放平台（旧，面向服务商）

- 入口：<https://developer.kdocs.cn>。流程是注册服务商并通过审核，再创建应用，然后在应用详情里查看 APPID/APPKEY（[说明](https://developer.kdocs.cn/server/guide/question.html)、[OAuth](https://developer.kdocs.cn/common/authorization/web.html)）。
- 个人能否通过审核：未核实。WPS 开放平台已公告将“逐步禁用个人账号直接登录开发者后台”，并要求个人服务商把应用迁到企业名下（[公告](https://open.wps.cn/documents/app-integration-dev/guide/self-app/migrate-app)）。
- 这里拿到的凭据不能用于 kdocs-cli。

### 4. 没有找到的

- WPS 灵犀 / WPS AI 没有公开的开发者 API 或 MCP。GitHub 上同名的项目是第三方的。
- 魔搭、阿里云百炼、腾讯元器等 MCP 市场里，没有找到金山官方上架的 MCP。这些平台都可以手动添加“自定义 MCP”。

## 二、企业 WPS 365（个人云盘不适用）

### 申请步骤

1. 打开开发者后台 <https://open.wps.cn/developer/home>，选「创建应用」→「企业自建应用」（[文档](https://open.wps.cn/documents/app-integration-dev/guide/self-app/create-app)）。创建后拿到 **AppID / AppKey**，相当于 OAuth 的 client_id / client_secret。
2. 在「权限管理」里申请对应 MCP 的 scope，见下表。
3. 用以下接口获取令牌（[用户令牌](https://open.wps.cn/documents/app-integration-dev/wps365/server/certification-authorization/get-token/get-user-access-token)、[应用令牌](https://open.wps.cn/documents/app-integration-dev/wps365/server/certification-authorization/get-token/selfapp-tenant-access-token)）：
   - **用户令牌**：`POST https://openapi.wps.cn/oauth2/token`，`grant_type=authorization_code`。access_token 有效 2 小时，refresh_token 示例值为 365 天。
   - **应用令牌**：同一接口，`grant_type=client_credentials`，有效 2 小时。
4. **必须关闭应用的「接口签名」**，MCP 暂不支持签名（[接入指南](https://open.wps.cn/documents/app-integration-dev/mcp-server/use-guide)）。
5. MCP 服务需要申请试用，试用表单入口见 [MCP 介绍页](https://open.wps.cn/documents/app-integration-dev/mcp-server/introduction)。

### 11 个官方 MCP 服务

服务目录已实测，取自 `open.wps.cn/docs/api/collections/mcp-server`。端点格式统一为 `https://openapi.wps.cn/mcp/v2/<id>/message`，带 `Authorization: Bearer <access_token>`。每个服务的文档在 `https://open.wps.cn/documents/app-integration-dev/mcp-server/tools/mcp_<id>`。

| id | 作用 | 授权方式与 scope |
|---|---|---|
| kso-yundoc | 云文档：搜索、提取为 Markdown、评论、元数据、分享与权限。**没有通用的 Word/PPT 正文编辑** | 用户：`delegated:kso.mcp_yundoc.readwrite` |
| kso-airpage | 智能文档：用 Markdown 新建或导入 | 用户：`delegated:kso.mcp_airpage.readwrite` |
| kso-dbsheet | 多维表格：读结构、建表改表、读写记录 | 用户：`delegated:kso.mcp_dbsheet.readwrite` |
| kso-dbsheet-app | 多维表格，应用身份 | 应用：`app:kso.mcp_dbsheet.readwrite` |
| kso-calendar | 日程：增删改查、忙闲 | 用户：`delegated:kso.mcp_calendar.readwrite` |
| kso-mail | 邮箱：搜索、读信、草稿、发送 | 用户：`delegated:kso.mcp_mail.readwrite` |
| kso-meeting | 会议：增删改查、参会人、转写、纪要 | 用户：`delegated:kso.mcp_meeting.readwrite` |
| kso-message | 消息会话、消息搜索与历史 | 用户：`delegated:kso.mcp_message.readwrite` |
| kso-message-app | 机器人发消息、撤回、群管理 | 应用：`app:kso.mcp_message.readwrite` |
| kso-scenario | 场景化：提取纪要、查日程、约会议 | 用户：`delegated:kso.mcp_scenario.readwrite` |
| kso-todo | 个人待办 | 用户：`delegated:kso.mcp_todo.readwrite` |

版本历史（[change-log](https://open.wps.cn/documents/app-integration-dev/mcp-server/change-log)）：

- 2025-04 上线
- 2025-05 支持 OAuth 和 Streamable HTTP
- 2026-01-08 发布 MCP 2.0，新增待办、场景化、智能文档

### WPS365 CLI

- 仓库：<https://github.com/wps365-open/cli>。
- 凭据：企业应用的 client_id/secret。`config init` 可以在浏览器里创建或绑定应用。
- 授权方式：用户授权走 `auth login --device`（设备码）或授权码，应用授权走 client_credentials。
- 环境变量：`WPS365_CLIENT_ID`、`WPS365_CLIENT_SECRET`、`WPS365_ACCESS_TOKEN`、`WPS365_AUTH`。

## 三、和本项目的关系

| 你想接入的 | 用什么 |
|---|---|
| 个人 WPS 云盘 + ChatGPT 网页 | **本项目**。官方个人端点没有 OAuth，ChatGPT 连不上，需要网关补上 OAuth |
| 个人 WPS 云盘 + LobeHub / Codex | 本项目，安全策略、审计和精选工具更完整；临时试验也可以直连 SkillHub MCP（非官方推荐） |
| 企业 WPS 365 | 官方 `kso-*` MCP 或 WPS365 CLI。如果要接 ChatGPT，同样需要一层 OAuth 适配 |
