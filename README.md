# wps-mcp：个人 WPS 云盘远程 MCP 网关

把官方 [`kdocs-cli`](https://github.com/kdocs-app/kdocs-skill)（个人金山文档 / WPS 云文档）包装成一个**部署在你自己域名上的远程 MCP 服务**。ChatGPT 网页版、Gemini 网页版、LobeHub、Codex、Claude、Cursor 等**任何支持 MCP 的客户端**都可以用它搜索、读取、新建和修改你云盘里的文档。

```
ChatGPT / Claude ──OAuth──┐
LobeHub / Codex / Cursor ─API Key─┤→ Nginx (HTTPS) → wps-mcp 容器 → kdocs-cli → 金山文档个人云盘
只支持 SSE / 不能设请求头的客户端 ─┘
```

- 只支持**个人** WPS 账号。企业 WPS 365 请走官方 [WPS365 CLI/MCP](https://github.com/wps365-open/cli)。
- 网关不自己实现 Office 编辑，所有读写都由官方 kdocs-cli 完成。网关只负责远程接入、认证和安全控制。

## 管理台界面预览（DaMail 统一视觉风格）

采用与 **[Mail Hub MCP](https://github.com/noaul/cloud-mail-mcp)** 一致的 **DaMail** 悬浮毛玻璃圆角侧栏、圆角内容画布、8 种预设主题色（拂晓蓝、靛蓝、酱紫、品红、日暮橙、极光绿、明青、石板灰）、毛玻璃开关及浅色/深色主题切换：

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/console-dark.png">
  <img alt="WPS MCP 管理控制台仪表盘预览" src="docs/screenshots/console-light.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/clients-dark.png">
  <img alt="WPS MCP 客户端授权管理预览" src="docs/screenshots/clients-light.png">
</picture>

## 能做什么

| 类别 | 工具 |
|---|---|
| 查找 | `search_files`、`list_folder`、`list_recent`、`get_file_info`、`get_file_link` |
| 读取 | `read_document`（各类文档转 Markdown，自动分页）、`word_get_paragraphs`、`sheet_info`、`sheet_read_range`、`slides_list`、`get_download_link` |
| 新建 | `create_document`（智能文档 / Word / Markdown / PDF / 表格 / 演示文稿 / 多维表）、`create_folder`、`upload_file` |
| 修改 | `smart_doc_insert`（智能文档）、`word_set_paragraph`、`word_replace_text`、`word_insert_text`、`sheet_write_range`、`sheet_append_rows`、`slide_replace_text` |
| 整理 | `move_files`、`rename_file`、`copy_file`、`share_file` |
| 高风险 | `replace_file_content`：整份覆盖，覆盖前自动备份 |
| 全量能力 | `kdocs_reference`（查官方工具文档）+ `kdocs_call`（调用 kdocs 的 600 多个原子能力，比如格式、批注、图表、多维表、导出） |
| 运维 | `gateway_status`；网页管理页 `/admin`（查看状态、重新授权 WPS） |

有读取权限时，表格和 Word 段落写入后会自动回读确认，返回 `readback` 字段；仅有写入权限时只返回写入确认。

## 客户端兼容

| 客户端 | 地址 | 认证 |
|---|---|---|
| ChatGPT 网页（Business/Enterprise/Edu，开发者模式） | `https://域名/mcp` | OAuth，弹出网关登录页 |
| Claude.ai / Claude Desktop 自定义连接器 | `https://域名/mcp` | OAuth |
| Gemini 网页版自定义关联应用 | `https://域名/mcp` | OAuth，可在 Additional settings 填 Client ID / Secret |
| LobeHub（云端/自部署/桌面） | `https://域名/mcp` | API Key（Bearer） |
| Codex CLI | `https://域名/mcp` | `bearer_token_env_var` |
| Cursor / VS Code / Cherry Studio / Cline / Dify / n8n 等 | `https://域名/mcp` | 请求头 `Authorization: Bearer <Key>`，或 OAuth |
| 只支持 stdio 的客户端 | `npx mcp-remote https://域名/mcp --header "Authorization: Bearer <Key>"` | API Key |
| 只支持旧版 SSE 的客户端 | `https://域名/sse` | API Key |
| 不能自定义请求头的客户端 | `https://域名/k/<API Key>/mcp`（或 `/sse`） | Key 写在 URL 中，需开启 `WPS_MCP_ENABLE_URL_KEY` |

OAuth 实现由 FastMCP `OAuthProxy` 提供，具体包括：

- RFC 9728 受保护资源元数据
- RFC 8414 授权服务器元数据
- 动态注册（DCR）与 CIMD
- PKCE S256
- 刷新令牌
- 授权确认页

身份验证由网关内置的单用户密码登录页完成，不依赖第三方。

## 部署

需要一台能访问 `mcp-center.wps.cn` 的服务器（kdocs-cli 的后端地址），以及 Docker 和一个已配置 HTTPS 的域名。

各种官方 key 和 MCP 的申请入口见 [docs/official-wps-mcp.md](docs/official-wps-mcp.md)。

```bash
git clone <本仓库> wps-mcp && cd wps-mcp
cp .env.example .env
mkdir -p data && sudo chown 10001:10001 data     # 容器内以 uid 10001 运行
docker compose build
```

### 1. 生成密钥并填写 `.env`

```bash
docker compose run --rm wps-mcp wps-mcp gen-secret        # → WPS_MCP_JWT_SIGNING_KEY
docker compose run --rm wps-mcp wps-mcp gen-key lobehub   # → 给 LobeHub 的 Key；把 name:sha256 填入 WPS_MCP_STATIC_KEYS
docker compose run --rm wps-mcp wps-mcp gen-key codex     # 每个客户端一个 Key，方便单独吊销
```

API Key 只会显示一次。服务端只保存它的 sha256。

### 2. 授权金山文档（三种方式，任选其一）

| 方式 | 操作 | 适合 |
|---|---|---|
| **A. 网页授权（推荐）** | 启动后打开 `https://域名/admin`，输入网关密码，点「重新授权 WPS」。网关会调用官方 `kdocs-cli auth login` 并显示官方授权链接（`mcp-center.wps.cn/kdocs-auth/auth-guide?...`）。用**个人 WPS 账号**登录并确认后即生效 | 手机或电脑上随时续期，不用复制 token，也不用重启 |
| B. 粘贴 token | 登录 <https://www.kdocs.cn/latest> → 右上角主菜单 →「金山文档Skill」→ 复制 token。然后执行 `docker compose exec -it wps-mcp wps-mcp set-token` 粘贴 | 网页授权不可用时 |
| C. 写进 `.env` | 把 token 填入 `WPS_MCP_KDOCS_TOKEN`，修改后需重启 | 不推荐 |

三种方式的优先级：B 写入的 `data/kdocs_token` > C 的 `.env` > A 保存在 kdocs-cli 自带加密文件里的结果。用 A 授权成功时，会自动删除 B 留下的旧 token 文件。如果设置了 C，A 的结果不会生效，管理页会给出提示。

token 会过期，官方没有写明有效期，旧版脚本显示是按小时计的。过期后工具会返回 `[401] Unauthorized` 或 `400006`，并附带“重新授权”的提示。

建议用 `https://域名/healthz?deep=1` 做监控，发现过期就到 `/admin` 重新授权。kdocs-cli 自带的存储放在 `data/.config/kdocs-cli/token.enc`，无桌面的 Linux 上会自动使用这个加密文件。

### 3. 设置网关登录密码

把密码填入 `WPS_MCP_ADMIN_PASSWORD`（至少 10 位）。也可以只保存哈希：用 `wps-mcp hash-password` 生成，填入 `WPS_MCP_ADMIN_PASSWORD_HASH`。

之后可以在 `/admin` →「安全设置」中修改密码。新密码的 argon2 哈希保存在 `data/admin_password_hash`，优先于 `.env`；修改后其他管理会话会立即退出，已授权的 OAuth 客户端不受影响。忘记密码时，删除该文件并重启，即恢复为 `.env` 中的密码。

### 4. 限定写入范围（首轮测试强烈建议）

在云盘里新建一个文件夹，例如「AI 工作区」。用 `list_folder` 或 `search_files` 查到它的 id，填入 `WPS_MCP_WRITE_ROOT_FOLDER_IDS`。设置后，所有写操作只能落在这个文件夹及其子文件夹里，新建文件也默认放进去。读取范围可独立通过 `WPS_MCP_READ_ROOT_FOLDER_IDS` 配置；两者留空分别表示该方向不限制目录。

### 5. 启动并配置反向代理

```bash
docker compose up -d
curl http://127.0.0.1:8787/healthz           # 只检查进程
curl http://127.0.0.1:8787/healthz?deep=1    # 实际调用一次金山文档；token 失效时返回 503，可接入 Uptime Kuma 等监控
```

深度健康检查的成功或失败结果都会缓存 60 秒；并发请求合并为一次上游检测。

按 `deploy/nginx.conf.example` 配置 Nginx、1Panel 或宝塔的反向代理。两点必须注意：

- 关闭缓冲：`proxy_buffering off`。
- 透传 `Host` 和 `X-Forwarded-Proto` 请求头。

## 客户端配置

### ChatGPT 网页

1. 工作区管理员开启 设置 → 应用/连接器 → 高级 → **开发者模式**（菜单名称以当前界面为准）。
2. 新建连接器，URL 填 `https://域名/mcp`，认证选 **OAuth**。使用动态注册时留空可选的 Client ID 和 Client Secret。
3. 浏览器跳到授权确认页 → 网关登录页，输入网关密码。
4. 写入类工具调用前 ChatGPT 会请求确认。删除、覆盖、公开分享默认被网关拒绝。

反向代理应保留 `/.well-known/oauth-protected-resource`、`/.well-known/oauth-protected-resource/mcp` 和 `/.well-known/oauth-authorization-server`，以及注册、授权和换取令牌的路由。两条资源发现路径都应返回相同的 MCP 地址。动态客户端使用 PKCE S256，网关密码只在自己的登录页输入。上游金山文档授权仍由管理员单独维护。

### Gemini 网页版

1. Gemini → 设置 → 已关联的应用（Connected Apps）→ 添加自定义应用（菜单名称以当前界面为准）。
2. 在 **Connect to an MCP server** 对话框的 **MCP Server URL** 中填写 `https://域名/mcp`，必须使用 HTTPS。
3. 如需手动配置，在管理控制台 `/admin` → **Gemini** → **新增凭据** 中填写 Gemini 实际提供的回调 URL 并创建凭据，将生成的 Client ID 和 Client Secret 填入 **Additional settings** 的同名字段。本项目暂不预填未经确认的 Gemini 回调地址，请勿使用 ChatGPT / Claude 的回调地址。
4. 如 Gemini 支持自动注册，也可留空 Client ID / Client secret，点击 **Next**，按提示完成网关授权并输入网关密码。
5. 连接后可在控制台的 **Gemini** 入口管理凭据、停用或调整权限；自动注册的凭据按「默认权限」获得初始权限。

### LobeHub

设置 → 技能 / 插件 → 自定义 → 添加 MCP：

- 类型：Streamable HTTP
- URL：`https://域名/mcp`
- 认证：API Key，填 `gen-key` 生成的 Key

也可以用 JSON 导入：

```json
{"mcpServers": {"wps": {"type": "http", "url": "https://域名/mcp", "headers": {"Authorization": "Bearer wpsk_xxx"}}}}
```

### Codex CLI

```toml
# ~/.codex/config.toml
[mcp_servers.wps]
url = "https://域名/mcp"
bearer_token_env_var = "WPS_MCP_TOKEN"
tool_timeout_sec = 180
```

运行前设置环境变量：`export WPS_MCP_TOKEN=wpsk_xxx`。也可以去掉 `bearer_token_env_var`，改用 `codex mcp login wps` 走 OAuth。

### Claude Desktop / Cursor 等

能填 URL 和请求头的客户端，直接按上面的兼容表填写。只支持 stdio 的客户端用下面的配置：

```json
{"mcpServers": {"wps": {"command": "npx", "args": ["-y", "mcp-remote", "https://域名/mcp", "--header", "Authorization: Bearer wpsk_xxx"]}}}
```

## 管理控制台 `/admin`

打开 `https://域名/admin`，用网关密码登录。会话有效 8 小时，Cookie 为 HttpOnly + SameSite=Strict，所有修改操作都要求 CSRF token。

| 页面 | 功能 |
|---|---|
| 概览 | WPS 授权状态、立即检测、**一键重新授权 WPS**、凭据数量、全局安全开关 |
| API Key | 新建 Key（只显示一次，服务端只存 SHA-256）、重命名、启用/禁用、轮换、删除、编辑权限；`.env` 中配置的 Key 只读展示 |
| OAuth 客户端 | ChatGPT、Claude、Gemini 等客户端首次登录后自动登记，名称取自客户端注册信息；可启用/禁用（立即生效）、编辑权限、移除 |
| 默认策略 | 新 OAuth 客户端的初始权限，以及是否需要管理员手动启用后才能使用 |
| 接入说明 | ChatGPT / Claude / Gemini 的 OAuth 配置步骤，以及 LobeHub / Codex / Cursor / mcp-remote 的配置片段，可一键复制 |
| 审计日志 | 最近 300 条：工具调用、权限拒绝、管理操作 |

**权限模型**（每个 Key 或 OAuth 客户端单独设置）：

- **全部权限**，或按能力组授权：
  - 读取 `files.read`
  - 新建 `files.create`
  - 编辑 `files.edit`
  - 整理 `files.organize`
  - 整份覆盖 `files.overwrite`
  - 分享 `files.share`
  - 高级调用 `advanced.call`（对应 `kdocs_call`）

  未授权的工具会从客户端的工具列表中**隐藏**，强行调用也会被拒绝并记入审计。`gateway_status` 和 `kdocs_reference` 始终可用。
- **可读目录**：整个云盘，或选定文件夹及其子文件夹。搜索、列表、正文、元数据、在线链接和下载均受限制。根目录浏览展示当前可读的授权目录入口，搜索和最近文档只返回可读结果。未知通用读取及云盘级标签/角色等操作在受限模式下会被拒绝。
- **可写目录**：独立选择整个云盘，或指定文件夹及其子文件夹。写入范围不会自动赋予读取权限；复制需要源文件可读、目标目录可写。直接写入可在仅可写的目录执行，但不回读原文；需要先读取的操作（如自动判断工作表、追加行）会在写入前拒绝。
- 控制台提供两个独立的文件夹选择器；能力开关决定可使用的工具，目录配置进一步限制范围。每个方向的凭据目录分别与全局 `WPS_MCP_READ_ROOT_FOLDER_IDS` / `WPS_MCP_WRITE_ROOT_FOLDER_IDS` **取交集**。旧凭据缺少读取配置时保持读取不限制，原写入范围保留；已有客户端需要在管理页单独调整，新客户端默认权限只影响后续首次连接。
- 受限读取的分页和异步任务凭据绑定当前身份、查询和可读范围，有效期 15 分钟；服务重启或权限变化后请重新查询。过滤后某页可能为空，仍有 `next_page_token` 时可继续翻页。
- 全局安全开关（禁止删除和覆盖、禁止公开分享）对所有凭据始终生效，包括「全部权限」的凭据。

所有修改即时生效，无需重启，数据保存在 `data/access.json`（权限 600）。

移除 OAuth 客户端会永久撤销该 Client ID：已有访问令牌和刷新令牌失效，重启后也不会自动恢复。需要重新接入时，请注册或创建新的 Client ID；使用固定元数据 URL 作为 Client ID 的客户端（CIMD）也遵循此规则。临时停用请使用「禁用」。

## 安全设计

- **kdocs token 只存放在服务器上**，不会出现在工具输出、日志或审计记录里，输出时会自动脱敏。
- 网关的访问凭证和 WPS token 完全分离。客户端拿到的只是网关签发的令牌或 API Key。
- **默认拒绝不可逆操作**，包括：
  - SKILL.md 列出的各种 `delete` / `close` / `cancel` 工具
  - `verb=delete`
  - `on_name_conflict=overwrite|replace`
  - `otl.insert_content mode=replace`
  - `upload_replace_file`，包括精选工具 `replace_file_content`（即使开启备份也需要管理员设置 `WPS_MCP_ALLOW_DESTRUCTIVE=true`）
  - `otl.block_update` 参数中的删除行/列，以及更新文档根块的全文覆盖操作

  另外，kdocs-cli 本身没有删除文件的接口。
- **默认拒绝公开分享**（`scope=anyone`，以及多维表分享的 `body.share_to=anyone`）。
- 可以配置写入白名单目录：越权写入时，网关会先沿父目录链核查，不在白名单内就拒绝。
- 通用调用只将已确认的工具及查询模式认定为只读，不能通过添加 `verb=query` 绕过写入检查。批量移动逐项检查源文件及目标目录。
- 配置写入范围后，`kdocs_call` 仅接受已审阅的写入目标参数；新建必须提供 `parent_id`，移动/复制必须提供 `dst_parent_id`。未知工具和 `parent_path` 等未经支持的目标形式会被拒绝，避免无关文件参数掩盖真实落点。
- 对同一文件的写入串行执行。覆盖前自动另存一份备份。
- 审计日志 `data/audit.jsonl` 只记录调用方、工具名和文件 id 等元数据，不记录正文和 token。
- 登录失败会限速锁定（按 IP，同时有全局限制）。登录表单有 HMAC 防伪和有效期。
- 容器以非 root 运行，文件系统只读，丢弃所有 capability，端口只绑定 127.0.0.1。
- 如果只想用精选工具，设置 `WPS_MCP_ENABLE_GENERIC_CALL=false`，关闭 `kdocs_call`。
- `kdocs_call` 只能调用文档服务，不能执行 CLI 的登录、退出、升级等管理命令。

已知限制：

- kdocs token 通过 kdocs-cli 官方支持的环境变量 `KINGSOFT_DOCS_TOKEN` 传给子进程，不会出现在进程的命令行参数里。
- SSE 端点（`/sse`）面向旧客户端，请使用 API Key 认证。OAuth 的资源标识绑定在 `/mcp`。
- 复杂排版（多级样式、版式）只能通过 kdocs 提供的结构化接口修改，网关只承诺文字和数据级别的修改。

## 首轮验收清单

先在测试目录里完成以下检查：

1. `gateway_status` 返回 `kdocs_ok: true`。
2. `search_files` 能找到测试目录里的文件；`read_document` 能读取智能文档、Word 和表格。
3. `create_document` 能新建 otl、docx、xlsx，并返回链接。
4. 局部修改并回读：用 `word_set_paragraph` 改 Word 段落，用 `sheet_write_range` 写表格，用 `smart_doc_insert` 写智能文档。然后在 WPS 网页端肉眼确认。
5. 负面测试：
   - 写入白名单以外的文件被拒绝。
   - `kdocs_call` 调用 `otl.block_delete` 被拒绝。
   - 错误的 API Key 和错误的密码被拒绝。
6. 重启容器（`docker compose restart`）后，ChatGPT 连接仍然有效（OAuth 状态加密保存在 `data/fastmcp`）。
7. 换成失效的 kdocs token，工具应返回明确的 `400006` 提示。

## 开发

```bash
pip install -e '.[dev]'
pytest
```

测试用 `tests/fake_kdocs_cli.py` 模拟 kdocs-cli，覆盖以下内容：

- 工具逻辑与安全策略
- Streamable HTTP / SSE / URL Key 三种接入
- 完整的 OAuth 流程：DCR → 授权确认 → 密码登录 → 回调 → 换取令牌 → 刷新令牌
- 可选 Chromium 浏览器回归：验证密码登录后可以跨站返回 OAuth 客户端，防止 CSP 拦截重定向而 HTTP 测试漏报。运行前安装 `pip install -e '.[dev,browser]'` 和 `python -m playwright install chromium`；未安装浏览器时跳过该用例。

常用环境变量都以 `WPS_MCP_` 开头，完整列表见 `src/wps_mcp/config.py`。

## 相关项目

本项目是 **[MCP Suite](https://github.com/noaul/mcp-suite)** 自托管远程 MCP 网关合集的一部分（四套网关统一采用 Mail Hub MCP / DaMail 管理界面风格与 OAuth 2.1 免密直连体系）：

- **[Mail Hub MCP](https://github.com/noaul/cloud-mail-mcp)** — Cloudflare Workers 统一邮箱 MCP + REST API 网关（自建邮箱 + 国内/海外 DaMail）
- **[weknora-mcp](https://github.com/noaul/weknora-mcp)** — WeKnora 知识库 MCP 网关
- **[wps-mcp](https://github.com/noaul/wps-mcp)**（本仓库）— 个人 WPS / 金山文档远程 MCP 网关
- **[imgbed-mcp](https://github.com/noaul/imgbed-mcp)** — CloudFlare-ImgBed 图床远程 MCP 网关

## License

[MIT](LICENSE)
