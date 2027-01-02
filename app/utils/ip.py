"""客户端真实 IP 解析。

在 Nginx / 反向代理之后，直接取 request.client.host 只能拿到代理地址，
会导致日志失真、限流对所有用户同时生效。这里按优先级解析代理头。

安全提示：X-Forwarded-For 可被客户端伪造。只有在确信请求经过可控反向代理
（会覆盖而非追加该头）时才应信任；否则攻击者可随意绕过基于 IP 的限流。
生产环境建议由 Nginx 设置 `proxy_set_header X-Real-IP $remote_addr;`，
并以 TRUST_PROXY_HEADERS=1 显式声明信任代理层。
"""
from fastapi import Request

from app.config import settings

# 可能携带真实 IP 的请求头，按优先级排列
_IP_HEADERS = ("x-real-ip", "x-forwarded-for", "cf-connecting-ip")


def client_ip(request: Request) -> str:
    """返回客户端 IP；无法获取时回退到 unknown。"""
    if settings.TRUST_PROXY_HEADERS:
        for name in _IP_HEADERS:
            value = request.headers.get(name)
            if not value:
                continue
            # X-Forwarded-For 可能是 "client, proxy1, proxy2"，第一个才是客户端
            first = value.split(",")[0].strip()
            if first:
                return first

    if request.client and request.client.host:
        return request.client.host
    return "unknown"
