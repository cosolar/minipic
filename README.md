<div align="center">
  <img src="docs/logo.webp" alt="MiniPic 极简图库" width="360" />

  <h1>MiniPic · 极简图库</h1>

  <p><b>轻量 · 开源 · 自托管图床平台</b><br/>让 S3 对象存储，拥有优雅的图片管理与分发入口</p>

  <p>
    <a href="https://github.com/cosolar/minipic/releases"><img src="https://img.shields.io/github/v/release/cosolar/minipic?style=flat-square&logo=github&logoColor=white&label=release&color=1677ff" alt="Release" /></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-22c55e?style=flat-square" alt="License" /></a>
    <img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Vue-3-42b883?style=flat-square&logo=vuedotjs&logoColor=white" alt="Vue 3" />
    <img src="https://img.shields.io/badge/Docker-Ready-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker" />
    <img src="https://img.shields.io/badge/Desktop-Tauri%202-24C8DB?style=flat-square&logo=tauri&logoColor=white" alt="Tauri 2" />
  </p>

  <p><a href="https://pic.minims.cn"><b>🌐 演示站点：https://pic.minims.cn</b></a></p>

  <img src="docs/banner.webp" alt="MiniPic 极简图库 —— 轻量 · 开源 · 自托管图床平台" width="100%" />
</div>

> **MiniPic（极简图库）是一个轻量、开源自托管的图床平台。** 管理员配置一个 S3 兼容对象存储（RustFS / MinIO / AWS S3 / 云厂商 S3 等）作为平台统一存储，多个用户共用这个图床；平台负责图片元数据索引、图片处理、外链分发与 S3 兼容网关，文件本体始终保存在你配置的对象存储中。
>
> 技术形态：FastAPI + Vue 3 + aioboto3，前端构建产物由后端统一托管，单进程即可运行；元数据存于 MySQL / SQLite。

## 产品定位与核心概念

### 一句话理解

> **对象存储负责「放文件」，MiniPic 负责「管文件、给入口、做处理」。**

传统图床把「文件存储 + 元数据 + 访问入口」打包在一起，用户被迫把图片托管在服务商那里。MiniPic 把存储层独立出来：对象存储由你自己部署或购买（管理员在后台绑定一次），平台只保存索引与规则，对外提供统一的图片管理界面、外链、API 与 S3 网关。你可以把它理解为「架在自己对象存储之上的图床平台」：**一次配置存储，多人登录使用**。

### 它是什么 / 不是什么

| 是 | 不是 |
|---|---|
| 建立在对象存储之上的**图床平台**：索引、分发、处理 | 对象存储服务 / 云厂商，不提供存储空间 |
| 单站点多用户图床：管理员配置统一存储，用户可自助注册，多账号一起用 | 每个用户自带存储的多租户 SaaS 平台 |
| 图片元数据索引与资产管理（图库、相册、收藏、回收站） | 本地相册软件或网盘替代品 |
| S3 兼容网关：PicGo / rclone / AWS SDK 可直接对接 | 只能用专属客户端上传的封闭服务 |
| 图片派生、实时压缩、格式转换的处理层 | 专业图像编辑工具（不做精修 / 设计） |
| 可单进程、可 Docker 自托管 | 必须依赖平台方云服务的 SaaS |

### 核心概念

| 概念 | 说明 |
|---|---|
| **管理员（admin）** | 平台所有者。负责在「存储配置」中绑定平台统一的对象存储、维护存储桶、配置站点策略，并在「用户管理」中管理账号与个人配额（S3 网关协议密钥由每个用户各自管理）。管理员可查看并管理全平台用户的图片。 |
| **用户（user）** | 个人注册者（登录页「立即注册」自助注册）或管理员创建的普通账号。登录后可使用图库、上传、相册、收藏、图片工坊、API Token 等功能，上传的图片写入平台统一存储；只能查看与管理自己的图片。 |
| **存储连接** | 全平台唯一的一份 S3 连接配置（Endpoint / AK / SK / Region / ACL / 路径与输出 URL 模板 / 配额 / 上传上限），由管理员在「系统 → 存储配置 → 存储连接」维护，保存后立即生效；所有用户共用。未配置存储时上传返回 503 并提示管理员配置。 |
| **存储桶** | 平台统一对象存储里的桶。管理员可同步存储端真实桶，并登记标签、用途、默认桶、是否允许上传；所有用户共用同一套存储桶。 |
| **元数据** | 平台数据库只存**索引**：对象属于哪个用户、在哪个桶、object key、大小、MD5、ETag、尺寸、外链、状态等；不存文件本体。 |
| **派生版本** | 上传后由后台任务在同一个桶的 `derived/{file_id}/{kind}.webp` 生成 `thumb` / `medium` / `compressed` 等版本，源文件保持不变。 |
| **公开读路径** | `/f/{id}` 原图、`/v/{id}/{variant}` 派生图、`/view/{token}` 短链、`/proxy/plain/{bucket}/{key}` 实时处理代理（也支持 `U{雪花ID}` 大写桶名别名）。统一经过防盗链与访问统计，支持 ETag / 304 / Range。 |
| **API Token** | 开放 API（`/openapi/minipic/*`）凭证，每个用户管理自己的 Token，按 `upload / read / delete` 最小权限授权，可设有效期、可吊销。 |
| **S3 网关** | 平台内置的 S3 兼容入口（`/s3/*`，SigV4 签名），供 PicGo 等 S3 客户端使用。密钥是平台自己签发的**协议接入密钥**（非后端真实存储密钥），每个用户可申请多对、全局唯一；网关按 Access Key 识别用户，上传对象写入平台统一存储，元数据归属该用户。 |
| **数据隔离** | 普通用户注册/创建后自动分配专属物理存储桶（规范桶名 `u{用户雪花ID}`，兼容 `U{雪花ID}` 写法），只能向自己的专属桶上传/读写（使用其他桶返回 403），只能看到自己的桶内数据；管理员可使用所有存储桶并查看/管理全平台图片。文件路径为 `{桶名}/{文件路径}`，外链形如 `域名/proxy/plain/{桶名}/{文件路径}` 或 `域名/view/{短链token}`，无需登录即可访问。 |
| **配额** | 平台存储总配额（存储连接中的 `quota_gb`，按全部用户已用空间校验）+ 可选的个人配额（用户管理中的 `users.quota_gb`）；原图与派生版本一并计入，所有写入入口都会拦截，超限返回 413。 |

### 核心设计原则

1. **存储统一，用户隔离**：一个平台绑定一份对象存储，所有用户共用；元数据按 `owner_id` 隔离，普通用户之间互不可见，管理员可查看全平台图片。
2. **管理员管平台、可查看全平台图片**：管理员配置存储、维护站点策略、管理账号，并可查看/管理所有用户的图片；普通用户的图库、相册、收藏等资产只属于自己。
3. **一套对象生命周期**：删除即软删入回收站（可恢复 / 彻底删除 / 到期自动清理）；彻底删除时对象、派生版本、相册与收藏引用一并清理。
4. **读路径统一收口**：外链访问都经过平台，防盗链、访问统计（含 UV）、实时压缩、格式协商可以统一生效；需要直连存储或 CDN 时可通过「输出 URL 模板」配置自定义访问地址。
5. **多入口、同一套元数据**：页面拖拽上传、开放 API、S3 网关（PicGo）、元数据同步，写入的都是同一张元数据表，共享去重、配额与图库管理。

## 产品逻辑与架构

> 以下图表使用 Mermaid 绘制，GitHub / GitLab / VS Code（安装 Mermaid 插件）等可直接渲染；若当前环境不支持渲染，可对照图下方的文字说明阅读。

### 1. 产品逻辑图：平台在整条链路中的位置

```mermaid
flowchart LR
    subgraph ADMIN["管理员"]
        A1["配置平台统一对象存储"]
        A2["维护存储桶"]
        A3["创建账号并分配个人配额"]
        A4["管理平台存储与系统设置"]
    end

    subgraph USERS["平台用户（多个人共用）"]
        U1["用户 A：上传 / 管理自己的图片"]
        U2["用户 B：上传 / 管理自己的图片"]
        U3["API Token 对接脚本 / CI"]
    end

    subgraph CORE["MiniPic 平台（只存索引与规则）"]
        C1["鉴权与资产隔离<br/>JWT · API Token · SigV4"]
        C2["元数据索引<br/>文件 · 相册 · 收藏 · Token · 桶"]
        C3["图片处理<br/>派生生成 · 实时压缩 · 格式转换"]
        C4["访问入口<br/>/f 原图 · /v 派生 · /proxy 实时处理 · /s3 网关"]
    end

    subgraph STORE["平台统一对象存储（S3 兼容，管理员配置）"]
        S1[("存储桶<br/>原图 + derived/ 派生")]
    end

    DB[("平台数据库<br/>MySQL / SQLite<br/>只存索引与配置")]

    A1 --> C1
    A2 --> C1
    A3 --> C1
    A4 --> C1
    U1 --> C1
    U2 --> C1
    U3 --> C1

    C1 --> C2
    C1 --> C4
    C2 -->|"读写索引"| DB
    C4 --> C2
    C4 --> C3
    C3 -->|"生成 / 读取派生"| S1
    C2 -->|"按对象 key 读写"| S1
```

**读图要点**：管理员只配置一次对象存储，用户 A、用户 B 共用这个存储；平台数据库记录「哪个用户、在哪个桶、哪个 key、什么状态」，资产按用户隔离，但物理文件都在同一个平台存储桶中。

### 2. 系统架构图

```mermaid
flowchart TB
    subgraph ACCESS["接入端"]
        B1["浏览器<br/>Vue 3 SPA"]
        B2["PicGo / rclone / S3 SDK"]
        B3["脚本 / CI<br/>API Token"]
        B4["外链访问者 / CDN"]
    end

    subgraph APP["MiniPic 应用（FastAPI 单进程）"]
        A0["前端静态资源托管<br/>app/static"]
        A1["REST API<br/>/api/*"]
        A2["S3 网关<br/>/s3/* · SigV4 签名校验"]
        A3["公开读路径<br/>/f · /v · /proxy"]
        A4["图片处理<br/>pyvips / Pillow · imagequant · imgproxy"]
        A5["领域服务<br/>上传去重 · 配额 · 生命周期 · 同步 · 统计"]
        A6["后台任务<br/>派生生成 · 回收站清理 · 定时同步"]
    end

    subgraph DATA["平台自有数据"]
        D1[("元数据库<br/>MySQL / SQLite")]
    end

    subgraph STORAGE["平台统一对象存储（S3 兼容，管理员配置）"]
        S1[("平台存储桶<br/>原图 + derived/ 派生")]
    end

    B1 --> A0
    B1 --> A1
    B2 --> A2
    B3 --> A1
    B4 --> A3

    A1 --> A5
    A2 --> A5
    A3 --> A5
    A5 --> D1
    A5 --> A4
    A5 --> A6
    A4 -->|"aioboto3 读写对象"| S1
    A5 -->|"aioboto3 读写对象"| S1
```

**分层说明**

| 层 | 组成 | 职责 |
|---|---|---|
| 接入层 | 浏览器 SPA、PicGo / S3 客户端、开放 API 调用方、外链访问者 | 页面管理、S3 协议接入、脚本上传、图片外链访问 |
| 接口层 | REST API、S3 网关、公开读路径 | 协议解析与鉴权：JWT（页面）、API Token（开放 API）、SigV4（S3 网关） |
| 领域层 | 上传 / 去重 / 配额 / 生命周期 / 同步 / 统计等服务 | 业务规则与用户资产隔离收口在这一层 |
| 处理层 | `imaging`（pyvips 优先，回退 Pillow）、imagequant、可选外部 imgproxy | 派生生成、实时压缩缩放、格式转换、调色板量化 |
| 数据层 | 元数据库（MySQL / SQLite）、后台调度器 | 只存索引与配置；后台任务负责派生、到期清理、定时同步 |
| 存储层 | 管理员配置的 S3 兼容存储 | 存放全部用户的原图与 `derived/` 派生对象，所有用户共用同一份存储连接 |

### 3. 关键链路：上传与访问

```mermaid
sequenceDiagram
    autonumber
    participant C as 客户端（浏览器 / PicGo / API）
    participant P as MiniPic 平台
    participant DB as 平台数据库
    participant S as 平台统一 S3 存储

    C->>P: 上传图片（multipart / 开放 API / S3 PutObject）
    P->>P: 鉴权 + 用户归属 + 配额校验 + MD5 去重
    P->>S: 写入原图对象（使用管理员配置的平台存储连接）
    P->>DB: 写入元数据（owner_id, bucket, object_key, md5, size…）
    P-->>C: 返回外链（URL / Markdown / HTML / BBCode）
    P->>S: 后台生成 derived/{file_id}/{variant}.webp
    P->>DB: 记录派生状态（失败可重试巡检）

    C->>P: 访问 /f/{id}、/v/{id}/thumb 或 /proxy/plain/{bucket}/{key}
    P->>DB: 按 id / (bucket, key) 查元数据并校验归属
    P->>S: 使用平台存储连接读取原图 / 派生对象
    P-->>C: 返回图片（ETag / 304 / Range / 缓存头，计入访问统计）
```

> 说明：`/s3/*` 网关面向 PicGo 等 S3 客户端，没有页面登录态，使用各用户在「接入 → S3 密钥」中自行管理的协议密钥（SigV4）；网关按 Access Key 识别归属用户，上传的对象写入平台统一存储并记在该用户名下。

### 4. 数据模型（简化）

```mermaid
erDiagram
    USERS ||--o{ RUSTFS_META_DATA : "拥有文件元数据"
    USERS ||--o{ ALBUMS : "创建相册"
    USERS ||--o{ API_TOKENS : "创建 Token"
    USERS ||--o{ FAVORITES : "收藏"
    RUSTFS_META_DATA ||--o{ IMAGE_VARIANTS : "派生版本"
    RUSTFS_META_DATA ||--o{ FAVORITES : "被收藏"
    ALBUMS ||--o{ ALBUM_ITEMS : "包含"
    RUSTFS_META_DATA ||--o{ ALBUM_ITEMS : "被加入"
    STORAGE_SETTINGS ||--o{ STORAGE_BUCKETS : "平台统一配置"
```

`storage_settings`、`storage_buckets` 是平台级配置（单份，由管理员维护）；`rustfs_meta_data`、`albums`、`api_tokens`、`favorites` 等资产表带 `owner_id` / `user_id`，查询时附加当前登录用户条件，这是「用户资产隔离」的落点。

## 功能概览

**图片资产与图库**

- 拖拽 / 点击 / 剪贴板粘贴上传，支持多存储桶选择与批量上传
- 上传成功即由后台任务生成 WebP 派生版本：缩略图（`/v/{id}/thumb`）、中等尺寸（`/v/{id}/medium`）、压缩版（`/v/{id}/compressed`）
- 图片处理参数可在「系统设置」中调整（缩略图/中等宽度、压缩开关与质量），支持为历史图片一键补生成
- 相册管理：创建相册、批量添加/移出图片、设置封面、按相册浏览
- 收藏夹：一键收藏常用图片，独立收藏视图
- 图片工坊：在线批量压缩、格式转换（WebP / JPEG / PNG / AVIF）与尺寸调整，支持目标体积、对比预览、打包 ZIP 下载、一键转存图库
- 我的图库：按存储桶查看、搜索与管理全部图片资产；工作台提供最近上传快速回看
- 上传格式校验：仅接受图片扩展名白名单（JPEG / PNG / WebP / BMP / TIFF / GIF / AVIF / HEIC / HEIF / SVG）；MIME 以扩展名与文件魔数为准，不采信客户端声明的 Content-Type；公开出口对非安全类型强制附件下载与 `nosniff`，SVG 附带沙箱 CSP
- MD5 内容去重：相同文件秒传，复用已有记录（按用户归属隔离）
- 图片预览弹窗支持滚轮缩放（20%-800%）、拖拽平移；支持重命名、备注、单文件/批量删除；支持 MP4 / WebM 等视频原生预览
- 回收站：删除即移入回收站（软删除），可恢复、可彻底删除或一键清空；删除前提示影响范围（相册引用、收藏数、保留天数）；到期自动清理
- 流式下载原始文件
- 格式支持：JPEG / PNG / WebP / BMP / TIFF / GIF / AVIF / HEIC / HEIF 均可入库并生成派生；动图（GIF / 动态 WebP / AVIF）保留原动画，仅生成首帧静态缩略图与中图；派生失败自动记录并每 5 分钟巡检重试
- 公开读路径优化：`/f/{id}`、`/v/{id}/{variant}` 支持 ETag / `If-None-Match` 304、`Accept-Ranges` / `Range` 206 / 416、原图与派生分层缓存头；下载接口同样支持断点续传

**图床分发（外链 / API / 防盗链）**

- 一键复制外链：URL / Markdown / HTML / BBCode 四种格式
- 短链管理：在「我的图库」为图片生成 `/view/{token}` 短链，并在「短链管理」集中查看、搜索、复制、打开或删除（管理员可管理全平台短链）；支持有效期（过期返回 410）、访问密码（`?pwd=` 或 `X-ShortLink-Password`，未授权返回密码页）、访问次数与最近访问时间统计，可在列表弹窗中随时修改或清除
- 文件标签：为图片设置标签（最多 20 个，支持中英文逗号 / 顿号 / 分号分隔），图库按标签筛选并展示标签；`GET /api/files/tags` 汇总标签与计数
- 操作审计：管理员可在「审计日志」页面查询登录 / 注册、文件、用户、设置、短链等关键操作记录，支持按动作、用户名、状态与关键词过滤；保留天数由 `AUDIT_RETENTION_DAYS` 控制
- 告警通知：站点设置可配置 Webhook / 告警邮箱与配额阈值，存储配额接近上限、超限或定时同步失败时自动告警（同事件冷却去重）
- 多实例与高可用：数据库中维护占用快照（`storage_usage`）与分布式锁（`distributed_locks`），配置缓存按 `CONFIG_CACHE_TTL_SECONDS` 自动刷新，调度器巡检任务多实例互斥
- 工作台数据洞察：展示格式分布、存储占用 Top 5、访问量 Top 5、存储桶分布与近 30 天访问趋势 / 峰值
- 访问统计：按文件与按天聚合访问次数、流量与独立访客（UV，按 IP 哈希当日去重），工作台展示今日访问 / 独立访客、累计访问 / 独立访客与近 7 天趋势；仅成功读取（200 / 206）计入，304 / 416 / 下载不计
- 开发者上传 API：`POST /openapi/minipic/upload`，一次返回外链与多种格式，适配 PicGo、脚本、CI
- API Token：按 `upload / read / delete` 最小权限授权、可设有效期、可吊销；服务端只存 SHA-256 摘要
- 图片防盗链：Referer 白名单（支持 `example.com` 与 `*.example.com`）、空 Referer 策略、同源放行，作用于 `/f/{id}`、`/v/{id}/{variant}`、`/proxy/...`
- 图片代理（imgproxy 风格）：通过 `/proxy/plain/{bucket}/{key}` 访问图片，按后台压缩策略实时压缩/缩放/转 WebP 后返回，支持 `w:`、`h:`、`q:`、`f:`、`rs:fit|fill|force` 等指令；压缩后端可选内置 pyvips / libvips（libvips 不可用时自动回退 Pillow，带内存 LRU 缓存）或外部 imgproxy 服务

**存储与配置**

- 存储协议（Endpoint / AK / SK / Region / ACL / 路径模板 / 输出 URL 模板 / 配额与上传上限）由管理员在「存储配置 → 存储连接」中统一维护并即时生效，所有用户共用
- 多存储桶管理（管理员）：同步存储端真实桶与本地配置，可设标签、用途、默认桶、停用上传
- 自定义访问地址：在「存储配置 → 存储连接 → 输出 URL 模板」中统一配置（如 CDN 或自建域名），留空则走平台代理 `/proxy/plain/{桶名}/{对象路径}`
- 元数据同步：全量同步 RustFS 对象元数据，支持增量 / 强制模式、差异分析、同步日志；自动排除平台内部 `derived/` 派生对象，存储端已丢失的对象标记为「缺失」（status=2）
- 对账与一键修复：差异分析区分「仅库中有 / 仅存储端有 / 大小或 ETag 不一致 / 污染的 derived 元数据」，支持一键导入、更新、复活缺失记录、清理污染元数据（不动派生对象）
- 定时同步：cron 表达式（5 段）周期任务，任务启停/立即执行/重排，多实例安全抢占；后台调度器同时负责回收站到期清理与派生版本巡检
- 平台统一对象存储：管理员在「存储配置 → 存储连接」绑定一个 S3 兼容存储（Endpoint / AK / SK / Region / 访问模板），所有用户共用；未配置存储时上传返回 503 并提示管理员配置
- 多用户共用：支持个人自助注册（登录页「立即注册」，管理员可在「系统设置 → 站点信息」开关自助注册；注册受按 IP 限流与图形验证码保护，且只创建本地桶配置、首次上传时才创建物理桶），管理员也可在「用户管理」中创建账号；所有用户共用平台存储，多个账号同时使用这个图床
- 用户资产隔离：普通用户的文件、相册、收藏、API Token 与访问统计均按当前用户隔离，越权访问统一返回 404；管理员可查看并管理全平台用户的图片；外链地址无需登录即可访问（受防盗链保护）
- 存储配额：平台存储总配额（按全部用户已用空间校验）+ 平台可选的个人配额（用户管理）对所有写入入口生效（上传 / 开放 API / S3 网关 / 分片合并）；配额校验包含原图与派生版本占用，超限返回 413
- 用户与权限：支持个人自助注册（新账号固定为普通用户）；「用户管理」支持新建、编辑、启用 / 禁用（禁用后 Token 立即失效）、重置密码与配额设置；所有用户均可在「接入」中管理自己的 API Token 与 S3 协议密钥；管理员额外拥有存储配置、存储桶、同步任务与系统设置能力
- 工作台：图片总数、已用存储（原图 + 派生）/ 配额、今日上传与访问、独立访客、近 7 天趋势、最近上传、相册与收藏统计

**S3 网关**

- 兼容 S3 SigV4 签名协议，可直接对接 PicGo、Halo 等 S3 客户端
- 同时支持 Path-style（`/s3/{bucket}/{key}`）与 Virtual Hosted Style（`{bucket}.{S3_VIRTUAL_HOST_SUFFIX}/{key}`，配置后缀后启用）：中间件从 Host 提取桶名并把请求改写到 `/s3/{bucket}/{key}`，原始路径通过 `X-Original-URI` 参与 SigV4 验签；Virtual Hosted 请求返回的外链保持相对路径，避免拼出桶子域名
- 支持 PutObject / GetObject / HeadObject / CopyObject / DeleteObject / DeleteObjects（批量删除）/ ListObjectsV2（分页、前缀过滤）与多分片上传
- 中间层协议密钥：密钥由本平台签发，客户端 Endpoint 填本平台的 `http://your-host:8000/s3`（不是后端存储地址）；平台验签后按 Access Key 找到归属用户，再用后端真实存储凭据写入平台统一对象存储，元数据归属该用户、占用该用户配额
- 个人多密钥：所有登录用户在「接入 → S3 密钥」中可申请、轮换、删除自己的多对密钥，Access Key 与 Secret Key 全局唯一不重复；禁用账号后其全部 S3 密钥立即失效（403）
- 用户级隔离：每个用户拥有独立物理桶 `u{用户雪花ID}`（注册时只建本地配置，首次上传 / S3 访问时按需创建物理桶），同一桶内对象键即纯文件路径；读取 / 删除 / 列表均限定本人桶内对象。管理员的存储桶管理列表默认隐藏个人专属桶，且禁止创建、修改或删除 `u{数字}` 形式的桶
- Bucket 无需用户知道后端的物理桶名：页面直接给出默认桶名（含一键复制）与已启用的可选桶列表；客户端若填了未配置的桶名会自动映射到平台默认桶（管理员停用的桶拒绝上传）；支持 `GET /s3`（ListBuckets）供客户端自动发现可用桶

**页面结构**

- 概览：工作台
- 资产：我的图库、相册管理、收藏夹、回收站、图片工坊
- 接入：API 管理、S3 密钥
- 系统（仅管理员）：用户管理、存储配置（存储连接 / 存储桶管理 / 元数据同步 / 定时任务）、系统设置（站点品牌与页脚、防盗链、图片处理、图片代理 / 压缩策略、邮件服务）

页脚可在「系统设置 → 站点信息」自定义：支持直接编写 **HTML**（如 `<a>`、`<span style="color:...">`、`<br>`）与 `{year}`（当前年份）、`{site_name}`（网站名称）占位符，兼容纯文本 `[文字](https://...)` 链接语法；前端使用 DOMPurify 白名单净化后渲染，自动过滤脚本、`onclick` 与 `javascript:` 链接等危险内容。设置页提供实时预览、快捷插入与「恢复默认」，留空恢复默认模板，也可通过「显示页脚」开关关闭；保存后主界面与登录页立即生效。

**其他**

- JWT 鉴权，多用户与角色（admin / user）
- 雪花 ID（Snowflake）主键，适配多实例部署
- 深色 / 浅色双主题：Aurora Glass 设计系统（品牌渐变、玻璃拟态顶栏与弹窗、统一页头 / 工具条 / 卡片 / 空状态，Element Plus 组件统一精修）
- `/healthz`（存活）、`/readyz`（数据库 + 存储配置就绪）探针与 `/metrics`（Prometheus 文本格式基础指标：文件数、存储量、用户数、短链数、同步任务状态）

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | FastAPI 0.115+ / Uvicorn |
| ORM | SQLAlchemy 2.0（async）|
| 数据库 | MySQL（asyncmy）/ SQLite（aiosqlite）|
| 对象存储 | RustFS 等 S3 兼容存储（aioboto3）|
| 迁移 | Alembic |
| 鉴权 | PyJWT + bcrypt |
| 前端框架 | Vue 3.4 + Vue Router 4 |
| UI 组件库 | Element Plus 2.7 |
| 构建工具 | Vite 5.4 |
| 图片处理 | pyvips（libvips；不可用时回退 Pillow）+ imagequant（PNG 调色板压缩）|
| 测试 | pytest + pytest-asyncio + httpx |

## 项目结构

```
MiniPic/
├── app/                        # 后端
│   ├── auth/                   # JWT 鉴权 + S3 SigV4 签名校验
│   ├── clients/rustfs.py       # S3 客户端（上传/下载/列举/删除/建桶/分片缓冲）
│   ├── db/                     # 异步 Session、建表与幂等补列、全部 ORM 模型
│   ├── routers/                # auth / files / buckets / domains / albums / tokens / v1 / public / settings / sync / dashboard / s3 / proxy / tools
│   ├── services/               # 上传去重、图片派生与工具箱、域名、存储桶、相册、收藏、外链、Token、同步调度等
│   ├── schemas/                # Pydantic 请求/响应模型
│   ├── utils/                  # 雪花 ID、MD5、图片尺寸、URL 拼接、日志、cron
│   ├── static/                 # 前端构建产物（vite build 输出到此，不入库）
│   ├── config.py               # 配置项（.env 读取）
│   └── main.py                 # FastAPI 入口、生命周期、探针、静态服务挂载
├── front/                      # 前端（Vue 3 + Vite）
│   └── src/                    # views / components / router / utils
├── cli/                        # 命令行控制工具 minipic-cli（单文件、仅标准库）
├── skills/minipic-cli/         # AI Agent 技能包（SKILL.md + 命令参考 + CLI 脚本）
├── alembic/                    # 数据库迁移脚本
├── tests/                      # pytest 单元测试与接口冒烟测试
├── docs/                       # 开发设计文档、部署指南与品牌素材
├── .github/workflows/          # 发布工作流：Docker 镜像 / Windows 桌面端
├── Dockerfile                  # 多阶段构建（前端构建 + 运行时）
├── docker-compose.yml          # 一键部署：app + MySQL + RustFS
├── LICENSE                     # MIT
├── pyproject.toml
└── requirements.txt
```

## 在线演示

- 国内访问地址：**<https://pic.minims.cn>**
- 演示站点为公开体验环境，数据可能会定期清理，请勿存放重要图片。

## 快速开始

### 环境要求

- Python 3.10+
- Node.js 18+（仅构建前端时需要）
- libvips（图片处理后端 `pyvips` 的系统依赖；缺失时自动回退 `Pillow`）：
  - Debian / Ubuntu：`apt-get install -y libvips42`
  - macOS：`brew install vips`
  - Windows：下载 [libvips Windows 构建](https://github.com/libvips/build-win64-mxe/releases)（`vips-dev-x64-web-*.zip`），解压到 `%USERPROFILE%\.local\vips`（bin 目录内含 `libvips-42.dll`），或解压到任意位置后在 `.env` 中设置 `VIPS_DLL_PATH=<解压目录>`；服务启动时会自动探测并在日志打印当前引擎
- 一个可访问的 S3 兼容存储（RustFS / MinIO / 云厂商 S3 均可）
- MySQL 8+（生产推荐）或 SQLite（本地开发）

### 方式一：Docker Compose（推荐）

仓库自带 `app + MySQL + RustFS` 的编排，复制环境变量模板并填写必填项后启动：

```bash
cp .env.example .env
# 编辑 .env：至少设置 MYSQL_ROOT_PASSWORD、MYSQL_PASSWORD、JWT_SECRET、
# INIT_ADMIN_PASSWORD、GATEWAY_ACCESS_KEY_ID/SECRET、RUSTFS_ACCESS_KEY_ID/SECRET
docker compose up -d --build
```

- 访问 `http://localhost:9988`，使用 `INIT_ADMIN_USERNAME / INIT_ADMIN_PASSWORD` 登录
- RustFS 控制台：`http://localhost:9001`；S3 API：`http://localhost:9000`
- 首次启动会用 `.env` 中的 `RUSTFS_*` 初始化平台存储配置；管理员登录后可在「存储配置」中修改；其他用户可在登录页自助注册，管理员也可在「用户管理」中创建账号

### 方式二：本地运行

```bash
# 1) 安装后端依赖
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -e .

# 2) 配置环境（参考 .env.example）
cp .env.example .env
# 至少配置：DB_TYPE=sqlite、JWT_SECRET(>=32 位)、INIT_ADMIN_PASSWORD、GATEWAY_*（RUSTFS_* 仅作首次启动种子，可留空）

# 3) 构建前端
cd front && npm install && npm run build && cd ..

# 4) 启动
python -m app.main
```

启动后会自动打开浏览器访问 `http://localhost:8000`；首次启动若库里没有用户，会用 `INIT_ADMIN_USERNAME / INIT_ADMIN_PASSWORD` 创建管理员。  
容器 / 服务器部署请设置 `AUTO_OPEN_BROWSER=false`。

### 开发模式

```bash
# 终端 1：后端（端口 8000）
python -m app.main

# 终端 2：前端 dev server（端口 5173，自动代理 /api 到后端）
cd front && npm run dev
```

### 图片处理后端

缩略图派生（`/v/{id}/{variant}`）与实时压缩代理（`/proxy/plain/...`）共用 `app/services/imaging.py`：

- 默认使用 **pyvips（libvips）**：流式、多线程、低内存，JPEG 缩放走 shrink-on-load（解码阶段直接缩小），比 Pillow 先解码整图再缩放更快，适合大图与高并发代理
- libvips 加载失败时自动回退 Pillow，功能与输出格式保持一致
- `IMAGE_ENGINE=auto`（默认）/ `pillow`（强制 Pillow）/ `vips`（强制 libvips，加载失败时不处理图片）
- 图片工坊的 PNG 输出额外使用 **imagequant**（libimagequant，pngquant 同款调色板量化引擎）压缩为 8 位索引色并保留透明；未安装或超大图时回退无损 PNG
- 当前生效的引擎可在「系统设置 → 图片处理」查看，也会在启动日志中打印

### 测试与静态检查

```bash
pip install -e ".[dev]"
# 安装 libvips 后测试会覆盖 pyvips 引擎；未安装时自动回退 Pillow 路径
ruff check app tests tools alembic/env.py
pytest
```

测试使用临时 SQLite 与内存 S3 mock，不依赖外部服务；结束会自动清理 `.pytest_test.db`。

### 命令行工具（minipic-cli）与 AI Agent 技能

除网页与开放 API 外，项目提供命令行控制工具 `minipic-cli`（纯 Python 标准库，单文件可直接运行），并配套 AI Agent 技能包 `skills/minipic-cli/`，Agent 通过个人 API Token 授权后即可管理平台。

```bash
# 无需安装：在仓库中直接运行（也可 pip install -e . 后使用 minipic-cli 命令）
python cli/minipic_cli.py config set --url https://pic.minims.cn --token mtr_xxx
python cli/minipic_cli.py status --json
python cli/minipic_cli.py files list --page-size 10 --json
python cli/minipic_cli.py files upload ./a.png --bucket img --json
python cli/minipic_cli.py settings site-get --json
```

- 鉴权：在网页「API 管理」创建个人 API Token（`mtr_...`）；管理命令自动用 Token 换取短期 JWT 并缓存，`openapi *` 命令直接使用 Token（受 scopes 约束）；支持环境变量 `MINIPIC_URL` / `MINIPIC_TOKEN` 临时授权。
- 覆盖 95 个命令：状态自检、用户与配额、存储桶、文件/回收站/派生/同步修复、相册收藏短链、S3 密钥、Token、审计日志、同步任务、工作台统计、站点/存储设置、图片工坊、开放 API，以及 `api` 任意接口兜底。
- 面向 Agent：`--json` 统一返回 `{ok, data}` / `{ok, error}`，破坏性操作需 `--yes`，支持 `--dry-run` 预演与 `commands --json` 自描述命令目录。
- 详细命令与参数见 [docs/CLI.md](docs/CLI.md)；Agent 技能包见 `skills/minipic-cli/SKILL.md`（可复制到 `~/.workbuddy/skills/minipic-cli/` 使用）。

### 数据库迁移（Alembic）

运行时启动会自动建表并为旧库补齐新增列（幂等）。需要版本化迁移或在生产环境预先建表时：

```bash
alembic upgrade head                        # 应用全部迁移
alembic revision --autogenerate -m "变更"   # 修改模型后生成迁移
alembic check                               # 检查模型与迁移是否漂移
```

数据库连接复用应用配置（`DB_TYPE` 或 `MYSQL_*` 环境变量），无需在 `alembic.ini` 中重复填写。

## 配置项说明

所有配置通过 `.env` 或环境变量设置，`app/config.py` 定义了完整列表。凭据类配置**没有内置默认值**，缺失时服务拒绝启动并打印缺失清单。

| 配置项 | 必填 | 默认值 | 说明 |
|--------|------|--------|------|
| `RUSTFS_ENDPOINT_URL` / `RUSTFS_ACCESS_KEY_ID` / `RUSTFS_SECRET_ACCESS_KEY` | | - | 存放于「系统设置」；此处仅作首次启动种子，可留空 |
| `RUSTFS_REGION_NAME` / `RUSTFS_ACL` | | `us-east-1` / `public-read` | 同上，仅作首次启动种子 |
| `RUSTFS_OUTPUT_URL_PATTERN` / `RUSTFS_UPLOAD_PATH_PATTERN` | | - / `{year}/{stamp}.{extName}` | 同上；输出模板必须包含 `{path}` |
| `STORAGE_QUOTA_GB` / `MAX_UPLOAD_SIZE_MB` | | `100` / `100` | 同上，仅作首次启动种子 |
| `RECYCLE_RETENTION_DAYS` | | `7` | 回收站保留天数，到期由后台任务自动彻底清理（`0` 表示不自动清理） |
| `AUDIT_RETENTION_DAYS` | | `90` | 审计日志保留天数，到期由调度器清理（`0` 表示不自动清理） |
| `CONFIG_CACHE_TTL_SECONDS` | | `5` | 多实例部署下站点 / 存储配置缓存的刷新间隔（秒） |
| `DB_TYPE` | | `mysql` | 数据库类型：`mysql` 或 `sqlite` |
| `SQLITE_DB_PATH` | | `./minipic.db` | SQLite 文件路径 |
| `MYSQL_HOST` / `MYSQL_PORT` / `MYSQL_USER` / `MYSQL_DATABASE` | | `127.0.0.1` / `3306` / `rustfs` / `rustfs` | MySQL 连接信息 |
| `MYSQL_PASSWORD` | `DB_TYPE=mysql` 时必填 | - | MySQL 密码 |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` / `DB_POOL_TIMEOUT` / `DB_POOL_RECYCLE` / `DB_POOL_PRE_PING` | | `20` / `30` / `30` / `1800` / `false` | 数据库连接池参数：常驻连接、突发上限、排队超时（秒）、连接回收（秒）、签出前探活 |
| `SNOWFLAKE_WORKER_ID` | | `0` | 雪花 ID 节点号（多实例需不同） |
| `JWT_SECRET` | ✅ | - | JWT 签名密钥，长度 ≥ 32 字符 |
| `JWT_EXPIRE_MINUTES` | | `1440` | Token 有效期（分钟） |
| `INIT_ADMIN_USERNAME` | | `admin` | 初始管理员用户名 |
| `INIT_ADMIN_PASSWORD` | ✅ | - | 初始管理员密码 |
| `GATEWAY_ACCESS_KEY_ID` / `GATEWAY_SECRET_ACCESS_KEY` | ✅ | - | 平台 S3 网关种子凭据（归属管理员的初始密钥），与后端存储凭据无关；仅作首次初始化种子，后续各用户在「S3 密钥」页自行管理 |
| `S3_VIRTUAL_HOST_SUFFIX` | | 空 | S3 Virtual Hosted Style 后缀（逗号分隔，如 `s3.towao.com`）；启用后 `{bucket}.s3.towao.com/{key}` 自动改写为 `/s3/{bucket}/{key}`，需配合泛解析 DNS 与泛域名证书 |
| `HOST` / `PORT` | | `0.0.0.0` / `8000` | 监听地址与端口 |
| `AUTO_OPEN_BROWSER` | | `true` | 启动后是否自动打开浏览器（容器设为 `false`） |
| `SCHEDULER_ENABLED` | | `true` | 定时同步调度器开关 |
| `IMAGE_ENGINE` | | `auto` | 图片处理后端：`auto`（优先 pyvips，失败回退 Pillow）/ `pillow` / `vips` |
| `VIPS_DLL_PATH` | | 空 | Windows 下 libvips 动态库目录（含 `libvips-42.dll`）；Linux 装系统包后留空 |
| `TOOL_MAX_FILE_MB` / `TOOL_MAX_CONCURRENCY` | | `50` / `2` | 图片工坊单文件大小上限（MB）与同进程并发处理上限 |
| `CORS_ORIGINS` | | 空 | 跨域白名单，逗号分隔；同源部署留空 |
| `TRUST_PROXY_HEADERS` | | `false` | 是否信任反向代理的 `X-Forwarded-For` |
| `LOGIN_MAX_FAILS` / `LOGIN_FAIL_WINDOW_SECONDS` / `LOGIN_LOCKOUT_SECONDS` | | `5` / `300` / `600` | 登录限流策略 |
| `CAPTCHA_ENABLED` | | `true` | 登录 / 注册图形验证码开关 |
| `REGISTER_MAX_PER_IP` / `REGISTER_WINDOW_SECONDS` | | `5` / `3600` | 自助注册按 IP 的滑动窗口限流（超出返回 429）；管理员可在「系统设置 → 站点信息」关闭自助注册，开启图形验证码后注册必须携带验证码 |
| `API_DOCS_ENABLED` | | `false` | 是否开放 `/docs`、`/redoc`、`/openapi.json`（默认关闭，避免暴露内部管理接口） |
| `METRICS_ENABLED` / `METRICS_TOKEN` | | `false` / 空 | Prometheus `/metrics` 开关与访问令牌；配置令牌后 `/metrics` 与 `/readyz` 需携带 `Authorization: Bearer <token>` 或 `?token=` |
| `LOG_LEVEL` | | `INFO` | 日志级别 |
| `LOG_FILE` | | - | 日志文件路径（留空只输出控制台） |

## API 接口

除登录与公开访问外，接口均需 `Authorization: Bearer <token>`（开放 API 使用 API Token）。

### 鉴权与用户

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/auth/login` | 登录，返回 JWT |
| POST | `/api/auth/register` | 个人用户自助注册（仅创建普通用户，密码至少 6 位；受站点注册开关、IP 限流与图形验证码约束） |
| GET | `/api/auth/me` | 当前用户信息 |
| PUT | `/api/auth/profile` / `/api/auth/password` | 修改资料 / 密码 |
| GET / POST | `/api/users` | 用户列表（含文件数、已用空间、配额）/ 新建用户（仅管理员） |
| PUT | `/api/users/{user_id}` | 修改昵称、角色、状态、配额（仅管理员；不能禁用或降级自己） |
| POST | `/api/users/{user_id}/reset-password` | 重置用户密码（仅管理员） |

### 文件与图片变体

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/files/upload` | 上传图片（multipart，支持 `bucket`；仅接受图片扩展名白名单，非图片返回 415）；图片上传后后台生成派生版本 |
| POST | `/api/files/check` | 秒传预检（按 md5 + bucket 查重） |
| GET | `/api/files` | 分页查询（bucket / 关键词 / 时间筛选） |
| GET | `/api/files/stats` | 存储统计（总大小、总数量、配额） |
| GET | `/api/files/buckets` | 桶列表及文件计数 |
| GET | `/api/files/{id}` | 文件详情 |
| GET | `/api/files/{id}/download` | 流式下载（支持 `Range` 断点续传） |
| PUT | `/api/files/{id}` | 修改元数据（原始名 / 备注） |
| DELETE | `/api/files/{id}` | 移入回收站（软删除，返回 `moved to trash`）；对象与派生版本保留 |
| POST | `/api/files/batch-delete` | 批量移入回收站 |
| GET | `/api/files/trash` | 回收站列表（分页，含删除时间 / 操作人 / 保留天数） |
| GET | `/api/files/{id}/impact` | 删除影响预览：引用相册、收藏数、回收站保留天数 |
| POST | `/api/files/{id}/restore` | 从回收站恢复（存储端对象已不存在时返回 409） |
| DELETE | `/api/files/{id}/purge` | 彻底删除：存储对象 + 派生对象 + 相册 / 收藏引用 + 元数据 |
| POST | `/api/files/trash/empty` | 清空当前用户自己的回收站 |
| GET | `/api/files/{id}/variants` | 查看已生成的派生版本（含失败状态与重试次数） |
| POST | `/api/files/{id}/variants` | 重新生成派生版本（非图片返回 400） |
| POST | `/api/files/process-variants?limit=20` | 批量为缺少缩略图的图片补生成 |
| GET | `/api/files/diff` | 差异分析（数据库 vs 存储端，排除 `derived/`，仅管理员） |
| POST | `/api/files/diff/repair?bucket=&prefix=` | 一键修复差异（导入 / 更新 / 复活缺失 / 清理污染元数据，仅管理员） |
| POST | `/api/files/sync-from-rustfs` | 全量同步对象元数据（仅管理员） |

### 存储桶（仅管理员，平台统一配置）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/buckets` | 存储端桶 + 本地配置 + 用量合并列表（含文件数、占用） |
| POST | `/api/buckets` | 在存储端创建桶并登记配置 |
| PUT | `/api/buckets/{name}` | 修改标签、用途、是否默认（同范围互斥）、是否允许上传 |
| DELETE | `/api/buckets/{name}` | 移除本地配置（不删除存储端桶与对象） |

> 外链地址规则：配置了「输出 URL 模板」时按模板渲染，留空则走 `/proxy/plain/{桶名}/{对象路径}`。已入库 URL 不会被改写，仅影响新生成的 URL。

### 相册与收藏

| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST | `/api/albums` | 列出 / 创建相册 |
| GET / PUT / DELETE | `/api/albums/{id}` | 详情（含图片列表）/ 修改（名称、描述、封面、`clear_cover`）/ 删除（不删图片） |
| POST | `/api/albums/{id}/items` | 添加图片（忽略不存在与重复项，自动设封面） |
| DELETE | `/api/albums/{id}/items/{file_id}` | 移出图片（自动切换封面） |
| GET | `/api/favorites` | 当前用户收藏分页列表 |
| GET | `/api/favorites/ids` | 当前用户全部收藏 ID（`file_ids`） |
| POST / DELETE | `/api/favorites`、`/api/favorites/{file_id}` | 收藏（幂等）/ 取消收藏 |

### API Token 与开放 API

| 方法 | 路径 | 说明 |
|------|------|------|
| GET / POST | `/api/tokens` | Token 列表（不回传明文）/ 创建（明文仅返回一次） |
| PUT / DELETE | `/api/tokens/{id}` | 修改名称、权限、有效期 / 删除记录 |
| POST | `/api/tokens/{id}/revoke` | 吊销 |

开放 API（`Authorization: Bearer mtr_xxx` 或 `X-API-Key: mtr_xxx`），统一挂载在 `/openapi/minipic/*`：

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | `/openapi/minipic/me` | 任意 | 校验 Token 并返回权限信息 |
| POST | `/openapi/minipic/upload` | upload | multipart 上传（`file` 必填，`bucket` 可选，默认使用系统默认桶）；返回完整外链 `{域名}/proxy/plain/{bucket}/{path}`（`url` / `markdown` / `html` / `bbcode`） |
| GET | `/openapi/minipic/files` | read | 分页查询 |
| DELETE | `/openapi/minipic/files/{id}` | delete | 删除文件 |

```bash
curl -X POST "http://your-host:8000/openapi/minipic/upload" \
  -H "Authorization: Bearer mtr_xxxxxxxx" \
  -F "file=@./image.png"
```

> 旧路径 `/api/v1/*` 保留为兼容别名继续可用，响应带 `Deprecation: true`、`Sunset: Wed, 30 Jun 2027 23:59:59 GMT` 与 `Link` 头提示迁移，计划 2027-06-30 下线；新接入请使用 `/openapi/minipic/*`。
>
> 完整接口说明（鉴权、参数、响应结构、统一错误格式、请求示例与错误码）见 [docs/开放API.md](docs/开放API.md)。

### 公开访问、设置与探针

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/f/{id}` | 文件公开直链（受防盗链保护并统计访问） |
| GET | `/v/{id}/{variant}` | 图片派生版本（`thumb` / `medium` / `compressed`，WebP；未生成或读取失败时回退原图） |
| GET | `/proxy/plain/{bucket}/{key}` | 图片代理（imgproxy 风格）：按后台压缩策略实时压缩后返回，支持处理指令与 `/proxy/sig/...` 签名模式 |
| GET | `/view/{token}` | 短链公开访问：按全局唯一 token 返回原图（无需登录）；过期返回 410，设置密码时需 `?pwd=` 或 `X-ShortLink-Password` 头，否则返回密码页 401 |
| POST / GET / PUT / DELETE | `/api/short-links`（PUT / DELETE 带 `/{link_id}`） | 生成（幂等或自定义 token，可设 `expires_in_days` / `password`）、列出（本人；管理员全平台）、修改有效期 / 密码、删除短链 |
| GET | `/api/settings/site` | 读取站点策略：注册开关、防盗链、图片处理、邮件、告警通知等 |
| PUT | `/api/settings/site` | 保存站点策略（仅管理员）；告警开启时需填写合法的 Webhook 地址或告警邮箱 |
| GET | `/api/settings/storage` | 读取 / 保存平台统一的 S3 存储连接与上传策略（仅管理员） |
| GET | `/api/dashboard/overview` | 工作台概览（图片数、存储用量、今日/累计访问、Token/相册/收藏数与近 7 天趋势） |
| GET | `/api/dashboard/insights` | 工作台数据洞察：格式分布、存储占用 Top 5、访问量 Top 5、存储桶分布、近 30 天访问趋势与峰值 |
| GET | `/api/files/tags` | 当前用户（管理员全平台）标签及计数汇总 |
| GET | `/api/audit-logs` / `/api/audit-logs/actions` | 审计日志分页查询（`action` / `username` / `status` / `keyword`）与动作枚举（仅管理员） |
| GET | `/healthz` | 存活探针（公开） |
| GET | `/readyz` | 就绪探针：数据库 `SELECT 1` + 存储配置是否有效（异常返回 503）；配置 `METRICS_TOKEN` 后需鉴权 |
| GET | `/metrics` | Prometheus 文本指标（默认关闭，需 `METRICS_ENABLED=true`；配置 `METRICS_TOKEN` 后需鉴权） |

> 防盗链作用于经过本服务的 `/f/{id}`、`/v/{id}/{variant}`、`/proxy/...`；通过 CDN 或存储自定义域名直连的地址需在 CDN / 存储端另行配置 Referer 白名单。

### 同步日志与定时任务

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/sync/logs` / `/api/sync/stats` | 同步日志与统计 |
| GET | `/api/sync/tasks/stats` / `/api/sync/tasks` | 定时任务概览 / 列表 |
| POST / GET / PUT / DELETE | `/api/sync/tasks`、`/api/sync/tasks/{id}` | 新建 / 详情 / 修改 / 删除 |
| POST | `/api/sync/tasks/{id}/run`、`/reschedule` | 立即执行 / 重算下次执行时间 |

cron 为 5 段格式 `分 时 日 月 周`（如 `*/5 * * * *`、`0 3 * * *`、`30 2 * * 1`），支持 `*`、`*/n`、`a-b`、`a,b,c`。调度器每 20 秒扫描到期任务。

### S3 兼容网关

| 方法 | 路径 | 说明 |
|------|------|------|
| PUT / GET / HEAD / DELETE | `/s3/{bucket}/{key}` | 对象读写删（SigV4 签名） |
| POST / PUT / POST / DELETE | `/s3/{bucket}/{key}?uploads` 等 | 多分片上传生命周期 |
| GET / POST | `/s3/{bucket}` | ListObjectsV2（分页 / 前缀过滤 / continuation-token，仅本人对象）；`POST /s3/{bucket}?delete` 批量删除（DeleteObjects） |
| GET / POST | `/api/s3/config` / `/api/s3/keys` | 查询网关接入信息与本人密钥列表 / 新建一对密钥（JWT 鉴权） |
| POST / DELETE | `/api/s3/keys/{id}/rotate` / `/api/s3/keys/{id}` | 轮换 / 删除本人的指定密钥（JWT 鉴权） |

所有登录用户均可在「**接入 → S3 密钥**」页面管理自己的多对 S3 协议接入密钥、查看平台网关 Endpoint 与默认桶，并一键复制 PicGo / rclone / AWS CLI / Python SDK 配置。这里的密钥只用于本平台 `/s3` 网关的 SigV4 验签，与后端真实对象存储密钥完全分离：网关按 Access Key 找到归属用户后，后端使用管理员配置的真实存储凭据把文件写入平台统一存储，元数据记在该用户名下。密钥保存在 `gateway_credentials` 表（按用户归属，每用户多行，AK/SK 全局唯一约束），`.env` 中的 `GATEWAY_*` 仅作首次初始化种子（归属管理员）。

## 对接 PicGo

1. 在 PicGo 中安装 `s3` 插件
2. 添加 Amazon S3 图床：
   - 应用密钥 ID / 密钥：「接入 → S3 密钥」页面中你自己的某一对 Access Key / Secret Key
   - 桶名：目标存储桶（默认桶）
   - 自定义端点：`http://your-host:8000/s3`
   - 自定义节点：存储端 Region
   - 寻址方式：Path-style

上传时网关校验 SigV4 签名并将对象写入存储端，同时记录元数据。也可直接使用开放上传 API（见上）。

## 图片代理（imgproxy 风格）

`/proxy` 前缀提供图片实时处理能力，URL 与 imgproxy 风格保持一致（`plain` 免签名 / `sig` 需签名），可直接作为外链模板前缀（如 `RUSTFS_OUTPUT_URL_PATTERN=https://your-host/proxy/plain/{RUSTFS_BUCKET_NAME}/{path}`）。

| 形式 | 说明 |
|------|------|
| `/proxy/plain/{bucket}/{key}` | 使用「系统设置 → 图片代理」中的默认压缩策略 |
| `/proxy/plain/w:480/q:75/f:webp/{bucket}/{key}` | 用指令覆盖尺寸 / 质量 / 格式 |
| `/proxy/plain/rs:fill:400:300/g:sm/{bucket}/{key}` | 裁剪填充（`fit` 等比缩放、`fill` 居中裁剪、`force` 强制拉伸） |
| `/proxy/sig/{signature}/{options}/{bucket}/{key}` | 配置本地签名密钥后启用；签名 = `HMAC-SHA256(key, salt + "/" + rest)` 的 hex 前 40 位 |
| `/proxy/src/{bucket}/{key}?exp=&sig=` | 仅外部 imgproxy 引擎使用的短期回源端点（HMAC 签名 + 5 分钟有效） |

**压缩策略与后端**（「系统设置 → 图片代理」）：

- 压缩策略预设：均衡（auto / 82 / 1920）、高画质（webp / 92 / 2560）、省流量（webp / 72 / 1280）、原图直出（original / 不缩放，直接透传原图）、自定义
- 输出格式：`auto`（浏览器支持 WebP 时输 WebP，否则保持源格式）、`webp`、`jpeg`、`png`、`original`；支持默认最大宽度、是否允许放大、浏览器缓存时间
- 压缩后端：`builtin`（内置 pyvips / libvips 实时处理，libvips 不可用时回退 Pillow；64MB 内存 LRU 缓存 + ETag/304）或 `imgproxy`（转发到自建 imgproxy：后台填服务地址、`IMGPROXY_KEY/SALT`（hex）与 imgproxy 可访问的对外地址，原图经签名 `/proxy/src` 回源）
- 非静态图（GIF / SVG / PDF 等）与「原图直出」策略直接透传原图；图片处理失败自动回退原图，不会裂图；代理访问同样受防盗链保护并计入外链访问统计

### 图片工坊（在线压缩 / 转格式 / 缩放）

页面入口：**图片工坊**（`/#/tools`）。无状态工具，不写数据库、不写对象存储，全部基于 `imaging` 引擎（pyvips / libvips，回退 Pillow）在服务端实时处理：

- 批量添加：拖拽、点击选择、剪贴板粘贴（Ctrl / ⌘ + V），自动校验格式与大小并去重
- 输出格式：保持原格式 / WebP / JPEG / PNG / AVIF；**PNG 输出使用 imagequant（pngquant 同款 libimagequant 引擎）做调色板量化压缩并保留透明**，质量同时映射为调色板最大颜色数（100 ≈ 256 色，82 ≈ 190 色，越低体积越小），引擎不可用时回退无损 PNG
- 质量与目标体积：可调压缩质量或开启「限制目标大小」（JPEG / WebP / AVIF / PNG 二分搜索最高可用质量，PNG 同时受调色板颜色数约束）
- 尺寸调整：不缩放 / 限制最长边 / 指定尺寸（保持比例、裁剪填充 + 裁剪位置、拉伸铺满），可选允许放大
- 队列自动重算：修改任意设置后自动重新处理全部图片，可滑动对比原图与结果，支持单张下载、打包 ZIP 下载、一键上传到图库并复制外链
- 特殊文件：动图（GIF / 动态 WebP / 动态 AVIF）与 SVG 保持原样；同格式重编码体积未变小时自动保留原图；默认移除 EXIF 等元数据

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/api/tools/image/info` | 返回处理引擎、支持格式、大小与尺寸上限（需登录） |
| POST | `/api/tools/image/process` | multipart 处理单张图片：`file`、`fmt`（auto/webp/jpeg/png/avif）、`quality`、`max_width`、`max_height`、`resize`（fit/fill/force）、`allow_upscale`、`gravity`、`target_kb`；返回二进制图片，元信息在 `X-Tool-*` 响应头 |

## 数据库表结构

**rustfs_meta_data** — 文件元数据：`id`、`owner_id`、`bucket`、`object_key`、`file_name`、`original_name`、`ext`、`md5`、`etag`、`size`、`content_type`、`width/height`、`url`、`acl`、`remark`、`status`、`created_at/updated_at`；唯一约束 `(owner_id, bucket, object_key)`，元数据按归属用户隔离。

其余表：

- **平台配置与网关密钥类**：`storage_settings`（平台统一存储连接配置，单行）、`storage_buckets`（平台存储桶本地配置）、`gateway_credentials`（用户级 S3 协议接入密钥，每用户可多行，Access Key / Secret Key 均全局唯一，含 `owner_id`、`name`）
- **运维与扩展类**：`audit_logs`（操作审计日志）、`storage_usage`（按用户物化存储占用快照）、`distributed_locks`（多实例分布式锁）、`short_links`（短链、有效期、密码摘要、访问次数与最近访问时间）
- **资产组织类**：`image_variants`（派生版本，`file_id + variant` 唯一）、`albums` / `album_items`（相册与图片）、`favorites`（收藏，`user_id + file_id` 唯一）
- **接入与统计类**：`api_tokens`（开放 API Token，仅存 SHA-256 摘要）、`access_stats_daily`（访问统计日聚合，含 UV）、`access_visitor_daily`（UV 去重）、`sync_logs` / `sync_tasks`（同步日志与定时任务）
- **平台级表**：`site_settings`（防盗链、图片处理与图片代理策略，单行）、`users`（账号、角色、状态、个人配额）

字段详见 `app/db/models.py` 与 `alembic/versions/`。

## 部署

完整的使用者部署指南（含 MiniPic + RustFS / MinIO 自建服务方案、HTTPS、备份升级与排查）见 [docs/部署指南.md](docs/部署指南.md)；日常使用说明见 [docs/使用教程.md](docs/使用教程.md)；开放 API 接入参考见 [docs/开放API.md](docs/开放API.md)。

### Docker Compose（推荐）

`docker compose up -d --build` 即可拉起 app、MySQL 8 与 RustFS；服务均带有健康检查，app 依赖 MySQL 与 RustFS 就绪后启动。数据落在命名卷 `mysql-data` 与 `rustfs-data`。默认对外端口为 `9988`（可用 `APP_PORT` 覆盖）。

### 镜像发布（GitHub Actions）

仓库内置 `.github/workflows/docker-publish.yml`：推送 `v*` 标签或手动 `workflow_dispatch`（可指定已有标签，如 `v2027.1.1`）时，直接以 `linux/amd64` 构建并推送前后端合一镜像到 Docker Hub（前端由 Dockerfile 多阶段构建产出）（`minimscn/minipic`，支持 `version` / `major.minor` / `latest` 标签）。需在仓库 Secrets 配置 `DOCKERHUB_TOKEN`。镜像内应用默认监听 `9988`，运行示例：

```bash
docker run -d --name minipic -p 9988:9988 -v minipic-data:/data minimscn/minipic:latest
```

镜像内置前端静态资源，无需单独部署前端；存储与数据库通过环境变量或镜像内「系统设置」连接外部 S3 / MySQL（或使用 `DB_TYPE=sqlite` 与 `/data` 数据卷）。

### 桌面端（Windows 安装包）

仓库内置 `.github/workflows/desktop-publish.yml`：推送 `v*` 标签或手动 `workflow_dispatch` 时，在 `windows-latest` 上构建前端桌面产物与 Tauri 2 应用，产出 NSIS 安装包（当前用户安装，x64），签名更新产物并生成 `latest.json`，连同安装包一起发布到 GitHub Releases；自动更新由仓库 Secrets 中的 `TAURI_SIGNING_PRIVATE_KEY`（可附 `TAURI_SIGNING_PRIVATE_KEY_PASSWORD`）签名，对应 `desktop/src-tauri/tauri.conf.json` 的 `plugins.updater.pubkey`。安装后首次启动填写已部署的 MiniPic 服务地址即可使用，支持托盘常驻、`Ctrl+Shift+U` 上传剪贴板图片与「检查更新」。

安装包下载见 [GitHub Releases](https://github.com/cosolar/minipic/releases)。

### 单进程部署

```bash
cd front && npm run build && cd ..   # 构建前端到 app/static
python -m app.main                   # 读取 .env，自动打开浏览器（生产请设 AUTO_OPEN_BROWSER=false）
```

前端默认按需引入 Element Plus、使用系统字体，产物较小；代码混淆默认关闭（会显著增大体积并拖慢运行），确需开启时用 `OBFUSCATE=1 npm run build`。后端对 `/assets/*`（带内容哈希）返回一年强缓存，`index.html` 返回 `no-store`，并对 JS/CSS/JSON 启用 gzip；前端检测到旧分包加载失败（发版后旧标签页）会自动整页刷新一次。

生产环境建议配合 systemd / supervisor 管理进程，前置 Nginx 反向代理并启用 HTTPS；位于可信代理之后时可设置 `TRUST_PROXY_HEADERS=true`。

也可直接用 uvicorn 启动：

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

多实例部署时请为每个实例设置不同的 `SNOWFLAKE_WORKER_ID`，并共享同一数据库与存储端；图片派生任务为进程内后台任务，多实例下由接收上传请求的实例生成。

> **单实例约束**：登录失败限流、图形验证码、访问统计缓冲均为**进程内存**实现，只在单实例 / 单 worker 部署下严格生效。多实例或多 worker 部署时这些能力无法跨进程共享，需要自行接入 Redis 等共享存储，或通过网关层限流补齐。

安全相关：应用统一返回 `X-Content-Type-Options`、`X-Frame-Options`、`Referrer-Policy`、`Permissions-Policy`、`Cross-Origin-Opener-Policy` 与基础 CSP；HTTPS 终止在反向代理时，建议在反代层再补充 HSTS。

## 安全提示

**源码不内置任何默认密钥。** `JWT_SECRET`、`GATEWAY_*`、数据库口令、初始管理员密码均为必填项（平台对象存储凭据由管理员在「存储配置」中维护），启动时缺失会直接拒绝启动并打印缺失清单（fail-fast）。

```bash
cp .env.example .env
python -c "import secrets;print(secrets.token_hex(32))"   # 生成强随机 JWT 密钥
```

`.env` 已被 `.gitignore` 排除。若曾进入版本库，请 `git rm --cached .env` 并轮换其中全部凭据（RustFS AK/SK、MySQL 口令、JWT_SECRET、网关密钥、管理员密码），再用 `git filter-repo` 清理历史后强制推送。

## 贡献与安全报告

- 参与开发请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)
- 报告安全问题请阅读 [SECURITY.md](SECURITY.md)
- 变更记录见 [CHANGELOG.md](CHANGELOG.md)

## License

[MIT](LICENSE)
