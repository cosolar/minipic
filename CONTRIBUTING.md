# Contributing to MiniPic

感谢你愿意为 MiniPic 做贡献！以下是参与开发的约定。

## 开发环境

```bash
# 后端
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 前端
cd front && npm install
```

本地运行后端用 `python -m app.main`（默认 SQLite，需先按 `.env.example` 创建 `.env`）；前端开发用 `cd front && npm run dev`。

## 提交前检查

请确保以下命令全部通过（CI 也执行相同检查）：

```bash
ruff check app tests tools alembic/env.py
pytest
cd front && npm run build
```

- 测试使用临时 SQLite 与内存 S3 mock，不需要外部服务。
- 修改 `app/db/models.py` 后请执行 `alembic revision --autogenerate -m "..."` 更新迁移脚本，并用 `alembic check` 确认无漂移。

## 代码约定

- 后端：async FastAPI 路由薄、业务逻辑放 `app/services/`；请求/响应模型放 `app/schemas/`；数据库改动保持 SQLite 与 MySQL 双兼容。
- 配置：新增运行时配置优先走「系统设置」入库 + 进程内缓存（参考 `storage_config.py` / `site_config.py`），仅启动期需要的项放 `.env`。
- 前端：Vue 3 `<script setup>`，统一使用 `utils/message.js` 提示与 `utils/api.js` 请求封装，样式使用全局 CSS 变量（避免硬编码主题色）。
- 提交信息建议遵循 Conventional Commits（`feat:` / `fix:` / `docs:` / `refactor:` / `test:` / `chore:`）。

## 行为准则

请保持尊重与建设性。涉及他人隐私、凭据或生产数据的内容请勿写入 issue、PR 或测试用例。

## 许可

提交贡献即表示你同意以 MIT 许可证授权你的代码。
