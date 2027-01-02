import io
import re

# 同步补全分辨率时只读取对象头部这么多字节，避免整张下载
PROBE_HEAD_BYTES = 64 * 1024

_SVG_NUM_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*(?:px|pt|em|rem)?\s*$", re.I)
_SVG_ATTR_RE = re.compile(r"\b(width|height|viewBox)\s*=\s*[\"']([^\"']+)[\"']", re.I)
_SVG_VIEWBOX_RE = re.compile(r"^\s*(-?[\d.]+)\s+(-?[\d.]+)\s+([\d.]+)\s+([\d.]+)\s*$")


def _webp_size(data: bytes) -> tuple[int | None, int | None]:
    """直接从 WebP 文件头解析画布尺寸（VP8X/VP8/VP8L）。

    扩展 WebP（VP8X，常见于带透明/动图/元数据的图）用 PIL 打开截断字节会失败，
    但其尺寸就写在 RIFF 头之后，无需读取完整对象即可拿到。
    """
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None, None
    kind = data[12:16]
    if kind == b"VP8X":
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    if kind == b"VP8 " and len(data) >= 30:
        return int.from_bytes(data[26:28], "little") & 0x3FFF, int.from_bytes(data[28:30], "little") & 0x3FFF
    if kind == b"VP8L" and len(data) >= 25:
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    return None, None


def _svg_size(data: bytes) -> tuple[int | None, int | None]:
    """从 SVG 根标签的 width/height 或 viewBox 提取视口尺寸。

    只取 <svg 之后的有限长度：draw.io 等文件的根标签可能带极长的 content 属性，
    用「匹配到 >」的方式会在文件头截断时找不到闭合标签而失败。
    """
    idx = data.find(b"<svg")
    if idx < 0:
        return None, None
    tag_bytes = data[idx : idx + 4096]
    end = tag_bytes.find(b">")
    if end > 0:
        tag_bytes = tag_bytes[:end]
    tag = tag_bytes.decode("utf-8", errors="ignore")
    attrs: dict[str, str] = {}
    for name, value in _SVG_ATTR_RE.findall(tag):
        attrs.setdefault(name.lower(), value.strip())

    def _parse_num(value: str | None) -> int | None:
        if not value:
            return None
        n = _SVG_NUM_RE.match(value)
        return int(round(float(n.group(1)))) if n else None

    w = _parse_num(attrs.get("width"))
    h = _parse_num(attrs.get("height"))
    if w and h:
        return w, h
    vb = _SVG_VIEWBOX_RE.match(attrs.get("viewbox", ""))
    if vb:
        return (w or int(round(float(vb.group(3)))), h or int(round(float(vb.group(4)))))
    return w, h


def image_size_from_bytes(data: bytes) -> tuple[int | None, int | None]:
    """从（可以是不完整的）图片头部字节提取宽高；非图片或解析失败返回 (None, None)。

    WebP（VP8X/VP8/VP8L）与 SVG 直接从文件头解析；其余格式由 PIL 读取文件头，
    不需要解码像素，配合 S3 Range 请求只取前 64KB 即可拿到分辨率。
    """
    if not data:
        return None, None
    head = data[:8192].lstrip()
    if head.startswith(b"<svg") or head.startswith(b"<?xml"):
        return _svg_size(data)
    if data[:4] == b"RIFF":
        return _webp_size(data)
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as im:
            return int(im.width), int(im.height)
    except Exception:
        return None, None


def image_size(data: bytes, content_type: str | None) -> tuple[int | None, int | None]:
    """提取图片宽高；非图片或解析失败时返回 (None, None)。"""
    if content_type and content_type.startswith("image/"):
        return image_size_from_bytes(data)
    return None, None


def dimension_metadata(width: int | None, height: int | None) -> dict[str, str]:
    """把宽高转换为 S3 自定义元数据字典（对应 x-amz-meta-width / x-amz-meta-height）。"""
    if width and height and width > 0 and height > 0:
        return {"width": str(int(width)), "height": str(int(height))}
    return {}


def dimensions_from_metadata(meta: dict | None) -> tuple[int | None, int | None]:
    """从 HeadObject 返回的 Metadata 读取 width/height；缺失或非法返回 (None, None)。"""
    if not meta:
        return None, None
    lowered = {str(k).lower(): str(v).strip() for k, v in meta.items()}
    try:
        w = int(lowered.get("width", ""))
        h = int(lowered.get("height", ""))
    except ValueError:
        return None, None
    if w > 0 and h > 0:
        return w, h
    return None, None
