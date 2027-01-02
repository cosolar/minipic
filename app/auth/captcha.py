"""图形验证码：内存存储 + Pillow 生成 PNG，一次性校验、5 分钟有效。"""
import base64
import io
import random
import secrets
import threading
import time

from PIL import Image, ImageDraw, ImageFont

TTL_SECONDS = 300
_MAX_ITEMS = 5000
# 去掉易混淆字符 0/O/1/I/L
_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

_lock = threading.Lock()
_store: dict[str, tuple[str, float]] = {}


def _load_font(size: int = 28):
    for path in (
        "arial.ttf",
        "DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "C:/Windows/Fonts/arialbd.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _render_image(code: str) -> str:
    width, height = 132, 46
    img = Image.new("RGB", (width, height), (242, 247, 255))
    draw = ImageDraw.Draw(img)
    font = _load_font(28)
    # 干扰线
    for _ in range(5):
        color = (random.randint(150, 210), random.randint(170, 220), random.randint(200, 245))
        draw.line(
            (
                random.randint(0, width),
                random.randint(0, height),
                random.randint(0, width),
                random.randint(0, height),
            ),
            fill=color,
            width=1,
        )
    # 噪点
    for _ in range(90):
        color = (random.randint(170, 225), random.randint(180, 230), random.randint(200, 245))
        draw.point((random.randint(0, width - 1), random.randint(0, height - 1)), fill=color)
    # 字符
    x = 14
    for ch in code:
        color = (random.randint(20, 90), random.randint(70, 140), random.randint(140, 220))
        y = random.randint(4, 12)
        draw.text((x, y), ch, font=font, fill=color)
        x += 27 + random.randint(-2, 3)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _prune(now: float) -> None:
    expired = [k for k, (_, exp) in _store.items() if exp <= now]
    for k in expired:
        _store.pop(k, None)
    if len(_store) > _MAX_ITEMS:
        for k in list(_store.keys())[: len(_store) - _MAX_ITEMS]:
            _store.pop(k, None)


def create_captcha() -> tuple[str, str, str]:
    """生成验证码，返回 (captcha_id, 明文验证码, data URL 图片)。"""
    code = "".join(secrets.choice(_CHARS) for _ in range(4))
    cid = secrets.token_urlsafe(16)
    image = _render_image(code)
    now = time.monotonic()
    with _lock:
        _prune(now)
        _store[cid] = (code.upper(), now + TTL_SECONDS)
    return cid, code, image


def verify_captcha(captcha_id: str, code: str) -> bool:
    """一次性校验：无论对错都作废该 captcha_id，需前端刷新验证码。"""
    if not captcha_id or not code:
        return False
    now = time.monotonic()
    with _lock:
        item = _store.pop(captcha_id, None)
    if item is None:
        return False
    expected, expires = item
    if expires <= now:
        return False
    return code.strip().upper() == expected
