# MiniPic 开放 API 参考

面向第三方程序（PicGo、脚本、CI、编辑器插件等）的图床接口。所有接口统一挂载在：

```
{访问域名}/openapi/minipic
```

其中 `{访问域名}` 就是你访问 MiniPic 时使用的域名（官方域名为 `https://pic.minims.cn`；若部署了多个访问域名，返回的图片外链会自动跟随当前请求的访问域名）。

---

## 1. 鉴权

在「API 管理」页面创建 API Token（格式 `mtr_xxxxxxxx`），请求时通过以下任一请求头携带：

```
Authorization: Bearer mtr_xxxxxxxx
```

或：

```
X-API-Key: mtr_xxxxxxxx
```

Token 权限按 `scope` 授权，可选值：

| scope | 说明 |
| --- | --- |
| `upload` | 上传图片 |
| `read` | 查询文件列表 |
| `delete` | 将文件移入回收站 |

Token 与后台登录 JWT 完全隔离；Token 明文只在创建时返回一次，服务端仅保存 SHA-256 摘要。可在「API 管理」中修改有效期、权限或吊销。

---

## 2. 通用响应格式

所有接口（成功与失败）统一返回如下结构：

```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

- `code = 0` 表示成功；失败时 `code` 为对应的 HTTP 状态码（如 `401`、`404`、`413`、`422`）。
- `message` 为结果说明或错误原因（中文）。
- `data` 为业务数据；失败时为 `null`。

失败示例：

```json
{
  "code": 401,
  "message": "API Token 无效、已过期或已吊销",
  "data": null
}
```

### 常见状态码

| HTTP 状态码 | 含义 |
| --- | --- |
| 400 | 请求参数错误（如文件为空、无效的文件 ID） |
| 401 | 缺少 Token、Token 无效 / 已过期 / 已吊销 |
| 403 | Token 缺少对应 scope 权限 |
| 404 | 文件或接口不存在 |
| 413 | 文件超过大小上限 |
| 422 | 参数格式校验失败 |
| 500 | 服务内部错误 |

---

## 3. 接口列表

### 3.1 校验 Token

`GET /openapi/minipic/me`

所需权限：任意有效 Token。

返回示例：

```json
{
  "code": 0,
  "data": {
    "token_name": "PicGo",
    "prefix": "mtr_ab12",
    "scopes": ["upload", "read"],
    "expires_at": null,
    "username": "alice"
  }
}
```

### 3.2 上传图片

`POST /openapi/minipic/upload`

所需权限：`upload`。

请求类型：`multipart/form-data`

| 字段 | 必填 | 说明 |
| --- | --- | --- |
| `file` | 是 | 图片文件 |
| `bucket` | 否 | 目标存储桶；普通用户只能使用自己的专属桶，不传则使用默认桶 |

返回示例：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "id": "3955...",
    "bucket": "img",
    "object_key": "2026/20261231120000123123456.png",
    "original_name": "image.png",
    "size": 102400,
    "width": 1920,
    "height": 1080,
    "url": "https://pic.minims.cn/proxy/plain/img/2026/20261231120000123123456.png",
    "markdown": "![image.png](https://pic.minims.cn/proxy/plain/img/2026/20261231120000123123456.png)",
    "html": "<img src=\"https://pic.minims.cn/proxy/plain/img/2026/20261231120000123123456.png\" alt=\"image.png\">",
    "bbcode": "[img]https://pic.minims.cn/proxy/plain/img/2026/20261231120000123123456.png[/img]",
    "duplicate": false
  }
}
```

说明：

- 图片外链格式固定为 `{当前访问域名}/proxy/plain/{bucket}/{object_key}`，无论使用哪个已绑定域名访问，返回的外链都使用本次请求的域名。
- 相同内容（MD5 相同）在同一用户、同一存储桶内命中秒传，`duplicate` 为 `true`，不会重复占用存储。
- 图片上传成功后由后台生成缩略图等派生版本，不影响本次响应。

### 3.3 查询文件列表

`GET /openapi/minipic/files`

所需权限：`read`。

| 参数 | 默认 | 说明 |
| --- | --- | --- |
| `page` | `1` | 页码 |
| `page_size` | `20` | 每页数量（1–100） |
| `bucket` | - | 按存储桶过滤 |
| `keyword` | - | 按文件名关键词过滤 |

返回 `data` 包含 `items`、`total`、`page`、`page_size`。普通用户 Token 仅能查看自己的文件，管理员 Token 可查看全平台文件。

### 3.4 删除文件

`DELETE /openapi/minipic/files/{file_id}`

所需权限：`delete`。

删除为**移入回收站**（可在后台恢复或到期自动清理），不是物理删除。普通用户 Token 只能删除自己的文件，管理员 Token 可删除全平台文件。

返回示例：

```json
{
  "code": 0,
  "message": "已移入回收站",
  "data": { "id": "3955..." }
}
```

---

## 4. 请求示例

### curl

```bash
curl -X POST "https://pic.minims.cn/openapi/minipic/upload" \
  -H "Authorization: Bearer mtr_xxxxxxxx" \
  -F "file=@./image.png"
```

### Python

```python
import requests

res = requests.post(
    "https://pic.minims.cn/openapi/minipic/upload",
    headers={"Authorization": "Bearer mtr_xxxxxxxx"},
    files={"file": ("image.png", open("image.png", "rb"))},
    timeout=60,
)
res.raise_for_status()
data = res.json()["data"]
print(data["url"])
```

### Node.js

```javascript
import { readFile } from "node:fs/promises";

const form = new FormData();
form.append("file", new Blob([await readFile("./image.png")]), "image.png");

const res = await fetch("https://pic.minims.cn/openapi/minipic/upload", {
  method: "POST",
  headers: { Authorization: "Bearer mtr_xxxxxxxx" },
  body: form,
});
const json = await res.json();
if (json.code !== 0) throw new Error(json.message);
console.log(json.data.url);
```

---

## 5. 旧路径兼容与下线计划

早期版本接口位于 `/api/v1/*`，当前仍保留为兼容别名，但：

- 不会出现在接口文档中；响应会附带 `Deprecation: true`、`Sunset: Wed, 30 Jun 2027 23:59:59 GMT`、`Link: </openapi/minipic>; rel="successor-version"` 响应头；
- **计划于 2027-06-30 下线**，请尽快将已有脚本 / PicGo 配置迁移到 `/openapi/minipic/*`。

新旧路径对应关系：

| 旧路径 | 新路径 |
| --- | --- |
| `GET /api/v1/me` | `GET /openapi/minipic/me` |
| `POST /api/v1/upload` | `POST /openapi/minipic/upload` |
| `GET /api/v1/files` | `GET /openapi/minipic/files` |
| `DELETE /api/v1/files/{id}` | `DELETE /openapi/minipic/files/{id}` |

---

## 6. 相关文档

- S3 兼容协议接入（PicGo / Halo / rclone）：见 README「对接 PicGo」与「S3 兼容网关」
- 图片处理与代理策略：见 README「图片代理（imgproxy 风格）」
- 完整接口清单：见 README「API 接口」
