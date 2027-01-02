import base64
import datetime
import re
import secrets
import threading
import time

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import captcha, ratelimit
from app.auth.security import create_access_token, decode_token, hash_password
from app.config import settings
from app.db.base import get_session
from app.db.models import User
from app.schemas.auth import (
    ChangeEmailRequest,
    ChangePasswordByTicketRequest,
    ChangePasswordRequest,
    EmailLoginResponse,
    LoginByCodeRequest,
    LoginByTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SendCodeRequest,
    SendEmailBindCodeRequest,
    SendLoginCodeRequest,
    SendResetCodeRequest,
    TokenResponse,
    UpdateProfileRequest,
    UserOut,
    VerifyCurrentEmailRequest,
)
from app.services import (
    audit_service,
    email_code_service,
    mail_service,
    site_config,
    token_service,
    user_service,
)
from app.utils.ip import client_ip
from app.utils.log import get_logger

log = get_logger("auth")

router = APIRouter(prefix="/api/auth", tags=["auth"])

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    try:
        payload = decode_token(token)
        uid = int(payload.get("sub"))
    except Exception:
        log.warning("鉴权失败：token 无效或已过期")
        raise HTTPException(status_code=401, detail="登录已过期或令牌无效")
    user = await session.get(User, uid)
    if not user:
        log.warning("鉴权失败：用户不存在 user_id=%s", uid)
        raise HTTPException(status_code=401, detail="用户不存在或已被禁用")
    if user.status != 1:
        log.warning("鉴权失败：用户已被禁用 username=%s", user.username)
        raise HTTPException(status_code=401, detail="用户不存在或已被禁用")
    return user


# 密码连续失败达到该次数后，若已启用邮箱服务则改用邮箱验证码登录
EMAIL_LOGIN_FAIL_THRESHOLD = 3
# 邮箱验证码登录后的免原密码改密票据（一次性，10 分钟有效）
_PW_TICKET_TTL_SECONDS = 600
_pw_tickets: dict[str, tuple[int, float]] = {}
_pw_ticket_lock = threading.Lock()


def _issue_pw_ticket(user_id: int) -> str:
    ticket = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _pw_ticket_lock:
        expired = [k for k, (_, exp) in _pw_tickets.items() if exp <= now]
        for k in expired:
            _pw_tickets.pop(k, None)
        _pw_tickets[ticket] = (int(user_id), now + _PW_TICKET_TTL_SECONDS)
    return ticket


def _consume_pw_ticket(ticket: str) -> int | None:
    if not ticket:
        return None
    now = time.monotonic()
    with _pw_ticket_lock:
        item = _pw_tickets.pop(ticket, None)
    if item is None:
        return None
    user_id, expires = item
    if expires <= now:
        return None
    return user_id


# 更换邮箱：旧邮箱验证码通过后的换绑票据（一次性，10 分钟有效，绑定用户与旧邮箱）
_EMAIL_TICKET_TTL_SECONDS = 600
_email_tickets: dict[str, tuple[int, str, float]] = {}
_email_ticket_lock = threading.Lock()


def _issue_email_ticket(user_id: int, email: str) -> str:
    ticket = secrets.token_urlsafe(32)
    now = time.monotonic()
    with _email_ticket_lock:
        expired = [k for k, (_, _, exp) in _email_tickets.items() if exp <= now]
        for k in expired:
            _email_tickets.pop(k, None)
        _email_tickets[ticket] = (int(user_id), email, now + _EMAIL_TICKET_TTL_SECONDS)
    return ticket


def _check_email_ticket(ticket: str, user_id: int, email: str) -> bool:
    if not ticket:
        return False
    now = time.monotonic()
    with _email_ticket_lock:
        item = _email_tickets.get(ticket)
    if item is None:
        return False
    uid, old_email, expires = item
    return expires > now and uid == int(user_id) and old_email == email


def _consume_email_ticket(ticket: str) -> None:
    with _email_ticket_lock:
        _email_tickets.pop(ticket, None)


def _mask_email(email: str) -> str:
    local, _, domain = (email or "").partition("@")
    if not domain:
        return ""
    if len(local) <= 2:
        masked = (local[:1] or "") + "***"
    else:
        masked = local[:2] + "***" + local[-1:]
    return f"{masked}@{domain}"


async def _find_user_by_identifier(session: AsyncSession, identifier: str) -> User | None:
    user = await user_service.get_by_username(session, identifier)
    if user is None and "@" in identifier:
        # 邮箱注册用户的用户名可能不是邮箱（超长时截断），登录框支持直接填邮箱
        user = await user_service.get_by_email(session, identifier.lower())
    return user


def _email_login_required_detail(user: User | None, message: str) -> dict:
    email = (user.email or "") if user else ""
    return {
        "message": message if email else "密码错误次数过多，该账号未绑定邮箱，无法使用验证码登录",
        "email_verify_required": bool(email),
        "email_masked": _mask_email(email) if email else "",
    }


@router.get("/captcha", summary="获取登录图形验证码")
async def get_captcha():
    cid, _code, image = captcha.create_captcha()
    return {"captcha_id": cid, "image": image, "expires_in": captcha.TTL_SECONDS}


@router.post("/login", response_model=TokenResponse, summary="用户登录，获取 JWT")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    captcha_id: str = Form(""),
    captcha_code: str = Form(""),
    session: AsyncSession = Depends(get_session),
):
    ip = client_ip(request)

    # 图形验证码校验（一次性，失败后前端需刷新）
    if settings.CAPTCHA_ENABLED:
        if not captcha_id or not captcha_code:
            raise HTTPException(status_code=400, detail="请输入图形验证码")
        if not captcha.verify_captcha(captcha_id, captcha_code):
            raise HTTPException(status_code=400, detail="图形验证码错误或已过期")

    identifier = (form_data.username or "").strip()
    cfg = site_config.get_site_config()
    email_login_available = site_config.email_verify_enabled(cfg)
    user = await _find_user_by_identifier(session, identifier)

    # 已连续失败 3 次：不再校验密码，必须走邮箱验证码登录
    if email_login_available and ratelimit.failure_count(ip, form_data.username) >= EMAIL_LOGIN_FAIL_THRESHOLD:
        if user and user.email:
            raise HTTPException(
                status_code=403,
                detail=_email_login_required_detail(user, "密码错误次数过多，请使用邮箱验证码登录"),
            )
        if user:
            raise HTTPException(
                status_code=403,
                detail=_email_login_required_detail(user, "密码错误次数过多，该账号未绑定邮箱，无法使用验证码登录"),
            )

    # 限流前置：已锁定时直接拒绝，连密码校验都不做（省 bcrypt 开销，也避免时序侧信道）
    remain = ratelimit.is_locked(ip, form_data.username)
    if remain > 0:
        log.warning(
            "登录被拒：账号临时锁定 username=%s ip=%s 剩余=%ds",
            form_data.username, ip, remain,
        )
        raise HTTPException(
            status_code=429,
            detail=f"登录失败次数过多，请 {remain} 秒后重试",
        )

    if not user_service.authenticate(user, form_data.password):
        # 注意：无论用户名是否存在都返回同样的错误，避免账号枚举
        ratelimit.record_failure(ip, form_data.username)
        log.warning("登录失败 username=%s ip=%s", form_data.username, ip)
        fails = ratelimit.failure_count(ip, form_data.username)
        if email_login_available and fails >= EMAIL_LOGIN_FAIL_THRESHOLD:
            raise HTTPException(
                status_code=403,
                detail=_email_login_required_detail(
                    user, "密码错误次数过多，请使用邮箱验证码登录"
                ),
            )
        lock = ratelimit.is_locked(ip, form_data.username)
        if lock > 0:
            raise HTTPException(
                status_code=429,
                detail=f"登录失败次数过多，请 {lock} 秒后重试",
            )
        audit_service.record_async(
            user_id=user.id if user else None,
            username=form_data.username,
            action="auth.login",
            target=form_data.username,
            detail="密码错误或账号不存在",
            ip=ip,
            status="failure",
        )
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    ratelimit.record_success(ip, form_data.username)
    token = create_access_token(str(user.id), settings.JWT_EXPIRE_MINUTES)
    log.info("登录成功 user_id=%s username=%s ip=%s", user.id, user.username, ip)
    audit_service.record_async(
        user_id=user.id,
        username=user.username,
        action="auth.login",
        target=user.username,
        detail="登录成功",
        ip=ip,
    )
    user.last_login_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    await session.commit()
    return TokenResponse(
        access_token=token, expires_in=settings.JWT_EXPIRE_MINUTES * 60
    )


@router.post("/login-by-token", response_model=TokenResponse, summary="使用个人 API Token 登录，获取 JWT")
async def login_by_token(
    payload: LoginByTokenRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    ip = client_ip(request)
    raw = (payload.token or "").strip()
    if not raw:
        raise HTTPException(status_code=400, detail="请输入 API Token")

    # 与账号密码登录共用限流器，但用独立维度，避免互相影响
    remain = ratelimit.is_locked(ip, "__api_token__")
    if remain > 0:
        raise HTTPException(status_code=429, detail=f"尝试次数过多，请 {remain} 秒后重试")

    verified = await token_service.verify_token(session, raw)
    if not verified:
        ratelimit.record_failure(ip, "__api_token__")
        audit_service.record_async(
            user_id=None,
            username="token",
            action="auth.login",
            target="api_token",
            detail="Token 登录失败：Token 无效、已过期或已吊销",
            ip=ip,
            status="failure",
        )
        raise HTTPException(status_code=401, detail="Token 无效、已过期或已吊销")

    row, user = verified
    ratelimit.record_success(ip, "__api_token__")
    await token_service.touch_token(session, row, ip)
    token = create_access_token(str(user.id), settings.JWT_EXPIRE_MINUTES)
    log.info("Token 登录成功 user_id=%s username=%s token_id=%s ip=%s", user.id, user.username, row.id, ip)
    audit_service.record_async(
        user_id=user.id,
        username=user.username,
        action="auth.login",
        target=user.username,
        detail=f"Token 登录成功（{row.prefix or row.name}）",
        ip=ip,
    )
    user.last_login_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    await session.commit()
    return TokenResponse(access_token=token, expires_in=settings.JWT_EXPIRE_MINUTES * 60)


@router.post("/send-login-code", summary="发送登录邮箱验证码（登录失败 3 次后使用）")
async def send_login_code(
    payload: SendLoginCodeRequest,
    session: AsyncSession = Depends(get_session),
):
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    email = email_code_service.normalize_email(payload.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    user = await user_service.get_by_email(session, email)
    if not user or user.status != 1:
        raise HTTPException(status_code=400, detail="该邮箱未注册")
    username = (payload.username or "").strip()
    if username and username.lower() not in (user.username.lower(), email):
        raise HTTPException(status_code=400, detail="账号与邮箱不匹配")
    try:
        code, row = await email_code_service.issue_code(session, email, "login")
    except email_code_service.CodeTooFrequent as e:
        raise HTTPException(status_code=429, detail=str(e))
    try:
        await mail_service.send_login_code(cfg, email, code)
    except Exception as e:
        log.warning("发送登录验证码邮件失败 email=%s error=%s", email, e)
        row.used = 1
        await session.commit()
        raise HTTPException(status_code=502, detail=f"验证码邮件发送失败：{e}")
    log.info("登录验证码已发送 email=%s", email)
    return {
        "message": "登录验证码已发送，请查收邮箱",
        "expires_in": email_code_service.CODE_TTL_MINUTES * 60,
    }


@router.post("/login-by-code", response_model=EmailLoginResponse, summary="邮箱验证码登录")
async def login_by_code(
    payload: LoginByCodeRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    email = email_code_service.normalize_email(payload.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    user = await user_service.get_by_email(session, email)
    if not user or user.status != 1:
        raise HTTPException(status_code=400, detail="该邮箱未注册或账号已被禁用")
    if not await email_code_service.verify_code(session, email, payload.code or "", "login"):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    ip = client_ip(request)
    username = (payload.username or "").strip()
    if username:
        ratelimit.record_success(ip, username)
    ratelimit.record_success(ip, user.username)
    ratelimit.clear_user(user.username)
    if user.email:
        ratelimit.clear_user(user.email)
    token = create_access_token(str(user.id), settings.JWT_EXPIRE_MINUTES)
    ticket = _issue_pw_ticket(user.id)
    user.last_login_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    await session.commit()
    log.info("邮箱验证码登录成功 user_id=%s username=%s ip=%s", user.id, user.username, ip)
    return EmailLoginResponse(
        access_token=token,
        expires_in=settings.JWT_EXPIRE_MINUTES * 60,
        suggest_change_password=True,
        password_change_ticket=ticket,
    )


@router.post("/change-password-by-ticket", summary="邮箱验证码登录后免原密码修改密码")
async def change_password_by_ticket(
    payload: ChangePasswordByTicketRequest,
    session: AsyncSession = Depends(get_session),
):
    new_password = payload.new_password or ""
    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于 6 位")
    if len(new_password) > 128:
        raise HTTPException(status_code=400, detail="密码长度不能超过 128 个字符")
    user_id = _consume_pw_ticket(payload.ticket or "")
    if user_id is None:
        raise HTTPException(status_code=400, detail="修改密码凭证无效或已过期，请重新登录")
    user = await session.get(User, user_id)
    if not user or user.status != 1:
        raise HTTPException(status_code=400, detail="用户不存在或已被禁用")
    user.password_hash = hash_password(new_password)
    await session.commit()
    log.info("用户通过邮箱登录凭证修改密码 user_id=%s username=%s", user.id, user.username)
    return {"message": "密码修改成功"}


@router.post("/send-reset-code", summary="发送找回密码邮箱验证码")
async def send_reset_code(
    payload: SendResetCodeRequest,
    session: AsyncSession = Depends(get_session),
):
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    email = email_code_service.normalize_email(payload.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    user = await user_service.get_by_email(session, email)
    if not user or user.status != 1:
        raise HTTPException(status_code=400, detail="该邮箱未注册")
    try:
        code, row = await email_code_service.issue_code(session, email, "reset")
    except email_code_service.CodeTooFrequent as e:
        raise HTTPException(status_code=429, detail=str(e))
    try:
        await mail_service.send_password_reset_code(cfg, email, code)
    except Exception as e:
        log.warning("发送重置密码邮件失败 email=%s error=%s", email, e)
        row.used = 1
        await session.commit()
        raise HTTPException(status_code=502, detail=f"验证码邮件发送失败：{e}")
    log.info("重置密码验证码已发送 email=%s", email)
    return {
        "message": "验证码已发送，请查收邮箱",
        "expires_in": email_code_service.CODE_TTL_MINUTES * 60,
    }


@router.post("/reset-password", summary="邮箱验证码找回密码")
async def reset_password(
    payload: ResetPasswordRequest,
    session: AsyncSession = Depends(get_session),
):
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    new_password = payload.new_password or ""
    if len(new_password) < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于 6 位")
    if len(new_password) > 128:
        raise HTTPException(status_code=400, detail="密码长度不能超过 128 个字符")
    email = email_code_service.normalize_email(payload.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    user = await user_service.get_by_email(session, email)
    if not user or user.status != 1:
        raise HTTPException(status_code=400, detail="该邮箱未注册")
    if not await email_code_service.verify_code(session, email, payload.code or "", "reset"):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    user.password_hash = hash_password(new_password)
    await session.commit()
    ratelimit.clear_user(user.username)
    if user.email:
        ratelimit.clear_user(user.email)
    log.info("用户通过邮箱验证码重置密码 user_id=%s username=%s", user.id, user.username)
    return {"message": "密码已重置，请使用新密码登录"}


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.post("/send-code", summary="发送注册邮箱验证码")
async def send_code(
    payload: SendCodeRequest,
    session: AsyncSession = Depends(get_session),
):
    """发送注册邮箱验证码：仅当管理员启用并配置好 SMTP 邮件服务后可用。"""
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    email = email_code_service.normalize_email(payload.email)
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    if await user_service.get_by_email(session, email):
        raise HTTPException(status_code=400, detail="该邮箱已被注册")
    try:
        code, row = await email_code_service.issue_code(session, email, "register")
    except email_code_service.CodeTooFrequent as e:
        raise HTTPException(status_code=429, detail=str(e))
    try:
        await mail_service.send_verification_code(cfg, email, code)
    except Exception as e:
        log.warning("发送注册验证码邮件失败 email=%s error=%s", email, e)
        # 发送失败则作废验证码，避免占用重发间隔
        row.used = 1
        await session.commit()
        raise HTTPException(status_code=502, detail=f"验证码邮件发送失败：{e}")
    log.info("注册验证码已发送 email=%s", email)
    return {
        "message": "验证码已发送，请查收邮箱",
        "expires_in": email_code_service.CODE_TTL_MINUTES * 60,
    }


@router.post("/register", response_model=UserOut, summary="个人用户自助注册")
async def register(
    payload: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """公开注册入口：仅创建普通用户（role=user），管理员仍由初始化配置产生。

    启用邮箱验证后为邮箱注册：邮箱 + 验证码必填，用户名可省略（默认取邮箱，登录可直接用邮箱）；
    未启用时保持原有用户名密码注册。
    防护：管理员可关闭自助注册；按 IP 限流；默认要求图形验证码防脚本批量刷号。
    """
    cfg = site_config.get_site_config()
    if not cfg.register_enabled:
        raise HTTPException(status_code=403, detail="本站已关闭自助注册，请联系管理员")
    ip = client_ip(request)
    if not ratelimit.consume_register(
        ip, settings.REGISTER_MAX_PER_IP, settings.REGISTER_WINDOW_SECONDS
    ):
        log.warning("注册被限流 ip=%s", ip)
        raise HTTPException(status_code=429, detail="注册过于频繁，请稍后再试")
    if settings.CAPTCHA_ENABLED:
        if not payload.captcha_id or not payload.captcha_code:
            raise HTTPException(status_code=400, detail="请输入图形验证码")
        if not captcha.verify_captcha(payload.captcha_id, payload.captcha_code):
            raise HTTPException(status_code=400, detail="图形验证码错误或已过期")

    if len(payload.password or "") < 6:
        raise HTTPException(status_code=400, detail="密码长度不能少于 6 位")
    if len(payload.password) > 128:
        raise HTTPException(status_code=400, detail="密码长度不能超过 128 个字符")
    email = email_code_service.normalize_email(payload.email)
    if email and not _EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    email_verify = site_config.email_verify_enabled()
    username = (payload.username or "").strip()
    if email_verify:
        if not email:
            raise HTTPException(status_code=400, detail="请输入邮箱")
        code = (payload.code or "").strip()
        if not code:
            raise HTTPException(status_code=400, detail="请输入邮箱验证码")
        if await user_service.get_by_email(session, email):
            raise HTTPException(status_code=400, detail="该邮箱已被注册")
        if not await email_code_service.verify_code(session, email, code, "register"):
            raise HTTPException(status_code=400, detail="验证码错误或已过期")
        if not username:
            # 用户名默认取邮箱；邮箱超过 64 字符时取前缀加随机后缀，登录仍可用邮箱
            local = (email.split("@", 1)[0] or "user")[:48]
            username = email if len(email) <= 64 else f"{local}_{secrets.token_hex(3)}"
            while await user_service.get_by_username(session, username):
                username = f"{local}_{secrets.token_hex(3)}"
        elif len(username) > 64:
            raise HTTPException(status_code=400, detail="用户名长度不能超过 64 个字符")
    else:
        if not username:
            raise HTTPException(status_code=400, detail="用户名不能为空")
        if len(username) > 64:
            raise HTTPException(status_code=400, detail="用户名长度不能超过 64 个字符")
        if email and await user_service.get_by_email(session, email):
            raise HTTPException(status_code=400, detail="该邮箱已被注册")
    if await user_service.get_by_username(session, username):
        raise HTTPException(status_code=400, detail="用户名已存在")
    user = await user_service.create_user(
        session,
        username,
        payload.password,
        nickname=(payload.nickname or "").strip() or None,
        role="user",
        email=email or None,
    )
    # 注册即赠送一对默认 S3 协议接入密钥，后续可在「S3 密钥」页自行新建多对
    try:
        from app.services import gateway_service

        await gateway_service.create_credential(
            session, user.id, user.username, name="默认密钥"
        )
    except Exception as e:
        log.warning("为注册用户初始化 S3 密钥失败 user_id=%s: %s", user.id, e)
    log.info("用户注册成功 user_id=%s username=%s", user.id, user.username)
    audit_service.record_async(
        user_id=user.id,
        username=user.username,
        action="auth.register",
        target=user.username,
        detail="自助注册",
        ip=ip,
    )
    return user


@router.get("/avatar/{user_id}", summary="获取用户头像（公开，用于展示上传人头像）")
async def get_avatar(user_id: int, session: AsyncSession = Depends(get_session)):
    user = await session.get(User, user_id)
    avatar = (user.avatar or "") if user else ""
    if not avatar.startswith("data:image/"):
        raise HTTPException(status_code=404, detail="头像不存在")
    header, _, b64 = avatar.partition(",")
    mime = header[5:].split(";")[0].strip() or "image/png"
    try:
        data = base64.b64decode(b64, validate=False)
    except Exception:
        raise HTTPException(status_code=404, detail="头像不存在")
    if not data:
        raise HTTPException(status_code=404, detail="头像不存在")
    return Response(
        content=data,
        media_type=mime,
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.get("/me", response_model=UserOut, summary="获取当前登录用户信息")
async def me(current: User = Depends(get_current_user)):
    return current


@router.put("/profile", response_model=UserOut, summary="修改用户信息（用户名、昵称、头像、简介）")
async def update_profile(
    payload: UpdateProfileRequest,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        updated = await user_service.update_profile(
            session, current,
            username=payload.username,
            nickname=payload.nickname,
            avatar=payload.avatar,
            bio=payload.bio,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    log.info("修改用户信息 user_id=%s username=%s operator=%s", updated.id, updated.username, current.username)
    return updated


@router.post("/email/send-code", summary="发送更换/绑定邮箱验证码")
async def send_email_change_code(
    payload: SendEmailBindCodeRequest,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """已绑定邮箱：不传 email 则向当前邮箱发送身份验证码；传新邮箱则向新邮箱发送确认码。
    未绑定邮箱：必须传新邮箱，向新邮箱发送绑定验证码。
    """
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    current_email = email_code_service.normalize_email(current.email)
    new_email = email_code_service.normalize_email(payload.email)
    if not new_email:
        if not current_email:
            raise HTTPException(status_code=400, detail="请输入新邮箱")
        target = current_email
        purpose = "email_old"
        sender = mail_service.send_email_change_old_code
    else:
        if not _EMAIL_RE.match(new_email):
            raise HTTPException(status_code=400, detail="邮箱格式不正确")
        if new_email == current_email:
            raise HTTPException(status_code=400, detail="新邮箱不能与当前邮箱相同")
        existing = await user_service.get_by_email(session, new_email)
        if existing and existing.id != current.id:
            raise HTTPException(status_code=400, detail="该邮箱已被其他账号绑定")
        target = new_email
        if current_email:
            purpose = "email_new"
            sender = mail_service.send_email_change_new_code
        else:
            purpose = "email_bind"
            sender = mail_service.send_email_bind_code
    try:
        code, row = await email_code_service.issue_code(session, target, purpose)
    except email_code_service.CodeTooFrequent as e:
        raise HTTPException(status_code=429, detail=str(e))
    try:
        await sender(cfg, target, code)
    except Exception as e:
        log.warning("发送邮箱验证码邮件失败 email=%s purpose=%s error=%s", target, purpose, e)
        # 发送失败则作废验证码，避免占用重发间隔
        row.used = 1
        await session.commit()
        raise HTTPException(status_code=502, detail=f"验证码邮件发送失败：{e}")
    log.info("邮箱验证码已发送 email=%s purpose=%s user_id=%s", target, purpose, current.id)
    return {
        "message": "验证码已发送，请查收邮箱",
        "expires_in": email_code_service.CODE_TTL_MINUTES * 60,
        "masked_email": _mask_email(target),
    }


@router.post("/email/verify-current", summary="验证当前绑定邮箱并签发换绑票据")
async def verify_current_email(
    payload: VerifyCurrentEmailRequest,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    current_email = email_code_service.normalize_email(current.email)
    if not current_email:
        raise HTTPException(status_code=400, detail="当前账号未绑定邮箱")
    if not await email_code_service.verify_code(session, current_email, payload.code or "", "email_old"):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    ticket = _issue_email_ticket(current.id, current_email)
    log.info("更换邮箱：当前邮箱验证通过 user_id=%s", current.id)
    return {"ticket": ticket, "expires_in": _EMAIL_TICKET_TTL_SECONDS}


@router.put("/email", response_model=UserOut, summary="更换/绑定邮箱")
async def change_email(
    payload: ChangeEmailRequest,
    request: Request,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    cfg = site_config.get_site_config()
    if not site_config.email_verify_enabled(cfg):
        raise HTTPException(status_code=400, detail="管理员尚未启用邮箱验证服务")
    new_email = email_code_service.normalize_email(payload.email)
    if not _EMAIL_RE.match(new_email):
        raise HTTPException(status_code=400, detail="邮箱格式不正确")
    current_email = email_code_service.normalize_email(current.email)
    if new_email == current_email:
        raise HTTPException(status_code=400, detail="新邮箱不能与当前邮箱相同")
    existing = await user_service.get_by_email(session, new_email)
    if existing and existing.id != current.id:
        raise HTTPException(status_code=400, detail="该邮箱已被其他账号绑定")
    if current_email:
        # 已绑定邮箱：必须先用旧邮箱验证码换取有效票据，才能换绑新邮箱
        if not _check_email_ticket(payload.ticket or "", current.id, current_email):
            raise HTTPException(status_code=400, detail="请先完成当前邮箱验证")
        purpose = "email_new"
    else:
        purpose = "email_bind"
    if not await email_code_service.verify_code(session, new_email, payload.code or "", purpose):
        raise HTTPException(status_code=400, detail="验证码错误或已过期")
    if current_email:
        _consume_email_ticket(payload.ticket or "")
    old_email = current.email
    current.email = new_email
    await session.commit()
    await session.refresh(current)
    audit_service.record_async(
        user_id=current.id,
        username=current.username,
        action="auth.email_change" if current_email else "auth.email_bind",
        target=new_email,
        detail=f"{old_email or '未绑定'} -> {new_email}",
        ip=client_ip(request),
    )
    log.info("用户更换邮箱成功 user_id=%s old=%s new=%s", current.id, old_email, new_email)
    return current


@router.put("/password", summary="修改密码")
async def change_password(
    payload: ChangePasswordRequest,
    current: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    try:
        await user_service.change_password(
            session, current, payload.old_password, payload.new_password,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    log.info("修改密码成功 user_id=%s username=%s", current.id, current.username)
    return {"code": 0, "message": "password changed"}
