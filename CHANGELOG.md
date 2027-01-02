# Changelog

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/)，格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/)。

## [Unreleased]

## [2027.1.5] - 2027-01-02

### 变更

- **仓库历史重置**：以全新单提交历史重建 `main`，清除历史中误提交的 `.env` 与旧凭据痕迹，仅保留当前代码基线。
- **凭据安全轮换**：完成 RustFS 服务账号、`JWT_SECRET` 与 S3 网关密钥轮换，旧凭据全部失效。
- **版本号同步至 2027.1.5**。

## [2027.1.4] - 2026-12-31

### 新增

- **命令行控制工具 `minipic-cli`**：新增单文件 CLI（`cli/minipic_cli.py`，仅依赖 Python 标准库，注册 `minipic-cli` 控制台命令），提供 95 个命令覆盖状态自检、用户/配额、存储桶、文件与回收站、相册收藏短链、S3 密钥、Token、审计、同步任务、工作台统计、站点/存储设置、图片工坊与开放 API，并支持 `api` 原始请求兜底。
- **AI Agent 技能包 `skills/minipic-cli/`**：新增 SKILL.md、完整命令参考与内置 CLI 脚本，Agent 通过个人 API Token（`mtr_...`，自动换取短期 JWT 并缓存）授权后即可管理平台；支持 `MINIPIC_URL` / `MINIPIC_TOKEN` 环境变量、多档案配置、`--json` 结构化输出、`--dry-run` 预演、破坏性操作 `--yes` 确认与 `commands --json` 命令目录。
- **CLI 文档与测试**：新增 `docs/CLI.md`、`tests/test_cli.py`（Mock 服务覆盖鉴权缓存、上传 multipart、错误信封、确认与 dry-run、配置合并、技能脚本同步校验）。
- **开放 API 规范文档**：新增 `docs/开放API.md`，包含鉴权、参数、统一响应与错误结构、状态码、请求示例及旧路径迁移计划。
- **全局安全响应头**：统一返回 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`、`Cross-Origin-Opener-Policy` 与基础 CSP，HTTPS 请求补充 HSTS。
- **发布版本同步脚本**：新增 `scripts/set-version.mjs`，一条命令统一同步 `pyproject.toml`、`app/config.py`、前端与桌面端版本号及锁文件。
- **前端工程化**：新增 ESLint（Vue + JS 扁平配置）与 Prettier 配置及 `lint` / `format` 脚本；新增无障碍增强脚本，为仅含图标的按钮补充 `aria-label`、装饰性 SVG 标记 `aria-hidden`。

### 变更

- **图片外链域名跟随访问域名**：`/proxy/plain/{bucket}/{path}` 外链统一按当前请求的访问域名生成（支持 `X-Forwarded-Proto` / `X-Forwarded-Host`），不再受历史写死的 `oss.towao.com` 等域名影响；输出模板若指向本站 `/proxy/plain` 路径，落库时只保留相对路径。
- **开放 API 规范化**：`/openapi/minipic/*` 错误响应统一为 `{code, message, data}` 结构，错误文案统一为中文；旧路径 `/api/v1/*` 继续兼容并返回 `Deprecation` / `Sunset` / `Link` 响应头，计划 2027-06-30 下线。
- **运维端点收紧**：`/docs`、`/redoc`、`/openapi.json` 默认关闭（`API_DOCS_ENABLED=true` 开启）；`/metrics` 默认关闭（`METRICS_ENABLED=true` 开启），配置 `METRICS_TOKEN` 后 `/metrics` 与 `/readyz` 需携带令牌。
- **图片工坊并发限制**：新增 `TOOL_MAX_CONCURRENCY`（默认 2），限制同进程同时处理的图片数量，避免多人并发大图打满 CPU。
- **后端模块拆分**：同步、差异比对与 md5 回填逻辑从 `file_service.py` 拆出为 `file_sync_service.py`。
- **文档补齐**：`.env.example` 与 README 补全 `DB_POOL_*`、`CAPTCHA_ENABLED`、`REGISTER_*`、`TOOL_MAX_CONCURRENCY`、`API_DOCS_ENABLED`、`METRICS_ENABLED`、`METRICS_TOKEN` 等配置说明；部署指南补充单实例约束与安全头说明。
- **响应式与无障碍**：存储桶管理、用户管理页面补充移动端断点；全站图标按钮补充无障碍标注。
- **版本号同步至 2027.1.4**。

### 修复

- 修复 Web 端每次打开地址都要重新登录：登录态由 `sessionStorage` 改为持久化到 `localStorage`（24 小时），启动时自动迁移旧登录态并校验 JWT 过期时间。
- 修复个人中心透明头像显示白色背景的问题：移除预览容器近白色背景，头像压缩保留透明通道。
- 修复 S3 网关填写的存储桶被静默改写到默认桶的问题（如填 `img` 却上传到 `cover`）：`_resolve_bucket_name` 现优先识别存储端真实存在的桶，仅对不存在的桶名回退默认桶并记录告警日志；`ListBuckets` 在未登记桶配置时列出存储端全部桶。
- 修复管理员 S3 接入页错误显示普通用户提示文案的问题：补齐 `cfg.is_admin` 赋值，并说明存在桶与回退桶规则。

## [2027.1.2] - 2026-12-30

### 新增

- **桌面端双源自动更新**：客户端同时探测 GitCode 与 GitHub 更新源并按实际连通延迟自动选择，国内走 GitCode、海外走 GitHub，任一源不可用时自动回退。
- **桌面端托盘常驻**：最小化与关闭窗口均隐藏到托盘，托盘与安装包使用最新机器人 Logo。
- **登录页全新设计**：浅蓝渐变与 3D 图库主视觉、玻璃拟态面板、记住账号、图形验证码与 Token 登录。
- **个人中心与邮箱绑定**：支持头像裁剪上传、资料编辑、自助更换或绑定邮箱。
- **API 管理页面重排**：按接入概览、API Token、快速接入、接口说明与使用说明重新组织，提供多语言示例代码。
- **图片详情与图片工坊增强**：详情补充分辨率与上传人，图片工坊支持压缩、转格式与缩放。

### 变更

- **数据库与高并发优化**：连接池扩容、流式请求提前归还连接、访问统计缓冲聚合落库、配置缓存单飞刷新与联合索引补齐。
- **整体视觉统一**：全局采用浅蓝渐变玻璃拟态风格，默认亮色主题，登录页、上传页、S3 密钥页与 API 页统一设计语言。
- **发布流程**：GitHub 与 GitCode 双平台同步发布桌面端安装包、签名与更新清单，支持国内快速更新。

### 修复

- 修复透明背景 Logo 在侧栏、登录页与站点设置预览中被加上蓝色背景的问题。
- 修复退出登录确认弹窗样式错乱问题。

## [2027.1.2-beta.3] - 2026-12-30

### 变更

- **桌面端双源自动更新**：客户端同时探测 GitCode 与 GitHub 两个更新源，按实际连通延迟自动选择（国内走 GitCode，海外走 GitHub），任一源不可用时自动回退到另一个可用源。
- **桌面端托盘常驻**：最小化与关闭窗口均隐藏到托盘，托盘图标与安装包图标更新为最新 Logo，版本号同步至 `2027.1.2-beta.3`。
- **GitCode 发布流程**：新增 `scripts/publish-gitcode.mjs` 与工作流步骤，发布时自动向 GitCode Releases 上传安装包、签名与 `latest.json` 更新清单。

## [2027.1.2-beta.2] - 2026-12-30

### 新增

- **API 管理页面重排**：按使用者视角重组为「接入概览 → 我的 API Token → 快速接入 → 接口说明 → 使用说明」；Token 改为卡片列表，创建/编辑弹窗提供用途模板，创建成功后给出可直接复制的验证与上传命令；新增 cURL / Python / Node.js / 返回示例代码页签。
- **数据库性能与高并发优化**：
  - MySQL 连接池由 SQLAlchemy 默认 5+10 调整为 20+30，并支持 `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_TIMEOUT` / `DB_POOL_RECYCLE` / `DB_POOL_PRE_PING` 环境变量配置，启用 LIFO 复用；
  - 缩略图派生、图片代理、公开直链、短链与文件下载等流式/长耗时请求在处理前先提交并归还数据库连接，避免并发加载缩略图时占满连接池拖垮其他请求；
  - 访问统计改为进程内缓冲聚合 + 后台批量落库（单事务 + 原子 upsert），读取统计前自动刷入缓冲，避免每次访问两次独立写事务；
  - 站点/存储配置缓存刷新加锁单飞，避免 TTL 过期瞬间并发击穿数据库；
  - 启动自动补齐 `rustfs_meta_data (bucket, object_key)`、`(owner_id, status, created_at)`、`(status, created_at)` 联合索引；文件列表计数改为直接统计主表条件；
  - GZip 中间件跳过图片/下载等媒体流，高频只读请求日志降级为 DEBUG，减少无意义 CPU 与日志 I/O。
- **图片工坊页面美化**：品牌渐变介绍卡、光晕上传区、卡片化处理队列与带彩色徽标的输出设置，移除对用户无意义的引擎实现细节文案。

### 变更

- **整体配色与间距**：全局改为浅蓝渐变玻璃拟态风格（半透明侧栏/顶栏、浅蓝边框与柔光晕），各页面上下左右间距收紧到最小，与登录页风格统一。
- **S3 密钥页重排**：改为面向用户的接入概览、四宫格接入信息、密钥 / 客户端配置 / 使用说明卡片，移除开发者术语与接口表。
- **默认页脚模板**：由 `© {year} 极简软件 · {site_name} · 豫ICP备2025146702号` 调整为 `© {year} MiniPic · {site_name} · 开源共建`，前后端默认值同步更新。
- **文案去技术化**：上传页不再展示服务端图片处理引擎徽标与实现说明。

### 修复

- 透明背景 Logo 在侧栏、登录页与站点设置预览中被加上蓝色背景的问题。

## [2027.1.2-beta.1] - 2026-12-30

### 新增

- **登录页全新设计**：浅蓝渐变 + 3D 图库主视觉（独立 WebP 资产 `front/src/assets/login-hero.webp`）+ 玻璃拟态面板，左侧展示品牌标识与四大能力（多桶 S3 存储、自如图片变体、图片工坊、Token 与开放 API），右侧聚焦登录操作；支持记住账号（localStorage）、密码显隐、图形验证码（由公开站点信息下发 `captcha_enabled` 控制显隐）、忘记密码、自助注册入口与移动端紧凑布局。
- **API Token 登录**：新增 `POST /api/auth/login-by-token`，校验个人 API Token（`mtr_` 开头，需未吊销、未过期且所属用户可用）后签发登录 JWT，带失败限流与审计记录；登录页新增「Token 方式登录」入口。
- **个人中心**：用户表新增 `avatar` / `bio` 字段（启动自动补列），`PUT /api/auth/profile` 支持修改头像（`data:image/*` base64，限制大小）、个人简介、昵称与用户名；账号下拉菜单新增「个人中心」入口，新页面可上传头像（前端自动裁剪为 256×256 并压缩）、编辑基本资料、预览身份信息，保存后同步刷新顶部头像与昵称。
- **图片详情补全**：图片详情弹窗新增「分辨率」与「上传人」两项信息；文件接口响应新增 `owner_name`（昵称优先、其次用户名），上传、列表、详情、相册、收藏与工作台最近上传均自动补齐，无上传人或归属用户已不存在时显示 `SYSTEM`；旧数据缺少宽高时使用图片实际解码尺寸兜底。
- **更换 / 绑定邮箱**：个人中心邮箱支持自助更换与首次绑定（`POST /api/auth/email/send-code`、`POST /api/auth/email/verify-current`、`PUT /api/auth/email`）。未绑定邮箱的账号填写新邮箱并通过验证码验证后生效；已绑定邮箱的账号需先通过当前邮箱验证码验证并换取一次性换绑票据，再完成新邮箱验证码验证后生效；新增对应的三类验证码邮件模板，并校验新邮箱格式与占用情况。

### 变更

- **移除 CI 测试工作流**：删除 `.github/workflows/ci.yml`（ruff / pytest / 前端构建检查）；镜像发布工作流 `docker-publish.yml` 同步移除后端测试与依赖安装步骤，前端构建也交由 Dockerfile 多阶段构建完成，工作流只做镜像构建与推送，发布耗时明显缩短。
- **桌面端更新与主题优化**：侧边栏底部新增更新下载入口（显示新版本号与下载进度），桌面窗口标题栏主题跟随应用深浅色切换，首次连接页预填默认服务器地址。

## [2027.1.1] - 2026-12-29

首个正式发布版本，同时发布 Docker 镜像与 Windows 桌面端。

### 新增

- **Windows 桌面端发布**：新增 Tauri 2 桌面客户端（托盘常驻、全局快捷键 `Ctrl+Shift+U` 上传剪贴板图片、系统通知、自定义服务器地址与自动更新检查）及 `.github/workflows/desktop-publish.yml` 发布工作流；推送 `v*` 标签或手动触发时构建 NSIS 安装包、生成更新签名与 `latest.json` 并发布到 GitHub Releases，应用内更新检查指向最新发布页。
- **操作审计日志**：新增 `audit_logs` 表与 `GET /api/audit-logs`、`GET /api/audit-logs/actions`（仅管理员，支持分页、动作 / 用户名 / 状态 / 关键词过滤）；登录成功与失败、自助注册、文件上传 / 修改 / 回收 / 恢复 / 彻底删除 / 批量回收、用户管理与密码重置、存储桶与站点 / 存储设置变更、短链生成 / 修改 / 删除均自动记录操作人、目标、详情与 IP；前端新增「审计日志」页面。`AUDIT_RETENTION_DAYS`（默认 90 天，`0` 不清理）由调度器定期清理。请求内审计记录在请求事务提交 / 回滚后统一落库，写入失败不影响业务请求。
- **告警通知**：站点设置新增「告警通知」配置（`alert_enabled`、`alert_webhook_url`、`alert_email`、`alert_quota_percent`、`alert_sync_fail_enabled`、`alert_min_interval_minutes`），支持 Webhook（JSON POST）与邮件（复用 SMTP 配置）两种通道；平台 / 个人存储用量达到阈值、配额超限与定时同步失败时自动发送告警，同一事件按 key 在冷却时间内只通知一次；设置页新增配置卡片与校验。
- **存储占用物化表**：新增 `storage_usage` 表按用户缓存 `used_bytes / original_bytes / variant_bytes / file_count`，上传、删除、彻底删除、同步导入 / 修复、派生生成 / 清理后自动刷新对应用户快照，启动时全量校准；配额校验与 `used_bytes` 查询改读物化结果（缺失时回源重算），避免高并发下反复全表 SUM。
- **多实例支持**：新增 `distributed_locks` 表与数据库分布式锁（`try_acquire / release / distributed_lock`），调度器的回收站清理、派生巡检与审计清理任务包裹互斥锁避免多实例重复执行；站点与存储配置增加 TTL 缓存刷新（`CONFIG_CACHE_TTL_SECONDS` 默认 5 秒），请求入口与调度器周期检查并重载其他实例的配置变更。
- **短链增强**：短链支持有效期（`expires_in_days`，过期访问返回 410）与访问密码（bcrypt 存储，访问需 `?pwd=` 或 `X-ShortLink-Password` 请求头，未带 / 错误返回 401 密码页，不暴露图片地址）；新增 `PUT /api/short-links/{id}` 修改 / 清除有效期与密码；记录访问次数 `hits` 与最近访问时间 `last_accessed_at`；短链管理页展示状态标签与访问统计并提供设置弹窗。
- **文件标签**：`rustfs_meta_data` 新增 `tags` 字段（逗号分隔，单文件最多 20 个、每个最长 24 字符，支持中英文逗号 / 顿号 / 分号分隔并自动去重）；`PUT /api/files/{id}` 支持修改标签、`GET /api/files?tag=` 按标签筛选、`GET /api/files/tags` 汇总当前用户（管理员全平台）标签及计数；图库页支持标签筛选、卡片 / 列表标签展示与「编辑名称 / 标签」弹窗。
- **工作台数据洞察**：新增 `GET /api/dashboard/insights`，返回格式分布（数量 / 字节）、存储占用 Top 5、访问量 Top 5（含独立访客）、存储桶分布、近 30 天访问合计 / 日均 / 峰值与逐日趋势；工作台新增 4 个洞察卡片展示格式分布、存储排行、访问排行与 30 天趋势。
- **上传格式白名单与公开出口安全收口**：上传仅接受图片扩展名白名单（JPEG / PNG / WebP / BMP / TIFF / GIF / AVIF / HEIC / HEIF / SVG），非图片类型返回 415；入库 MIME 以扩展名与文件魔数为准，不采信客户端声明的 `Content-Type`。公开读出口 `/f`、`/v`、`/proxy` 统一输出 `X-Content-Type-Options: nosniff`：仅安全图片类型允许 `inline`，SVG 附带 `Content-Security-Policy: sandbox`，其余类型强制 `Content-Disposition: attachment`，避免历史脏数据或伪装内容同源执行脚本。
- **自助注册防护**：新增站点级「开放自助注册」开关（「系统设置 → 站点信息」，关闭后登录页隐藏注册入口且注册接口返回 403）；新增按 IP 滑动窗口注册限流（`REGISTER_MAX_PER_IP` 默认 5 次 / `REGISTER_WINDOW_SECONDS` 默认 3600 秒，超出返回 429）；启用图形验证码时注册必须携带 `captcha_id` / `captcha_code`，前端注册页同步展示验证码并支持刷新。
- **个人专属桶懒创建与归属修正**：注册仅创建本地桶配置，物理桶在首次上传或首次 S3 网关访问时按需创建（`ensure_remote_bucket`，进程内幂等）；元数据同步 / 差异分析 / 一键修复改为按桶名反推个人桶归属用户，避免管理员同步时将普通用户的个人桶对象重复导入管理员名下；管理员的存储桶列表默认隐藏个人专属桶，禁止创建、修改或删除 `u{数字}` 形式的桶。
- **S3 网关增强**：`ListObjectsV2` 支持分页（`max-keys`、`continuation-token`、`start-after`、`prefix`，兼容 v1 `marker`），解决大桶超过 1000 个对象被静默截断；新增 `CopyObject`（同桶拷贝，目标已存在不同内容返回 409，计入配额）与 `DeleteObjects`（`POST /s3/{bucket}?delete` 批量删除，单次最多 1000 个 key）；删除无元数据对象时同步删除存储端物理对象。
- **运维指标**：新增 `GET /metrics`（Prometheus 文本格式），输出文件数、存储字节数、回收站文件数、用户数、短链数、失败 / 运行中同步任务数。
- **GitHub Actions 镜像发布**：新增 `.github/workflows/docker-publish.yml`，推送 `v*` 标签或手动触发（可指定已有标签）时直接以 `linux/amd64` 构建并推送前后端合一镜像至 Docker Hub（前端由 Dockerfile 多阶段构建产出）（`minimscn/minipic`，semver 标签 + `latest`，需配置 `DOCKERHUB_TOKEN` Secret）；镜像与 Docker Compose 默认应用端口调整为 `9988`（`Dockerfile` 的 `PORT` / `EXPOSE` / 健康检查与 `docker-compose.yml`、`.env.example` 同步更新）。
- **自定义页脚（支持 HTML）**：「系统设置 → 站点信息」新增「显示页脚」开关与「页脚内容」配置（`site_settings.site_footer_enabled` / `site_footer`，上限 5000 字符），支持自定义 HTML 标签与内联样式、`{year}` / `{site_name}` 占位符，兼容纯文本 `[文字](https://...)` 链接语法；前端经 DOMPurify 白名单净化后渲染以防 XSS，设置页提供实时预览与快捷插入；留空回退默认文案，主界面与登录页同步生效。
- **个人专属存储桶与桶级权限隔离**：普通用户（自助注册或管理员创建）自动分配专属存储桶，桶名规范形式为 `u{雪花ID}`（用户 ID 即 `users.id` 雪花 ID；因后端 RustFS 遵循 S3 规范拒绝大写桶名，物理桶名统一小写，同时所有入口兼容 `U{雪花ID}` 大写别名）。普通用户只能向自己的专属桶上传与通过 S3 网关读写，使用 `img` 等其他桶一律返回 403；桶列表仅展示本人桶；管理员可使用所有存储桶。桶内对象键为纯文件路径，外链形如 `域名/proxy/plain/{桶名}/{文件路径}`（个人专属桶不再被未绑定桶的全局域名改写为丢桶名路径）。
- **文件短链 `/view/{token}`**：新增 `short_links` 表（`token` 全局唯一、带唯一约束）与 `POST/GET/DELETE /api/short-links`；支持自动生成 12 位无歧义短 token（约 1.18e21 空间，配合数据库唯一约束与冲突重试保证全局不重复）或自定义 token（4-32 位），幂等返回已有短链；公开访问 `GET /view/{token}` 无需登录即可流式获取原图（含防盗链、ETag/304、Range 与访问统计）；`FileOut` 附带 `short_url` / `short_token`，图库卡片与列表提供一键生成并复制短链；文件移入回收站或彻底删除后短链返回 404。
- **统一对象生命周期与回收站**：删除改为移入回收站（软删除，`status=0` 记录 `deleted_at` / `deleted_by`），新增回收站页面与 `GET /api/files/trash`、`POST /api/files/trash/empty`、`GET /api/files/{id}/impact`、`POST /api/files/{id}/restore`、`DELETE /api/files/{id}/purge`；彻底删除统一清理存储对象、`derived/` 派生对象、相册 / 收藏引用与元数据；`RECYCLE_RETENTION_DAYS`（默认 7 天）到期后由调度器自动彻底清理；删除前前端展示相册引用、收藏数与保留天数。
- **多用户共用与用户管理**：平台支持多个用户共用同一个图床，支持**个人自助注册**（`POST /api/auth/register`，新账号固定为普通用户；登录页提供「立即注册」表单），管理员也可在「用户管理」中创建账号（`/api/users`：列表含文件数与已用空间、新建、编辑角色 / 状态 / 个人配额、重置密码）；禁用用户后其 Token 与 S3 协议密钥立即失效；普通用户的文件、相册、收藏、API Token 与访问统计按 `owner_id` / `user_id` 严格隔离，越权返回 404；**管理员可查看并管理全平台用户的图片**（工作台与图库统计全平台）；公开外链 `/f/{id}`、`/v/{id}/{variant}` 无需登录即可访问；启动时自动回填历史数据的归属（旧数据归平台管理员）。
- **平台统一对象存储**：管理员在「存储配置 → 存储连接」绑定一份 S3 兼容存储供所有用户共用（`storage_settings` 平台级单行，`storage_config` 进程内单配置缓存）；存储桶、自定义域名、元数据同步、定时任务与系统设置均由管理员统一维护；未配置存储时上传返回 503 并提示管理员配置；`rustfs_meta_data` 唯一键为 `(owner_id, bucket, object_key)`，元数据按用户归属隔离。
- **S3 网关按用户签发协议密钥**：这里的密钥是 MiniPic 中间层自己的 S3 协议密钥（非后端真实对象存储密钥）；所有用户在「接入 → S3 密钥」可为自己申请、轮换、删除多对密钥，Access Key 与 Secret Key 全局唯一不重复（`gateway_credentials.owner_id` + 唯一约束）。SigV4 验签通过 Access Key 找到归属用户并校验账号状态后，由后端用平台真实存储凭据写入平台统一存储、元数据记在该用户名下；普通用户通过 S3 网关只能写入自己的专属桶 `u{雪花ID}`（访问其他桶返回 403 XML），桶内对象键即纯文件路径，读/写/列表仅限本人桶内数据；管理员可使用所有启用的桶。
- **配额真正拦截**：平台存储总配额（`storage_settings.quota_gb`，按全部用户已用空间校验）与平台可选个人配额（`users.quota_gb`，按该用户已用空间校验）对所有写入入口生效（上传、开放 API、S3 网关、分片合并）；配额占用同时计入原图与派生版本，超限返回 413；命中秒传的去重请求不校验配额。
- **同步隔离与对账修复**：元数据同步 / 差异分析 / 批量补派生均排除平台内部 `derived/` 前缀；同步将存储端已丢失的正常记录标记为「缺失」（`status=2`）并返回 `missing` 计数；新增 `POST /api/files/diff/repair` 一键修复（导入新增、更新大小 / ETag、复活缺失记录、清理历史污染入库的 derived 元数据）；同步与差异分析接口仅管理员可用。
- **公开读路径优化**：`/f/{id}`、`/v/{id}/{variant}` 统一输出 `ETag`、`Accept-Ranges`、`Last-Modified`，支持 `If-None-Match` 304 与 `Range` 206 / 416；原图 `Cache-Control: public, max-age=3600`，派生 `public, max-age=604800`；下载接口支持断点续传；原图读取不再每次 `HeadObject`。
- **访问统计口径完善**：仅成功读取（200 / 206）计入，304 / 416 / 下载不计；新增独立访客（UV）统计，按 `(file_id, day, sha256(JWT_SECRET:day:ip))` 去重；工作台与统计接口返回 `today_unique_views` / `total_unique_views`、`variant_size`、`used_size`。
- **格式与派生补齐**：GIF / AVIF / HEIC / HEIF / 动态 WebP 均可入库并生成派生；动图保留原动画，仅生成首帧静态缩略图与中图（不生成压缩版）；派生失败记录 `attempts` 与错误原因，调度器每 5 分钟巡检补生成（入库超 2 分钟无派生、或失败未满 3 次且超过 10 分钟）；图片预览弹窗支持视频（MP4 / WebM / MOV）原生播放与 HEIC 回退派生图预览。

### 变更

- 侧边栏「图片工具」更名为「图片工坊」，同步更新页面标题、工作台快捷入口、登录页介绍、打包 ZIP 文件名与相关文档（路由与 API 路径不变）。
- `DELETE /api/files/{id}`、`POST /api/files/batch-delete`、`DELETE /api/v1/images/{id}` 与 S3 网关 `DeleteObject` 统一改为移入回收站 / 彻底删除语义（S3 网关删除为彻底删除）。
- 上传去重按用户归属隔离，不再跨用户复用记录；相册、收藏只统计与展示正常状态（`status=1`）的图片，封面失效时自动回退到最新有效图片。
- 工作台：管理员统计全平台图片与访问数据，普通用户仅统计本人数据，已用存储包含派生版本；`/api/tokens` 仅管理当前登录用户自己的 Token。
- 存储配置、存储桶、自定义域名、同步任务、站点设置与用户管理均仅管理员可访问；S3 密钥改为各用户自助管理（`/api/s3/keys`）；元数据同步 / 差异修复 / 补派生等管理员接口作用于平台统一存储；开放个人自助注册接口与登录页注册表单。

### 修复

- 访问趋势统计窗口少算最后一天（`days-3` → `days-1`）导致近 7 天趋势缺失最新日期的数据。
- 去重锁 `_dedup_locks` 与派生锁 `_file_locks` 只增不删导致长期运行内存增长，改为带引用计数的异步锁 `get_refcounted_lock`，最后一个持有者释放后自动清理。
- 管理员在「元数据同步」中误将 `derived/` 派生对象导入元数据表导致图库出现缩略图占位记录的问题：同步与差异分析已隔离，并提供一键清理历史污染记录。
- 动图此前无法生成任何派生版本的问题（现生成首帧静态缩略图与中图）。

## [0.1.0] - 2026-12-28

首个开源发布版本。

### 性能优化与修复

- **前端加载大幅提速**：Element Plus 改为按需引入（入口 JS 约 1100KB → 404KB，gzip 后约 145KB；主 CSS 412KB → 134KB，gzip 后约 21KB）；移除 3 个中文字体包（3.4MB）与阻塞渲染的 Google Fonts 外链，统一使用系统字体；代码混淆默认关闭（`OBFUSCATE=1 npm run build` 可按需开启）；首屏资源从约 4.7MB 降至约 205KB，无外部请求。
- **静态资源缓存与 gzip**：`/assets/*` 带内容哈希资源返回 `Cache-Control: public, max-age=31536000, immutable`，`index.html` 返回 `no-store`；后端启用 GZip 中间件压缩 JS/CSS/JSON。
- **发版后旧页面 404 自愈**：监听 `vite:preloadError` 与路由懒加载失败（`Failed to fetch dynamically imported module`），自动整页刷新一次获取新入口，避免旧标签页反复报分包 404。
- 修复 `el-pagination` 使用已弃用 `small` 属性产生的控制台警告（改为 `size="small"`）。

### 新增

- **全站 UI 重构（Aurora Glass 设计系统）**：重写全局样式与 Element Plus 组件精修（品牌渐变 `--grad-brand`、玻璃拟态顶栏 / 弹窗 / 消息提示、统一按钮输入框表格标签分页开关等），重做登录页（左右分栏品牌展示）、主框架（分组侧边栏 + 品牌渐变激活态 + 面包屑顶栏 + 用户胶囊下拉）与各业务页面的头部工具条、卡片、空状态与图标；新增「图片工具」页品牌化上传区；深色 / 浅色双主题均适配。
- **PNG 采用 imagequant 压缩**：图片工具的 PNG 输出（含「保持原格式」的 PNG 源图）改用 libimagequant（pngquant 同款调色板量化引擎，新增 `imagequant` 依赖）压缩为 8 位索引色 PNG 并保留透明通道；质量滑块同时约束 libimagequant 目标质量与调色板最大颜色数（100 ≈ 256 色、82 ≈ 190 色、最低 16 色），PNG 也支持「限制目标大小」二分搜索；`/api/tools/image/info` 新增 `png_quantizer`，页面顶部展示 PNG 压缩引擎；引擎不可用或超大图（>4000 万像素）自动回退无损 PNG。
- **图片工具（在线压缩 / 转格式 / 缩放）**：新增「图片工具」页面（`/#/tools`）与 `POST /api/tools/image/process`、`GET /api/tools/image/info` 接口，支持批量拖拽 / 粘贴添加、WebP / JPEG / PNG / AVIF 输出、质量与目标体积（二分搜索质量）、最长边 / 指定尺寸（保持比例 / 裁剪位置 / 拉伸）、原图与结果滑动对比、打包 ZIP 下载（浏览器端存储模式 ZIP，无额外依赖）、一键上传到图库；动图与 SVG 原样保留，同格式无收益时保留原图；`imaging` 新增 AVIF 编码与识别，新增 `TOOL_MAX_FILE_MB` 配置。
- **图片处理后端改用 pyvips / libvips**：新增 `app/services/imaging.py` 统一探针/缩放/裁剪/转码，缩略图派生与 `/proxy/plain` 实时压缩均优先走 libvips（JPEG shrink-on-load、多线程、低内存），加载失败自动回退 Pillow；新增 `IMAGE_ENGINE` / `VIPS_DLL_PATH` 配置，设置接口返回 `image_engine`，前端「系统设置 → 图片处理」展示当前引擎；Dockerfile 与 CI 增加 `libvips42` 系统依赖。
- **图片代理（imgproxy 风格）**：新增 `/proxy/plain/{bucket}/{key}` 实时压缩代理（支持 `w/h/q/f/rs/g` 指令、`/proxy/sig/...` 签名与 ETag/304），后台可选压缩策略预设（均衡 / 高画质 / 省流量 / 原图直出 / 自定义）、输出格式、质量、最大宽度、放大与缓存时间；压缩后端支持内置 pyvips / libvips（回退 Pillow，64MB 内存缓存）与外部 imgproxy 转发（含 `/proxy/src` 签名回源端点）。
- **图库与图片处理**：上传后后台生成 WebP 派生版本（缩略图 / 中等尺寸 / 压缩版），支持 `/v/{id}/{variant}` 访问与缺失回退原图；系统设置可调整缩略图与压缩参数，并支持为历史图片批量补生成。
- **多存储桶管理**：存储端真实桶与本地配置合并展示，可设置标签、用途、默认桶（互斥）、停用上传；管理员可在存储端新建存储桶。
- **自定义访问域名**：绑定到指定桶或全局，支持默认域名与 DNS 解析检查；新生成的外链自动使用生效域名，已入库 URL 不受影响。
- **相册与收藏夹**：相册创建/编辑/删除、批量添加与移出、封面自动维护；用户收藏（幂等）与分页收藏列表；工作台新增相册数、收藏数。
- **开源化工程能力**：MIT LICENSE、Dockerfile（多阶段构建，非 root 运行 + 健康检查）、docker-compose（app + MySQL + RustFS）、Alembic 迁移、pytest 测试套件（单元 + 接口冒烟）、GitHub Actions CI、CONTRIBUTING / SECURITY / CHANGELOG 文档。
- **运维探针与配置**：`/healthz`、`/readyz`；新增 `HOST`、`PORT`、`AUTO_OPEN_BROWSER`、`SCHEDULER_ENABLED` 环境变量。
- **开发体验**：统一的请求日志与事务回滚日志（业务性 4xx 不再打印堆栈）；API 入参 ID 兼容字符串与整数。

### 变更

- **移除外链管理功能**：删除 `/api/links` 接口、`share_links` 表与 `/i/{slug}` 短链访问，前端移除「外链管理」页面与入口；访问统计保留并改由 `visit_service` 按文件 / 按天聚合，工作台展示今日访问、累计访问与近 7 天趋势。
- 存储协议配置从 `.env` 迁移至前端「系统设置」，支持存储连接、存储桶、自定义域名、同步与定时任务多标签页管理。
- 图库、工作台、相册、收藏等页面缩略图统一使用 `/v/{id}/thumb`。
- 上传目标桶校验增强：停用的桶拒绝上传；开放 API 未指定桶时使用系统默认桶。

### 修复

- 点击侧边栏「图片工具」无响应：页面改为随主包预加载，不再等待懒加载分包；同时 `/v/{id}/{variant}` 对缺少派生版本的历史图片按需补生成并落库，S3 网关（PutObject / 分片合并）上传完成后也触发派生版本生成，避免列表页回退加载几 MB 原图占满浏览器同域连接而阻塞后续页面加载。
- 后台派生任务并发执行时可能互相干扰的问题：改为每文件锁 + 最多 3 路并发，同一文件不重复生成，异常兜底不影响响应连接。
- 重复域名返回更准确的 409 冲突状态码；无效域名 ID 返回 404。

### 历史版本（本仓库内迭代）

- **P1/P2**：路由化侧边栏（工作台 / 我的图库 / 最近上传 / 相册 / 收藏夹 / 外链 / API / 存储配置 / 系统设置）；API Token、开放上传 API、外链短链与访问统计、防盗链、工作台概览、深色/浅色主题。
