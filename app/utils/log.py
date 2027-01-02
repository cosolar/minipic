import logging
import logging.config
import sys

from app.config import settings

_logging_ready = False


def setup_logging() -> None:
    """配置全局日志：控制台（可选文件）+ uvicorn 访问日志。

    在 app 启动最早阶段调用一次即可。敏感信息（密码、密钥、完整鉴权头）禁止入日志。
    """
    global _logging_ready
    if _logging_ready:
        return
    _logging_ready = True

    level = getattr(logging, str(settings.LOG_LEVEL).upper(), logging.INFO)
    handlers = ["console"]

    file_handler: dict = {}
    if settings.LOG_FILE:
        file_handler["file"] = {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": settings.LOG_FILE,
            "maxBytes": 10 * 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
            "formatter": "standard",
        }
        handlers.append("file")

    config = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "standard": {
                "format": (
                    "%(asctime)s [%(levelname)s] %(name)s "
                    "%(filename)s:%(lineno)d | %(message)s"
                ),
                "datefmt": "%Y-%m-%d %H:%M:%S",
            }
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": sys.stdout,
                "formatter": "standard",
            },
            **file_handler,
        },
        "loggers": {
            # 业务日志
            "minipic": {"handlers": handlers, "level": level, "propagate": False},
            # 让 uvicorn 自带的访问/错误日志复用同一套格式与输出
            "uvicorn": {"handlers": handlers, "level": level, "propagate": False},
            "uvicorn.access": {
                "handlers": handlers,
                "level": level,
                "propagate": False,
            },
            "uvicorn.error": {
                "handlers": handlers,
                "level": level,
                "propagate": False,
            },
        },
        "root": {"handlers": handlers, "level": level},
    }
    logging.config.dictConfig(config)


def get_logger(name: str | None = None) -> logging.Logger:
    """获取业务 logger。传入子模块名如 'auth' 会得到 minipic.auth。"""
    if name:
        return logging.getLogger(f"minipic.{name}")
    return logging.getLogger("minipic")
