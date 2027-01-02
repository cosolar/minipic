---
name: minipic-cli
description: MiniPic 图床平台命令行管理技能。AI Agent 通过个人 API Token 授权后，用 minipic-cli 管理 MiniPic 平台：查看站点/用户/Token 状态、查询与上传文件、回收站与派生版本、相册收藏短链、用户与配额、存储桶与 S3 密钥、站点/存储设置、审计日志、同步任务、工作台统计等。当任务涉及 MiniPic 管理、图床运维、MiniPic CLI、用 Token 操作 MiniPic、批量管理图片/用户/配置时使用本技能。
---

# MiniPic CLI 管理技能

`minipic-cli` 是 MiniPic 图床平台的命令行控制工具（单文件、仅依赖 Python 标准库）。本技能让 AI Agent 在获得 API Token 授权后，安全、结构化地管理 MiniPic 平台。

## 调用方式

技能自带 CLI 脚本 `scripts/minipic_cli.py`（与仓库 `cli/minipic_cli.py` 完全一致）：

```bash
# 推荐：直接用脚本（无需安装）
python scripts/minipic_cli.py <命令> [参数] --json

# 如果环境已安装 minipic-cli 控制台命令
minipic-cli <命令> [参数] --json
```

- 在仓库工作区中执行时优先使用项目虚拟环境：`.venv/Scripts/python.exe cli/minipic_cli.py ...`（Windows）或 `.venv/bin/python cli/minipic_cli.py ...`。
- Agent 自动化场景**始终加 `--json`**：成功返回 `{"ok": true, "data": ...}`，失败返回 `{"ok": false, "error": {"code", "message", "status?", "hint?"}}`，便于程序判断。
- 完整命令与参数见 `references/commands.md`；也可运行 `commands --json` 获取整份命令目录。

## 前置：Token 授权

MiniPic 使用个人 API Token（以 `mtr_` 开头）授权。管理命令会先用 Token 换取短期 JWT（`/api/auth/login-by-token`）并缓存，Token 所属账号的权限即 CLI 权限；建议为 Agent 使用专用管理员账号或按需创建 Token，并设置有效期。

```bash
# 1) 保存服务地址与 Token（会立即校验并缓存登录态）
python scripts/minipic_cli.py config set --url https://pic.minims.cn --token mtr_xxx --json

# 2) 自检：连通性、站点信息、Token 权限、当前账号
python scripts/minipic_cli.py status --json

# 临时授权（不写本地配置，适合 CI/临时会话）
MINIPIC_URL=https://pic.minims.cn MINIPIC_TOKEN=mtr_xxx python scripts/minipic_cli.py files list --json
```

- 配置保存在 `~/.minipic/config.json`（可用 `MINIPIC_CONFIG` 指定），支持多档案：`--profile work` / `config use work`。
- 环境变量 `MINIPIC_URL`、`MINIPIC_TOKEN`、`MINIPIC_PROFILE` 优先于配置文件。
- 查看当前授权状态：`config show --json`（Token 只显示掩码，不要尝试还原或输出完整 Token）。
- 若用户尚未提供 Token：引导其登录 MiniPic 网页，在「API 管理」创建 Token 并粘贴；或由管理员执行 `tokens create --name agent --scopes upload,read,delete --expires-days 30 --json` 生成。

## 安全与执行约定

1. **破坏性操作必须显式 `--yes`**：`files purge`、`files empty-trash`、`files repair`、`tokens revoke/delete`、`s3 key-delete/rotate`、`sync task-delete`、`buckets delete`、`config delete` 等未带 `--yes` 会以退出码 `5` 中止。Agent 只有在用户明确要求或已确认影响后才可追加 `--yes`。
2. **先预览再执行**：任何写操作可加 `--dry-run --json` 查看将要发出的请求（方法、URL、请求体），不产生真实调用。
3. **修改配置先读后写**：`settings site-set` / `storage-set` 会先 `GET` 当前配置再合并提交，只需要传要改的 `key=value`；`storage-set` 未传 `secret_access_key` 时保持原 Secret 不变。
4. **权限与范围**：管理类命令走 JWT，需要管理员账号 Token；`openapi *` 命令直接使用 Token 本身，受 Token scopes（`upload`/`read`/`delete`）约束。
5. **不要回显敏感信息**：`tokens create`、`s3 key-create` 的明文密钥只出现一次；仅在用户需要时展示，不要写入持久化记忆或日志。
6. **退出码**：`0` 成功；`1` 接口错误（看 `error.message`/`error.status`）；`2` 用法错误；`3` 配置或鉴权失败；`4` 网络错误；`5` 需要 `--yes` 确认。

## 命令速查

| 命令组 | 用途 | 常用子命令 |
| --- | --- | --- |
| `status` | 连通性/身份/Token 自检 | — |
| `commands` | 命令目录（含 JSON） | — |
| `api` | 原始 HTTP 调用任意接口 | `api GET /api/files --query page=1` |
| `config` | 本地配置与档案 | `show` `set` `use` `unset` `delete` `path` |
| `auth` | 身份与 Token 信息 | `whoami` `token-info` |
| `users` | 用户与配额（管理员） | `list` `create` `update` `enable` `disable` `reset-password` |
| `buckets` | 存储桶配置 | `list` `create` `update` `delete` |
| `files` | 文件、回收站、派生、同步、修复 | `list` `get` `upload` `delete` `restore` `purge` `update` `download` `impact` `variants` `regen-variants` `process-variants` `stats` `tags` `buckets` `trash` `empty-trash` `batch-delete` `sync` `diff` `repair` `check` |
| `albums` | 相册管理 | `list` `get` `create` `update` `delete` `add-items` `remove-item` |
| `favorites` | 收藏夹 | `list` `ids` `add` `remove` |
| `shortlinks` | 图片短链 | `list` `create` `update` `delete` |
| `s3` | S3 网关密钥 | `config` `keys` `key-create` `key-rotate` `key-delete` `rotate` |
| `tokens` | 个人 API Token | `list` `create` `update` `revoke` `delete` |
| `audit` | 审计日志（管理员） | `list` `actions` |
| `sync` | 同步与定时任务 | `stats` `logs` `tasks` `tasks-stats` `task` `task-create` `task-update` `task-delete` `task-run` `task-reschedule` |
| `dashboard` | 工作台数据 | `overview` `insights` |
| `settings` | 站点/存储/邮件设置（管理员） | `site-get` `site-set` `storage-get` `storage-set` `storage-test` `email-test` |
| `tools` | 图片工坊 | `image-info` `image-process` |
| `openapi` | 开放 API（Token scopes） | `me` `files` `upload` `delete` |

## 典型工作流

```bash
# 1) 平台巡检：连通性 + 概览 + 存储统计 + 审计异常
python scripts/minipic_cli.py status --json
python scripts/minipic_cli.py dashboard overview --json
python scripts/minipic_cli.py files stats --json
python scripts/minipic_cli.py audit list --status failure --page-size 10 --json

# 2) 查找并清理文件（先查询，再软删除，必要时恢复/彻底删除）
python scripts/minipic_cli.py files list --keyword logo --ext png --page-size 20 --json
python scripts/minipic_cli.py files delete <file_id> --json           # 移入回收站
python scripts/minipic_cli.py files restore <file_id> --json          # 恢复
python scripts/minipic_cli.py files purge <file_id> --yes --json      # 彻底删除
python scripts/minipic_cli.py files empty-trash --yes --json          # 清空回收站

# 3) 上传图片并给用户短链
python scripts/minipic_cli.py files upload ./banner.png --bucket img --json
python scripts/minipic_cli.py shortlinks create <file_id> --expires-days 7 --json

# 4) 用户与配额管理（管理员）
python scripts/minipic_cli.py users list --json
python scripts/minipic_cli.py users create --username designer --password '***' --role user --quota-gb 20 --json
python scripts/minipic_cli.py users update <user_id> --quota-gb 50 --json

# 5) 修改站点配置（只传要改的 key，自动合并当前配置）
python scripts/minipic_cli.py settings site-get --json
python scripts/minipic_cli.py settings site-set site_name=我的图床 register_enabled=false --json
python scripts/minipic_cli.py settings storage-test --json

# 6) 为 Agent 创建独立 Token（明文仅返回一次）
python scripts/minipic_cli.py tokens create --name agent-ci --scopes upload,read,delete --expires-days 30 --json

# 7) 同步与修复（仅管理员）
python scripts/minipic_cli.py files diff --bucket img --json
python scripts/minipic_cli.py files sync --bucket img --fill-size --json
python scripts/minipic_cli.py files repair --bucket img --yes --json

# 8) 任意接口兜底（命令未覆盖时使用）
python scripts/minipic_cli.py api GET /api/dashboard/insights --json
python scripts/minipic_cli.py api PUT /api/users/123 --data '{"quota_gb": 30}' --json
```

## 排障要点

- **退出码 3 / `code=config|auth`**：未配置地址或 Token、Token 无效；重新 `config set` 或检查 `MINIPIC_TOKEN`。
- **HTTP 401**：Token 已过期/吊销/所属账号被禁用；HTTP 403：需要管理员或权限不足。
- **登录被限流**：CLI 会缓存 JWT 到 `~/.minipic/config.json`，正常不会频繁触发 `login-by-token`；若频繁出现 429 请检查 IP 限流。
- **域名与外链**：官方访问域名为 `https://pic.minims.cn`，`config set --url` 写实际访问域名即可；多域名部署时开放 API 返回的图片外链会自动跟随请求域名。
- **不确定参数**：先看 `python scripts/minipic_cli.py <组> <动作> --help`，或查 `references/commands.md`。
