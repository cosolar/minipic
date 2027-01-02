from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator


# 同 FileOut：雪花 ID 以字符串返回，避免 JS 精度丢失。
def _id_to_str(v):
    return str(v) if v is not None else None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    id: Annotated[str, BeforeValidator(_id_to_str)]
    username: str
    nickname: str | None = None
    email: str | None = None
    avatar: str | None = None
    bio: str | None = None
    role: str = "admin"
    status: int = 1
    quota_gb: int | None = None
    created_at: datetime | None = None
    last_login_at: datetime | None = None

    model_config = {"from_attributes": True}


class UpdateProfileRequest(BaseModel):
    username: str | None = None
    nickname: str | None = None
    # 头像：data:image/* base64；空字符串表示清除头像，None 表示不修改
    avatar: str | None = None
    bio: str | None = None


class RegisterRequest(BaseModel):
    username: str | None = None
    password: str
    nickname: str | None = None
    email: str | None = None
    code: str | None = None
    captcha_id: str | None = None
    captcha_code: str | None = None


class SendCodeRequest(BaseModel):
    email: str


class SendLoginCodeRequest(BaseModel):
    email: str
    username: str | None = None


class LoginByCodeRequest(BaseModel):
    email: str
    code: str
    username: str | None = None


class LoginByTokenRequest(BaseModel):
    # 开发者个人 API Token（mtr_ 开头），校验通过后签发登录 JWT
    token: str


class EmailLoginResponse(TokenResponse):
    # 邮箱验证码登录成功后返回一次性改密票据，允许免原密码修改密码
    suggest_change_password: bool = True
    password_change_ticket: str = ""


class ChangePasswordByTicketRequest(BaseModel):
    ticket: str
    new_password: str


class SendResetCodeRequest(BaseModel):
    email: str


class ResetPasswordRequest(BaseModel):
    email: str
    code: str
    new_password: str


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class SendEmailBindCodeRequest(BaseModel):
    # 留空表示发送到当前已绑定邮箱（更换邮箱第一步验证当前邮箱）；填写则发送到该新邮箱
    email: str | None = None


class VerifyCurrentEmailRequest(BaseModel):
    code: str


class ChangeEmailRequest(BaseModel):
    # 新邮箱与其验证码；已绑定邮箱的账号还需提供旧邮箱验证通过后的 ticket
    email: str
    code: str
    ticket: str | None = None
