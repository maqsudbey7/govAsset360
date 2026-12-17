import uuid
from datetime import datetime
from typing import Literal

from pydantic import EmailStr, Field

from schemas.common import Input, Name, NewPassword, Output, Password

Locale = Literal["uz", "ru", "en"]


class LoginIn(Input):
    email: str = Field(min_length=1, max_length=254)  # e-mail, or a short demo login
    password: Password


class TokenOut(Output):
    access_token: str
    token_type: str = "bearer"


class MembershipOut(Output):
    organization_id: uuid.UUID
    organization_name: str
    is_demo: bool
    role_code: str | None
    role_name: str | None
    permissions: list[str]


class MeOut(Output):
    id: uuid.UUID
    email: str
    full_name: str
    locale: Locale
    is_platform_admin: bool
    must_change_password: bool
    memberships: list[MembershipOut]


class ProfileIn(Input):
    full_name: Name | None = None
    locale: Locale | None = None


class ChangePasswordIn(Input):
    current_password: Password
    new_password: NewPassword


class ForgotPasswordIn(Input):
    email: EmailStr


class ResetPasswordIn(Input):
    token: str = Field(min_length=20, max_length=200)
    new_password: NewPassword


class SessionOut(Output):
    id: uuid.UUID
    created_at: datetime
    last_used_at: datetime
    ip_address: str | None
    user_agent: str | None
    current: bool = False
