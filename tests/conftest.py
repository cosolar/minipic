"""pytest 公共配置：在导入应用模块前设置隔离的测试环境。

注意：app.config.settings 在首次导入时读取环境变量，因此这些变量必须在
任何 `from app...` 导入之前写入（conftest 最先被 pytest 加载）。
"""
import os

# 测试用 SQLite 文件（相对项目根目录，执行 pytest 前会被清理）
os.environ["DB_TYPE"] = "sqlite"
os.environ["SQLITE_DB_PATH"] = "./.pytest_test.db"
os.environ["JWT_SECRET"] = "pytest-jwt-secret-0123456789abcdef0123456789abcdef"
os.environ["JWT_EXPIRE_MINUTES"] = "60"
os.environ["INIT_ADMIN_USERNAME"] = "admin"
os.environ["INIT_ADMIN_PASSWORD"] = "pytest-admin-pw"
os.environ["GATEWAY_ACCESS_KEY_ID"] = "pytest-gateway-ak"
os.environ["GATEWAY_SECRET_ACCESS_KEY"] = "pytest-gateway-sk"
os.environ["RUSTFS_ENDPOINT_URL"] = "http://127.0.0.1:9000"
os.environ["RUSTFS_ACCESS_KEY_ID"] = "pytest-rustfs-ak"
os.environ["RUSTFS_SECRET_ACCESS_KEY"] = "pytest-rustfs-sk"
os.environ["RUSTFS_REGION_NAME"] = "us-east-1"
os.environ["RUSTFS_ACL"] = "public-read"
os.environ["RUSTFS_OUTPUT_URL_PATTERN"] = "http://cdn.test/{RUSTFS_BUCKET_NAME}/{path}"
os.environ["RUSTFS_UPLOAD_PATH_PATTERN"] = "{year}/{stamp}.{extName}"
os.environ["AUTO_OPEN_BROWSER"] = "false"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["LOG_LEVEL"] = "WARNING"
# 默认测试跳过图形验证码；验证码专项用例会单独开启
os.environ["CAPTCHA_ENABLED"] = "false"
# 测试中大量用例会连续注册多个账号，放宽注册 IP 限流；限流专项用例单独收紧
os.environ["REGISTER_MAX_PER_IP"] = "1000"

if os.path.exists("./.pytest_test.db"):
    os.remove("./.pytest_test.db")


def pytest_sessionfinish(session, exitstatus):
    """测试结束后清理临时 SQLite 文件。"""
    try:
        if os.path.exists("./.pytest_test.db"):
            os.remove("./.pytest_test.db")
    except OSError:
        pass
