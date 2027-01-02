# MiniPic CLI 命令参考

运行 `minipic-cli <命令> --help` 可查看任意命令的完整参数；`minipic-cli commands --json` 返回全部命令目录。

## 全局选项

| 选项 | 说明 |
| --- | --- |
| `--url URL` | 覆盖服务地址（优先级高于配置与环境变量） |
| `--token TOKEN` | 覆盖 API Token（`mtr_...`） |
| `--profile NAME` | 选择配置档案（默认 `default`，也可用 `MINIPIC_PROFILE`） |
| `--json` | 以 JSON 输出：成功 `{"ok": true, "data": ...}`，失败 `{"ok": false, "error": {"code","message","status?","hint?"}}` |
| `--yes`, `-y` | 跳过破坏性操作的确认 |
| `--dry-run` | 只输出将要发送的请求（方法、URL、鉴权方式、请求体），不发真实请求 |
| `--timeout SEC` | 请求超时秒数，默认 30 |

全局选项可写在命令前或子命令后，例如 `minipic-cli --json files list` 与 `minipic-cli files list --json` 等价。

环境变量：`MINIPIC_URL`、`MINIPIC_TOKEN`、`MINIPIC_PROFILE`、`MINIPIC_CONFIG`（配置文件路径，默认 `~/.minipic/config.json`）。

退出码：`0` 成功；`1` 接口错误；`2` 用法错误；`3` 配置/鉴权错误；`4` 网络错误；`5` 需要 `--yes` 确认。

鉴权机制：
- 管理命令使用 `POST /api/auth/login-by-token` 用 Token 换取 JWT 并缓存（默认有效期 24h，提前 60s 刷新），写入配置档案；缓存失效后自动重新登录。
- `openapi *` 命令直接以 `Authorization: Bearer <token>` 调用 `/openapi/minipic/*`，受 Token scopes（`upload` / `read` / `delete`）限制。

---

## 根级命令

| 命令 | 说明 |
| --- | --- |
| `status` | 依次检查 `/healthz`、`/api/site/info`、`/openapi/minipic/me`、`/api/auth/me`，输出服务、站点、Token、当前用户概览 |
| `commands` | 列出全部命令与简介；配合 `--json` 得到机器可读目录 |
| `api <METHOD> <PATH> [--data JSON\|@file] [--query k=v ...] [--auth jwt\|token\|none]` | 直接调用任意接口；`--data` 支持 JSON 字符串或 `@文件路径`；`--auth` 默认 `jwt` |

## config：本地配置与档案

| 命令 | 说明 |
| --- | --- |
| `config show` | 查看配置文件路径、当前档案、地址、Token 掩码、JWT 缓存状态、生效的环境变量 |
| `config set --url URL --token TOKEN [--use] [--no-verify]` | 保存配置并即时校验（`/openapi/minipic/me` + 换取 JWT），成功后缓存登录态；`--no-verify` 跳过校验；`--use` 设为默认档案 |
| `config use <name>` | 切换默认档案 |
| `config unset` | 清除当前档案的 Token 与 JWT 缓存 |
| `config delete <name> --yes` | 删除本地档案（不影响服务端 Token） |
| `config path` | 打印配置文件路径与是否存在 |

配置文件结构：

```json
{
  "default_profile": "default",
  "profiles": {
    "default": {
      "url": "https://pic.minims.cn",
      "token": "mtr_xxx",
      "jwt": "eyJ...",
      "jwt_exp": 1798761600
    }
  }
}
```

## auth：身份与 Token

| 命令 | 说明 |
| --- | --- |
| `auth whoami` | `GET /api/auth/me`，返回账号、角色、昵称、配额等 |
| `auth token-info` | `GET /openapi/minipic/me`，返回 Token 前缀、scopes、有效期、使用情况 |

## users：用户管理（管理员）

| 命令 | 参数 | 说明 |
| --- | --- | --- |
| `users list` | — | 用户列表（含文件数与占用） |
| `users create` | `--username` `--password` `[--nickname]` `[--role user\|admin]` `[--quota-gb N]` | 新建用户 |
| `users update <user_id>` | `[--nickname]` `[--role]` `[--status 1\|0]` `[--quota-gb N]` | 修改角色、状态、昵称、个人配额 |
| `users enable <user_id>` / `users disable <user_id>` | — | 启用 / 禁用用户（`status` 置 1/0） |
| `users reset-password <user_id>` | `--password NEW` | 管理员重置用户密码 |

## buckets：存储桶配置

| 命令 | 参数 |
| --- | --- |
| `buckets list` | — |
| `buckets create <name>` | `[--label]` `[--purpose]` `[--default]` |
| `buckets update <name>` | `[--label]` `[--purpose]` `[--default/--no-default]` `[--enabled/--no-enabled]` |
| `buckets delete <name> --yes` | 仅移除本地配置，不删除存储端桶与对象 |

## files：文件、回收站、派生、同步

| 命令 | 参数 | 说明 |
| --- | --- | --- |
| `files list` | `[--page] [--page-size] [--keyword] [--ext] [--bucket] [--md5] [--min-size] [--max-size] [--start-date] [--end-date] [--tag] [--sort-by] [--order asc\|desc]` | 多条件分页查询 |
| `files get <file_id>` | — | 单条文件详情 |
| `files upload <file>` | `[--bucket B]` | 上传文件（multipart）到当前用户可用桶 |
| `files delete <file_id>` | `[--purge]` | 默认移入回收站；`--purge` 彻底删除（需 `--yes`） |
| `files restore <file_id>` | — | 从回收站恢复 |
| `files purge <file_id> --yes` | — | 彻底删除（不可恢复） |
| `files update <file_id>` | `[--name]` `[--remark]` `[--tags a,b]` | 修改文件名/备注/标签；`--tags ""` 清空 |
| `files download <file_id>` | `[-o PATH]` | 下载原始文件，默认按原文件名保存到当前目录 |
| `files impact <file_id>` | — | 删除前查看相册/收藏引用与保留天数 |
| `files variants <file_id>` | — | 查看已生成的派生版本（缩略图/压缩版） |
| `files regen-variants <file_id>` | — | 重新生成派生版本 |
| `files process-variants` | `[--limit N]` | 批量为缺少缩略图的文件补生成派生 |
| `files stats` | — | 文件总体统计（总大小、数量、配额） |
| `files tags` | — | 已使用标签及数量 |
| `files buckets` | — | 所有桶及文件数量 |
| `files trash` | `[--page] [--page-size]` | 回收站列表（管理员可见全平台） |
| `files empty-trash --yes` | — | 清空回收站（不可恢复） |
| `files batch-delete <id> [<id>...]` | — | 批量移入回收站（可恢复） |
| `files sync` | `[--bucket] [--prefix] [--force] [--fill-size]` | 从对象存储同步元数据到数据库 |
| `files diff` | `[--bucket] [--prefix]` | 与对象存储差异分析（仅管理员） |
| `files repair --yes` | `[--bucket] [--prefix]` | 一键修复差异（仅管理员） |
| `files check --md5 MD5` | `[--bucket]` | 秒传预检：按 md5+bucket 查重 |

## albums：相册

| 命令 | 参数 |
| --- | --- |
| `albums list` | — |
| `albums get <album_id>` | — |
| `albums create` | `--name 名称 [--description 描述]` |
| `albums update <album_id>` | `[--name] [--description] [--cover-file-id ID] [--clear-cover]` |
| `albums delete <album_id>` | 删除相册（不删除图片） |
| `albums add-items <album_id> <file_id>...` | 添加图片到相册 |
| `albums remove-item <album_id> <file_id>` | 从相册移除图片 |

## favorites：收藏夹

| 命令 | 参数 |
| --- | --- |
| `favorites list` | `[--page] [--page-size]` |
| `favorites ids` | — |
| `favorites add <file_id>` | — |
| `favorites remove <file_id>` | — |

## shortlinks：图片短链

| 命令 | 参数 |
| --- | --- |
| `shortlinks list` | `[--file-id ID]` |
| `shortlinks create <file_id>` | `[--token 自定义] [--renew] [--expires-days N] [--password 访问密码]` |
| `shortlinks update <link_id>` | `[--expires-days N] [--clear-expiry] [--password P] [--clear-password]` |
| `shortlinks delete <link_id>` | — |

## s3：S3 兼容网关

| 命令 | 参数 | 说明 |
| --- | --- | --- |
| `s3 config` | — | 获取网关接入信息与当前用户密钥 |
| `s3 keys` | — | 列出当前用户密钥 |
| `s3 key-create` | `[--name]` | 新建一对网关密钥 |
| `s3 key-rotate <key_id>` | — | 轮换指定密钥 |
| `s3 key-delete <key_id> --yes` | — | 删除密钥（旧密钥立即失效） |
| `s3 rotate --yes` | — | 轮换当前用户最早的一对密钥（兼容旧接口） |

## tokens：个人 API Token

| 命令 | 参数 | 说明 |
| --- | --- | --- |
| `tokens list` | — | 列出当前用户的 Token（不含明文） |
| `tokens create --name N` | `[--scopes upload,read,delete] [--expires-days N]` | 创建 Token，明文仅返回一次 |
| `tokens update <token_id>` | `[--name] [--scopes ...] [--expires-days N] [--clear-expires]` | 修改名称/权限/有效期 |
| `tokens revoke <token_id> --yes` | — | 吊销 Token |
| `tokens delete <token_id> --yes` | — | 删除 Token 记录 |

## audit：审计日志（管理员）

| 命令 | 参数 |
| --- | --- |
| `audit list` | `[--page] [--page-size] [--action] [--username] [--keyword] [--status success\|failure]` |
| `audit actions` | 列出全部审计动作类型 |

## sync：同步与定时任务

| 命令 | 参数 | 说明 |
| --- | --- | --- |
| `sync stats` | — | 同步总次数、成功/失败/进行中、最近一次同步 |
| `sync logs` | `[--page] [--page-size] [--status]` | 同步日志列表 |
| `sync tasks` | `[--page] [--page-size] [--enabled 1\|0] [--keyword]` | 定时任务列表 |
| `sync tasks-stats` | — | 任务数、启用数、执行中、失败任务、今日执行 |
| `sync task <task_id>` | — | 单个任务详情 |
| `sync task-create` | `--name N --bucket B --cron EXPR [--prefix] [--force] [--enabled/--no-enabled]` | 新建定时任务 |
| `sync task-update <task_id>` | `[--name] [--bucket] [--cron] [--prefix] [--force/--no-force] [--enabled/--no-enabled]` | 修改定时任务 |
| `sync task-delete <task_id> --yes` | — | 删除定时任务 |
| `sync task-run <task_id>` | — | 立即执行一次（不影响排程） |
| `sync task-reschedule <task_id>` | — | 按当前时刻重算下次执行时间 |

## dashboard：工作台数据

| 命令 | 说明 |
| --- | --- |
| `dashboard overview` | 工作台概览 |
| `dashboard insights` | 格式分布、热点图片、存储排行、桶分布与访问峰值 |

## settings：站点、存储与邮件（管理员）

| 命令 | 说明 |
| --- | --- |
| `settings site-get` | 获取站点图床策略（注册、防盗链、图片处理、代理、站点信息、SMTP、告警） |
| `settings site-set KEY=VALUE ...` | 先读取当前配置、合并修改项后整单提交；值按 JSON 标量解析（`true`/`false`/数字/JSON 数组），未知字段会被拒绝；支持字段：`register_enabled` `hotlink_enabled` `hotlink_allow_empty` `hotlink_whitelist` `image_process_enabled` `thumb_max_width` `medium_max_width` `compress_enabled` `compress_max_width` `compress_quality` `proxy_enabled` `proxy_engine` `proxy_preset` `proxy_format` `proxy_quality` `proxy_max_width` `proxy_upscale` `proxy_cache_max_age` `proxy_public_base_url` `proxy_sign_key` `proxy_sign_salt` `proxy_imgproxy_url` `proxy_imgproxy_key` `proxy_imgproxy_salt` `site_name` `site_subtitle` `site_subtitle_align` `site_logo` `site_footer_enabled` `site_footer` `smtp_enabled` `smtp_host` `smtp_port` `smtp_username` `smtp_password` `smtp_encryption` `smtp_from_email` `smtp_from_name` `alert_enabled` `alert_webhook_url` `alert_email` `alert_quota_percent` `alert_sync_fail_enabled` `alert_min_interval_minutes` |
| `settings storage-get` | 获取平台对象存储配置（Secret 不回传） |
| `settings storage-set KEY=VALUE ...` | 合并提交；支持字段：`protocol` `endpoint_url` `access_key_id` `secret_access_key` `region_name` `acl` `addressing_style` `output_url_pattern` `upload_path_pattern` `quota_gb` `max_upload_size_mb`；未传 `secret_access_key` 时保留原 Secret |
| `settings storage-test [KEY=VALUE ...]` | 测试存储连接，可附带未保存的临时配置 |
| `settings email-test --to EMAIL` | 发送测试邮件 |

## tools：图片工坊

| 命令 | 参数 |
| --- | --- |
| `tools image-info` | 查看处理引擎、支持格式与限制 |
| `tools image-process <file> -o out.webp` | `[--fmt webp\|jpeg\|png\|auto] [--quality N] [--max-width N] [--max-height N] [--resize fit\|fill\|inside\|outside\|force] [--allow-upscale/--no-allow-upscale] [--target-kb N] [--gravity ce]` |

## openapi：开放 API（直接使用 Token）

| 命令 | 参数 | 说明 |
| --- | --- | --- |
| `openapi me` | — | 校验 Token 并返回权限信息 |
| `openapi files` | `[--page] [--page-size] [--bucket] [--keyword]` | 文件列表（需 `read` scope） |
| `openapi upload <file>` | `[--bucket B]` | 上传（需 `upload` scope） |
| `openapi delete <file_id>` | — | 删除（需 `delete` scope） |

> 开放 API 成功响应统一为 `{"code": 0, "message": "...", "data": ...}`，与后台接口的裸 JSON 结构不同。

## 人工可读输出

不加 `--json` 时：
- 列表数据（数组，或含 `items`/`files`/`logs`/`tasks` 等字段的对象）输出为对齐表格，分页字段（`total`/`page`/`page_size` 等）打印在表格上方。
- 键值对象逐行输出 `key: value`，嵌套对象缩进格式化。
- 请求失败时错误信息输出到 stderr，并附带排查提示。
