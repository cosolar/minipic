import datetime
import hashlib
import hmac
import urllib.parse

# --------------------------------------------------------------------------- #
# AWS Signature V4 服务端校验（S3）
# --------------------------------------------------------------------------- #

def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _signing_key(secret: str, date_stamp: str, region: str, service: str) -> bytes:
    k = _hmac(("AWS4" + secret).encode("utf-8"), date_stamp)
    k = _hmac(k, region)
    k = _hmac(k, service)
    k = _hmac(k, "aws4_request")
    return k


def _aws_encode(component: str, encode_slash: bool) -> str:
    """按 AWS 规则对单个组件做 URI 编码（保留 unreserved，可选保留 '/')。"""
    out = []
    for b in component.encode("utf-8"):
        c = chr(b)
        if c.isalnum() or c in "-._~":
            out.append(c)
        elif c == "/" and not encode_slash:
            out.append("/")
        else:
            out.append("%" + format(b, "02X"))
    return "".join(out)


def _canonical_uri(raw_path: str) -> str:
    decoded = urllib.parse.unquote_to_bytes(raw_path)
    encoded_segments = []
    for seg in decoded.split(b"/"):
        s = "".join(
            chr(b) if (chr(b).isalnum() or chr(b) in "-._~") else "%" + format(b, "02X")
            for b in seg
        )
        encoded_segments.append(s)
    return "/".join(encoded_segments)


def _canonical_query(query_string: str) -> str:
    if not query_string:
        return ""
    pairs = []
    for part in query_string.split("&"):
        if "=" in part:
            k, v = part.split("=", 1)
        else:
            k, v = part, ""
        k = urllib.parse.unquote(k)
        v = urllib.parse.unquote(v)
        # 查询串中 '/' 必须转义为 %2F（与 URI 路径段不同），否则 prefix=tmp/ 这类参数校验不过
        pairs.append((_aws_encode(k, encode_slash=True), _aws_encode(v, encode_slash=True)))
    pairs.sort()
    return "&".join(f"{k}={v}" for k, v in pairs)


def _canonical_headers(headers: dict, signed_headers: list) -> str:
    items = []
    for h in signed_headers:
        hl = h.lower()
        val = " ".join(headers.get(hl, "").split())  # trim + 压缩空白
        items.append((hl, val))
    items.sort(key=lambda x: x[0])
    return "".join(f"{k}:{v}\n" for k, v in items)


def _parse_auth(auth_header: str):
    auth_header = auth_header.strip()
    _, _, rest = auth_header.partition(" ")
    parts: dict = {}
    for p in rest.split(","):
        if "=" in p:
            key, _, value = p.partition("=")
            parts[key.strip()] = value.strip().strip('"')
    cred = parts["Credential"]
    ak, date_stamp, region, service, _ = cred.split("/")
    signed_headers = parts["SignedHeaders"].split(";")
    signature = parts["Signature"]
    return ak, date_stamp, region, service, signed_headers, signature


def access_key_from_header(auth_header: str) -> str | None:
    """从 Authorization 头提取 Access Key（格式非法返回 None）。"""
    try:
        ak, *_ = _parse_auth(auth_header)
        return ak or None
    except Exception:
        return None


def _secret_for_key(ak: str) -> str | None:
    # 委托给网关密钥服务：数据库保存的密钥优先，未加载时回退环境变量
    from app.services import gateway_service

    return gateway_service.get_secret_for_key(ak)


def verify_signature(
    method: str,
    raw_path: str,
    query_string: str,
    headers: dict,
    body: bytes,
    auth_header: str,
) -> bool:
    """校验 AWS SigV4 签名，成功返回 True。"""
    try:
        ak, date_stamp, region, service, signed_headers, expected = _parse_auth(auth_header)
    except Exception:
        return False

    secret = _secret_for_key(ak)
    if not secret:
        return False

    # 时效校验（±15 分钟），防止重放
    amz_date = headers.get("x-amz-date")
    if amz_date:
        try:
            req_time = datetime.datetime.strptime(
                amz_date, "%Y%m%dT%H%M%SZ"
            ).replace(tzinfo=datetime.timezone.utc)
            now = datetime.datetime.now(datetime.timezone.utc)
            if abs((now - req_time).total_seconds()) > 900:
                return False
        except Exception:
            return False

    # payload hash：优先使用 x-amz-content-sha256 头（S3 对简单上传发送真实哈希）
    payload_hash = headers.get("x-amz-content-sha256")
    if not payload_hash:
        payload_hash = hashlib.sha256(body).hexdigest()
    # 对于 UNSIGNED-PAYLOAD / STREAMING-... 形式，按字面值参与签名计算（已在请求中签名）

    try:
        signed_headers_lower = ";".join(sorted(h.lower() for h in signed_headers))
        canonical = (
            f"{method}\n"
            f"{_canonical_uri(raw_path)}\n"
            f"{_canonical_query(query_string)}\n"
            f"{_canonical_headers(headers, signed_headers)}\n"
            f"{signed_headers_lower}\n"
            f"{payload_hash}"
        )
        string_to_sign = (
            f"AWS4-HMAC-SHA256\n{amz_date}\n"
            f"{date_stamp}/{region}/{service}/aws4_request\n"
            f"{hashlib.sha256(canonical.encode('utf-8')).hexdigest()}"
        )
        sig = hmac.new(
            _signing_key(secret, date_stamp, region, service),
            string_to_sign.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
    except Exception:
        return False
    return hmac.compare_digest(sig, expected)


def decode_chunked(body: bytes) -> bytes:
    """解码 aws-chunked 传输编码，提取真实负载字节。"""
    out = bytearray()
    i = 0
    n = len(body)
    while i < n:
        crlf = body.find(b"\r\n", i)
        if crlf == -1:
            break
        size_line = body[i:crlf].decode("utf-8", "ignore")
        size_hex = size_line.split(";")[0].strip()
        if not size_hex:
            break
        try:
            chunk_size = int(size_hex, 16)
        except ValueError:
            break
        i = crlf + 2
        if chunk_size == 0:
            break  # 最后一个分片，无数据
        out += body[i : i + chunk_size]
        i = i + chunk_size + 2  # 跳过数据 + 结尾 \r\n
    return bytes(out)
