# MiniPic CLI 控制命令工具

`minipic-cli` 是 MiniPic 图床平台的命令行控制工具，面向终端用户、脚本与 AI Agent。单文件实现（`cli/minipic_cli.py`），只依赖 Python 3.10+ 标准库，可直接复制到任意机器运行。

配套的 AI Agent 技能包位于 `skills/minipic-cli/`，Agent 通过个人 API Token 授权后即可管理平台。

## 快速开始

```bash
# 方式一：仓库内直接运行（无需安装）
python cli/minipic_cli.py status --json

# 方式二：安装为控制台命令（开发环境）
pip install -e .
minipic-cli status --json
```

### 1. 创建 Token

登录 MiniPic 网页 → 左下角/顶部「API 管理」→ 新建 Token（名称、scopes、有效期）。明文只显示一次，形如 `mtr_xxxxxxxx...`。

> 管理类命令以 Token 所属账号的权限执行（Token 自动换取短期 JWT），管理员 Token 可管理全平台；`openapi *` 命令直接使用 Token 本身，受 `scopes`（`upload` / `read` / `delete`）限制。建议为 Agent 使用专用账号或带有效期的 Token。

### 2. 保存并校验

```bash
# 保存到 ~/.minipic/config.json（Windows: %USERPROFILE%\.minipic\config.json），并立即验证连通性与登录态
minipic-cli config set --url https://pic.minims.cn --token mtr_xxx --json

# 查看/自检
minipic-cli config show --json
minipic-cli status --json
```

- 多环境：`--profile prod` / `config use prod`；文件可被 `MINIPIC_CONFIG` 重定向。
- 临时授权（不落盘）：`MINIPIC_URL=https://pic.minims.cn MINIPIC_TOKEN=mtr_xxx minipic-cli files list --json`。

### 3. 常用示例

```bash
minipic-cli files list --page-size 10 --json
minipic-cli files upload ./banner.png --bucket img --json
minipic-cli files delete <file_id> --json            # 移入回收站
minipic-cli files purge <file_id> --yes --json       # 彻底删除
minipic-cli users list --json
minipic-cli settings site-set site_name=我的图床 --json
minipic-cli dashboard overview --json
minipic-cli audit list --page-size 10 --json
```

## 鉴权机制

```
minipic-cli config set ──> GET /openapi/minipic/me       校验 Token 有效性与 scopes
                     └──> POST /api/auth/login-by-token  换取 JWT 并缓存到配置档案（默认 24h，提前 60s 刷新）
管理命令 ──> Authorization: Bearer <JWT>  ──> /api/*
openapi * ──> Authorization: Bearer <mtr_ token> ──> /openapi/minipic/*
```

- JWT 过期或缓存缺失时自动重新换取，无需手动登录。
- Token 无效/过期/吊销或账号被禁用时返回退出码 `3`（配置/鉴权）或 `1`（HTTP 401/403），并给出排查提示。
- Token 只写入本地配置文件（POSIX 下权限 600），CLI 输出一律掩码，不会在日志或 JSON 中回显完整 Token。

## 全局选项与输出约定

| 选项 | 说明 |
| --- | --- |
| `--url` / `--token` / `--profile` | 单次覆盖服务地址 / Token / 档案 |
| `--json` | 结构化输出：成功 `{"ok": true, "data": ...}`，失败 `{"ok": false, "error": {"code","message","status?","hint?"}}` |
| `--yes` / `-y` | 跳过破坏性操作确认 |
| `--dry-run` | 只展示将要发送的请求，不实际执行 |
| `--timeout` | 请求超时（秒，默认 30） |

不加 `--json` 时输出人类可读文本：列表渲染为对齐表格并附带分页信息，对象按 `key: value` 输出。

退出码：

| 退出码 | 含义 |
| --- | --- |
| `0` | 成功 |
| `1` | 接口错误（`error.status` 为 HTTP 状态码） |
| `2` | 用法错误（参数不合法、未知配置项等） |
| `3` | 配置或鉴权错误（未配置地址/Token、Token 换取 JWT 失败） |
| `4` | 网络错误（地址不可达、超时） |
| `5` | 需要 `--yes` 确认的操作被中止 |

## 命令总览

共 95 个命令，完整参数与字段说明见 [`skills/minipic-cli/references/commands.md`](../skills/minipic-cli/references/commands.md)，也可运行 `minipic-cli commands --json` 获取机器可读目录。

| 命令组 | 子命令 | 说明 |
| --- | --- | --- |
| `status` | — | 连通性、站点信息、Token 权限、当前账号自检 |
| `commands` | — | 命令目录（含 JSON） |
| `api` | — | 原始 HTTP 调用任意接口（`--data`、`--query`、`--auth`） |
| `config` | `show` `set` `use` `unset` `delete` `path` | 本地配置与多档案 |
| `auth` | `whoami` `token-info` | 当前账号 / Token 信息 |
| `users` | `list` `create` `update` `enable` `disable` `reset-password` | 用户、角色、配额（管理员） |
| `buckets` | `list` `create` `update` `delete` | 存储桶本地配置 |
| `files` | `list` `get` `upload` `delete` `restore` `purge` `update` `download` `impact` `variants` `regen-variants` `process-variants` `stats` `tags` `buckets` `trash` `empty-trash` `batch-delete` `sync` `diff` `repair` `check` | 文件、回收站、派生版本、同步与修复 |
| `albums` | `list` `get` `create` `update` `delete` `add-items` `remove-item` | 相册 |
| `favorites` | `list` `ids` `add` `remove` | 收藏夹 |
| `shortlinks` | `list` `create` `update` `delete` | 图片短链 |
| `s3` | `config` `keys` `key-create` `key-rotate` `key-delete` `rotate` | S3 兼容网关密钥 |
| `tokens` | `list` `create` `update` `revoke` `delete` | 个人 API Token |
| `audit` | `list` `actions` | 审计日志（管理员） |
| `sync` | `stats` `logs` `tasks` `tasks-stats` `task` `task-create` `task-update` `task-delete` `task-run` `task-reschedule` | 同步日志与定时任务 |
| `dashboard` | `overview` `insights` | 工作台统计 |
| `settings` | `site-get` `site-set` `storage-get` `storage-set` `storage-test` `email-test` | 站点、存储与邮件设置（管理员） |
| `tools` | `image-info` `image-process` | 图片工坊（压缩/转格式/缩放） |
| `openapi` | `me` `files` `upload` `delete` | 开放 API（Token scopes） |

写操作说明：
- `settings site-set` / `storage-set` 先读取当前配置再合并提交，只需传入要改的 `key=value`；未知字段会被拒绝；`storage-set` 未传 `secret_access_key` 时保留原 Secret。
- 破坏性操作（`files purge`、`files empty-trash`、`files repair`、`tokens revoke/delete`、`s3 key-delete/rotate`、`sync task-delete`、`buckets delete`、`config delete`）必须显式 `--yes`，否则以退出码 `5` 中止且不发送请求。
- 命令未覆盖的接口用 `api` 兜底：`minipic-cli api PUT /api/users/123 --data '{"quota_gb": 30}' --json`。

## AI Agent 技能包

`skills/minipic-cli/` 包含：

```
skills/minipic-cli/
├── SKILL.md                    # 技能说明：授权、调用方式、安全约定、速查与工作流
├── references/commands.md      # 完整命令、参数与设置字段参考
└── scripts/minipic_cli.py      # 与 cli/minipic_cli.py 一致的独立脚本（测试强制同步）
```

安装到用户级技能目录（WorkBuddy 等支持该目录的 Agent 会自动发现）：

```bash
# Windows (Git Bash)
mkdir -p ~/.workbuddy/skills && cp -r skills/minipic-cli ~/.workbuddy/skills/
# macOS / Linux
mkdir -p ~/.workbuddy/skills && cp -r skills/minipic-cli ~/.workbuddy/skills/
```

Agent 侧最小使用方式：

```bash
python ~/.workbuddy/skills/minipic-cli/scripts/minipic_cli.py config set --url https://pic.minims.cn --token mtr_xxx --json
python ~/.workbuddy/skills/minipic-cli/scripts/minipic_cli.py status --json
```

要点：Agent 自动化一律加 `--json`；先 `--dry-run` 预演，破坏性操作得到确认后再 `--yes`；不要输出完整 Token 或一次性密钥。

## 维护与扩展

- 修改 `cli/minipic_cli.py` 后需同步复制到 `skills/minipic-cli/scripts/minipic_cli.py`，`tests/test_cli.py::test_skill_script_matches_cli` 会校验两者一致。
- 新增命令：在 `cli/minipic_cli.py` 写处理器函数 `cmd_xxx(args, ctx)`（通过 `ctx.client.request(...)` 调接口），在 `build_parser()` 中用 `_leaf(...)` 注册即可，`commands` 目录会自动收录。
- 运行测试：`pytest tests/test_cli.py`（使用本地 Mock HTTP 服务，不依赖真实平台）。
