"""邮件发送服务：基于 SMTP（SSL / STARTTLS / 明文）发送验证码与测试邮件。

smtplib 是同步阻塞的，统一放到线程池执行，避免阻塞事件循环。
邮件正文使用表格式内联样式模板，兼容常见邮箱客户端。
"""
import asyncio
import base64
import html as html_lib
import io
import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from PIL import Image

from app.services.site_config import SiteConfig

_EMAIL_FONT = (
    "'PingFang SC','Noto Sans SC','Source Han Sans SC','Microsoft YaHei',"
    "'Helvetica Neue',Arial,sans-serif"
)


def _send_sync(
    cfg: SiteConfig,
    to_email: str,
    subject: str,
    text: str,
    html: str | None = None,
    inline_images: dict[str, tuple[bytes, str]] | None = None,
) -> None:
    msg = EmailMessage()
    from_name = (cfg.smtp_from_name or cfg.site_name or "MiniPic").strip()
    msg["From"] = formataddr((from_name, cfg.smtp_from_email))
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
        if inline_images:
            html_part = msg.get_payload()[1]
            for cid, (data, subtype) in inline_images.items():
                html_part.add_related(
                    data,
                    maintype="image",
                    subtype=subtype,
                    cid=f"<{cid}>",
                    filename=f"{cid}.{subtype}",
                )

    host = cfg.smtp_host.strip()
    port = int(cfg.smtp_port or 465)
    encryption = (cfg.smtp_encryption or "ssl").lower()
    if encryption == "ssl":
        server: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=15)
    else:
        server = smtplib.SMTP(host, port, timeout=15)
    try:
        server.ehlo()
        if encryption == "starttls":
            server.starttls()
            server.ehlo()
        if cfg.smtp_username:
            server.login(cfg.smtp_username, cfg.smtp_password or "")
        server.send_message(msg)
    finally:
        try:
            server.quit()
        except Exception:
            pass


async def send_mail(
    cfg: SiteConfig,
    to_email: str,
    subject: str,
    text: str,
    html: str | None = None,
    inline_images: dict[str, tuple[bytes, str]] | None = None,
) -> None:
    await asyncio.to_thread(_send_sync, cfg, to_email, subject, text, html, inline_images)


def _email_link(to_email: str) -> str:
    """正文中的收件邮箱链接（蓝色加粗下划线）。"""
    safe = html_lib.escape(to_email)
    return (
        f"<a href=\"mailto:{safe}\" style=\"color:#155eef;font-weight:700;"
        f"text-decoration:underline;\">{safe}</a>"
    )


def _data_url_to_png(data_url: str) -> bytes | None:
    """将站点 Logo 的 data URL 转为 96px PNG，便于以 CID 内嵌到邮件中。"""
    try:
        header, b64 = data_url.split(",", 1)
        if ";base64" not in header:
            return None
        raw = base64.b64decode(b64)
        with Image.open(io.BytesIO(raw)) as img:
            img = img.convert("RGBA")
            img.thumbnail((96, 96))
            side = max(img.size)
            canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            canvas.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
            buf = io.BytesIO()
            canvas.save(buf, format="PNG")
            return buf.getvalue()
    except Exception:
        return None


def _brand_mark_html(cfg: SiteConfig, site_name: str) -> tuple[str, dict[str, tuple[bytes, str]]]:
    """品牌标识：优先使用站点 Logo 图片（data URL 转为 CID 内嵌，http(s) 直接引用），
    未配置或无法解析时回退为首字圆形徽标。
    """
    logo = (cfg.site_logo or "").strip()
    safe_alt = html_lib.escape(site_name, quote=True)
    if logo.startswith("data:image/"):
        png = _data_url_to_png(logo)
        if png:
            cid = "minipic-brand-logo"
            mark = (
                f"<img src=\"cid:{cid}\" width=\"30\" height=\"30\" alt=\"{safe_alt}\" "
                "style=\"display:block;width:30px;height:30px;border-radius:50%;"
                "object-fit:cover;border:0;\">"
            )
            return mark, {cid: (png, "png")}
    elif logo.startswith(("http://", "https://")):
        safe_logo = html_lib.escape(logo, quote=True)
        mark = (
            f"<img src=\"{safe_logo}\" width=\"30\" height=\"30\" alt=\"{safe_alt}\" "
            "style=\"display:block;width:30px;height:30px;border-radius:50%;"
            "object-fit:cover;border:0;\">"
        )
        return mark, {}
    initial = html_lib.escape((site_name or "M").strip()[:1] or "M")
    mark = (
        "<table role=\"presentation\" cellpadding=\"0\" cellspacing=\"0\" border=\"0\" "
        "style=\"display:inline-table;vertical-align:middle;\"><tr>"
        "<td width=\"30\" height=\"30\" align=\"center\" valign=\"middle\" "
        "style=\"width:30px;height:30px;border-radius:50%;background-color:#155eef;"
        "background-image:linear-gradient(135deg,#1f6fff 0%,#22b8ff 100%);"
        "color:#ffffff;font-size:14px;font-weight:700;line-height:30px;"
        f"text-align:center;\">{initial}</td></tr></table>"
    )
    return mark, {}


def _render_email_html(
    cfg: SiteConfig,
    *,
    eyebrow: str,
    title: str,
    intro_html: str,
    body_html: str,
) -> tuple[str, dict[str, tuple[bytes, str]]]:
    """统一邮件外壳：浅蓝背景 + 白色圆角卡片 + 顶部品牌渐变条 + 底部品牌区。

    返回 (html, inline_images)，inline_images 为需要以 CID 内嵌的图片。
    """
    site_name = (cfg.site_name or "MiniPic").strip() or "MiniPic"
    safe_name = html_lib.escape(site_name)
    mark, inline_images = _brand_mark_html(cfg, site_name)
    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="color-scheme" content="light only">
<title>{html_lib.escape(title)}</title>
</head>
<body style="margin:0;padding:0;background-color:#eef4ff;font-family:{_EMAIL_FONT};">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" \
style="width:100%;background-color:#eef4ff;background-image:linear-gradient(180deg,#e8f1ff 0%,#f6f9ff 100%);\
padding:32px 12px;box-sizing:border-box;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0" \
style="width:100%;max-width:600px;background-color:#ffffff;border-radius:18px;border:1px solid #dfe9f8;overflow:hidden;">
          <tr>
            <td style="height:4px;line-height:4px;font-size:4px;background-color:#1f6fff;background-image:linear-gradient(90deg,#1f6fff 0%,#22b8ff 100%);">&nbsp;</td>
          </tr>
          <tr>
            <td style="padding:34px 40px 0 40px;">
              <div style="font-size:12px;line-height:1.5;font-weight:600;letter-spacing:1.5px;color:#8a96ab;">{html_lib.escape(eyebrow)}</div>
              <h1 style="margin:12px 0 0 0;font-size:24px;line-height:1.35;font-weight:700;color:#0f172a;letter-spacing:0.3px;">{html_lib.escape(title)}</h1>
            </td>
          </tr>
          <tr>
            <td style="padding:16px 40px 0 40px;font-size:15px;line-height:1.85;color:#3b475c;">{intro_html}</td>
          </tr>
          {body_html}
          <tr>
            <td style="padding:28px 40px 0 40px;">
              <div style="height:1px;line-height:1px;font-size:1px;background-color:#e8eef8;">&nbsp;</div>
            </td>
          </tr>
          <tr>
            <td align="center" style="padding:22px 40px 30px 40px;">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" align="center" style="margin:0 auto;">
                <tr>
                  <td valign="middle" style="padding-right:8px;">{mark}</td>
                  <td valign="middle" style="font-size:16px;line-height:1.4;font-weight:700;color:#0f172a;letter-spacing:0.4px;">{safe_name}</td>
                </tr>
              </table>
              <div style="margin-top:12px;font-size:12.5px;line-height:1.8;color:#8a96ab;">简单 · 快速 · 安全的图片托管与分享工具</div>
              <div style="margin-top:4px;font-size:12px;line-height:1.8;color:#a3adbd;">本邮件由系统自动发送，请勿直接回复。</div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
    return html, inline_images


def _code_body_html(code: str, minutes: int, safe_name: str, ignore_note: str) -> str:
    """验证码正文：虚线验证码框 + 安全提示。"""
    safe_code = html_lib.escape(code)
    return f"""
          <tr>
            <td style="padding:24px 40px 0 40px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" \
style="width:100%;background-color:#f3f8ff;border:1px dashed #b9d3fb;border-radius:14px;">
                <tr>
                  <td align="center" style="padding:26px 12px;">
                    <div style="padding-left:10px;font-family:'SFMono-Regular',Consolas,'Liberation Mono',Menlo,monospace;font-size:38px;line-height:1.25;font-weight:800;letter-spacing:10px;color:#155eef;white-space:nowrap;">{safe_code}</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:22px 40px 0 40px;font-size:13.5px;line-height:1.9;color:#7c8799;">
              <div style="color:#334155;font-weight:600;">验证码 {minutes} 分钟内有效，填写成功后立即失效。</div>
              <div style="margin-top:6px;">{safe_name} 不会通过电话、聊天软件或邮件向你索要验证码。</div>
              <div style="margin-top:6px;">{html_lib.escape(ignore_note)}</div>
            </td>
          </tr>"""


async def send_verification_code(
    cfg: SiteConfig, to_email: str, code: str, minutes: int = 10
) -> None:
    site_name = cfg.site_name or "MiniPic"
    subject = f"【{site_name}】注册验证码"
    safe_name = html_lib.escape(site_name)
    ignore_note = "如果这不是你的本人操作，请忽略本邮件，账号不会被创建。"
    text = (
        f"你正在使用 {to_email} 注册「{site_name}」账号。\n"
        f"你的注册验证码是：{code}，{minutes} 分钟内有效，填写成功后立即失效。\n"
        f"{site_name} 不会通过电话、聊天软件或邮件向你索要验证码。\n"
        f"{ignore_note}"
    )
    html, inline_images = _render_email_html(
        cfg,
        eyebrow=f"{site_name} · 账号验证",
        title="注册验证码",
        intro_html=(
            f"你正在使用 {_email_link(to_email)} 注册「{safe_name}」账号。"
            "把下面这 6 位数字填回注册页面，即可完成注册。"
        ),
        body_html=_code_body_html(code, minutes, safe_name, ignore_note),
    )
    await send_mail(cfg, to_email, subject, text, html, inline_images)


async def _send_code_mail(
    cfg: SiteConfig,
    to_email: str,
    code: str,
    *,
    title: str,
    action_text: str,
    intro_tail: str,
    ignore_note: str,
    minutes: int = 10,
) -> None:
    site_name = cfg.site_name or "MiniPic"
    subject = f"【{site_name}】{title}"
    safe_name = html_lib.escape(site_name)
    text = (
        f"你正在使用 {to_email} {action_text}「{site_name}」账号。\n"
        f"你的{title}是：{code}，{minutes} 分钟内有效，填写成功后立即失效。\n"
        f"{site_name} 不会通过电话、聊天软件或邮件向你索要验证码。\n"
        f"{ignore_note}"
    )
    html, inline_images = _render_email_html(
        cfg,
        eyebrow=f"{site_name} · 账号验证",
        title=title,
        intro_html=(
            f"你正在使用 {_email_link(to_email)} {action_text}「{safe_name}」账号。{intro_tail}"
        ),
        body_html=_code_body_html(code, minutes, safe_name, ignore_note),
    )
    await send_mail(cfg, to_email, subject, text, html, inline_images)


async def send_login_code(cfg: SiteConfig, to_email: str, code: str, minutes: int = 10) -> None:
    await _send_code_mail(
        cfg,
        to_email,
        code,
        title="登录验证码",
        action_text="登录",
        intro_tail="把下面这 6 位数字填回登录页面，即可完成登录。",
        ignore_note="如果这不是你的本人操作，请忽略本邮件，账号不会被登录。",
        minutes=minutes,
    )


async def send_password_reset_code(
    cfg: SiteConfig, to_email: str, code: str, minutes: int = 10
) -> None:
    await _send_code_mail(
        cfg,
        to_email,
        code,
        title="重置密码验证码",
        action_text="重置",
        intro_tail="把下面这 6 位数字填回验证页面，即可设置新的登录密码。",
        ignore_note="如果这不是你的本人操作，请忽略本邮件，密码不会被修改。",
        minutes=minutes,
    )


async def send_email_change_old_code(
    cfg: SiteConfig, to_email: str, code: str, minutes: int = 10
) -> None:
    """更换邮箱第一步：向当前已绑定邮箱发送身份验证码。"""
    await _send_code_mail(
        cfg,
        to_email,
        code,
        title="更换邮箱验证码",
        action_text="更换",
        intro_tail="请把下面这 6 位数字填回个人中心，验证通过后即可绑定新邮箱。",
        ignore_note="如果这不是你的本人操作，请忽略本邮件，并建议及时修改登录密码。",
        minutes=minutes,
    )


async def send_email_bind_code(
    cfg: SiteConfig, to_email: str, code: str, minutes: int = 10
) -> None:
    """未绑定邮箱的账号首次绑定：向新邮箱发送绑定验证码。"""
    await _send_code_mail(
        cfg,
        to_email,
        code,
        title="绑定邮箱验证码",
        action_text="绑定",
        intro_tail="请把下面这 6 位数字填回个人中心，即可完成邮箱绑定。",
        ignore_note="如果这不是你的本人操作，请忽略本邮件，邮箱不会被绑定。",
        minutes=minutes,
    )


async def send_email_change_new_code(
    cfg: SiteConfig, to_email: str, code: str, minutes: int = 10
) -> None:
    """更换邮箱第二步：向新邮箱发送确认验证码。"""
    await _send_code_mail(
        cfg,
        to_email,
        code,
        title="新邮箱确认验证码",
        action_text="绑定新邮箱到",
        intro_tail="请把下面这 6 位数字填回个人中心，即可完成邮箱更换。",
        ignore_note="如果这不是你的本人操作，请忽略本邮件，邮箱不会被更换。",
        minutes=minutes,
    )


async def send_test_mail(cfg: SiteConfig, to_email: str) -> None:
    site_name = cfg.site_name or "MiniPic"
    subject = f"【{site_name}】邮件服务测试"
    safe_name = html_lib.escape(site_name)
    text = (
        f"这是一封来自「{site_name}」的测试邮件。\n"
        "如果你能正常看到这封邮件，说明当前 SMTP 配置可用，验证码邮件可以正常送达。\n"
        "本邮件由系统自动发送，请勿直接回复。"
    )
    body_html = """
          <tr>
            <td style="padding:24px 40px 0 40px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" \
style="width:100%;background-color:#f0fbf7;border:1px dashed #9fe0c8;border-radius:14px;">
                <tr>
                  <td align="center" style="padding:24px 12px;">
                    <div style="font-size:17px;line-height:1.5;font-weight:700;color:#047857;letter-spacing:0.5px;">✓ SMTP 配置可用</div>
                    <div style="margin-top:6px;font-size:13px;line-height:1.7;color:#4b8f7c;">验证码邮件可以正常送达</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:22px 40px 0 40px;font-size:13.5px;line-height:1.9;color:#7c8799;">
              <div>邮件服务已开启，用户注册、邮箱验证码登录与找回密码将使用该邮箱发送验证码。</div>
              <div style="margin-top:6px;">如非本人操作，请忽略本邮件。</div>
            </td>
          </tr>"""
    html, inline_images = _render_email_html(
        cfg,
        eyebrow=f"{site_name} · 邮件服务",
        title="邮件服务测试",
        intro_html=(
            f"这是一封来自「{safe_name}」的测试邮件。"
            "如果你能正常看到这封邮件，说明当前 SMTP 配置可用，验证码邮件可以正常送达。"
        ),
        body_html=body_html,
    )
    await send_mail(cfg, to_email, subject, text, html, inline_images)
