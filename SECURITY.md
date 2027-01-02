# Security Policy

## 支持的版本

安全修复仅针对当前主分支的最新版本。

## 报告漏洞

请**不要**在公开 issue 中披露安全问题。请通过以下方式私下联系维护者：

- 使用 GitHub 仓库的 **Security → Report a vulnerability**（私密漏洞报告）；或
- 邮件联系维护者（见仓库主页联系信息），并注明 "MiniPic Security"。

请尽量包含：受影响的版本/提交、复现步骤、可能的利用方式，以及你的修复建议（如有）。我们会在收到报告后尽快确认，并在修复发布后致谢（如你愿意）。

## 部署安全清单

- 不要使用示例或弱口令：`JWT_SECRET` 至少 32 位随机字符，`INIT_ADMIN_PASSWORD` 强密码，`GATEWAY_*` 与存储端凭据分离。
- `.env` 不入库；若已泄露请立即轮换全部凭据并用 `git filter-repo` 清理历史。
- 生产环境关闭 `AUTO_OPEN_BROWSER`，仅在可信反向代理之后才设置 `TRUST_PROXY_HEADERS=true`。
- 通过 HTTPS 对外提供服务；日志中不打印明文凭据与密码（代码已遵循，贡献时请保持）。
- 定期备份数据库与对象存储，谨慎开放 `/docs` 与 RustFS 控制台到公网。
