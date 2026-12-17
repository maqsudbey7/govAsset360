import uuid

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from database import get_db
from dependencies import Principal, get_principal
from integrations.mailer import send_email
from models import AuthSession, Membership, Organization
from permissions.catalog import PERMISSIONS
from schemas.auth import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    MembershipOut,
    MeOut,
    ProfileIn,
    ResetPasswordIn,
    SessionOut,
    TokenOut,
)
from services import auth as service
from services.rate_limit import limiter
from utils import demo_logins, security
from utils.errors import forbidden, not_found, unauthorized

router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "govasset_refresh"
COOKIE_PATH = "/api/v1/auth"


def _limit(request: Request, action: str, per_minute: int) -> None:
    ip = request.client.host if request.client else "unknown"
    limiter.check(f"{action}:{ip}", per_minute)


def _csrf_guard(x_govasset_client: str | None = Header(default=None)) -> None:
    """Cookie-authenticated routes require a custom header, which cross-site pages cannot send."""
    if x_govasset_client != "web":
        raise forbidden("csrf", "Missing client header")


def _set_cookie(response: Response, raw: str) -> None:
    settings = get_settings()
    response.set_cookie(
        COOKIE,
        raw,
        max_age=settings.refresh_token_days * 86400,
        path=COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    _limit(request, "login", get_settings().rate_limit_login_per_minute)
    user, session, raw = service.login(db, demo_logins.resolve(body.email), body.password)
    _set_cookie(response, raw)
    return TokenOut(access_token=security.create_access_token(user.id, session.id))


@router.post("/refresh", response_model=TokenOut, dependencies=[Depends(_csrf_guard)])
def refresh(
    request: Request,
    response: Response,
    token: str | None = Cookie(default=None, alias=COOKIE),
    db: Session = Depends(get_db),
):
    _limit(request, "refresh", 120)
    if not token:
        raise unauthorized()
    user, session, raw = service.rotate(db, token)
    _set_cookie(response, raw)
    return TokenOut(access_token=security.create_access_token(user.id, session.id))


@router.post("/logout", status_code=204, dependencies=[Depends(_csrf_guard)])
def logout(
    response: Response,
    token: str | None = Cookie(default=None, alias=COOKIE),
    db: Session = Depends(get_db),
):
    if token:
        service.logout_by_refresh_token(db, token)
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


@router.post("/logout-all", status_code=204)
def logout_all(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    service.revoke_sessions(db, principal.user.id)
    db.commit()


def _me(db: Session, principal: Principal) -> MeOut:
    user = principal.user
    if user.is_platform_admin:
        memberships = [
            MembershipOut(
                organization_id=o.id,
                organization_name=o.name,
                is_demo=o.is_demo,
                role_code=None,
                role_name=None,
                permissions=list(PERMISSIONS),
            )
            for o in db.scalars(select(Organization).where(Organization.is_active).order_by(Organization.name))
        ]
    else:
        rows = db.execute(
            select(Membership, Organization)
            .join(Organization, Organization.id == Membership.organization_id)
            .where(Membership.user_id == user.id, Membership.is_active, Organization.is_active)
            .order_by(Organization.name)
        ).unique()
        memberships = [
            MembershipOut(
                organization_id=o.id,
                organization_name=o.name,
                is_demo=o.is_demo,
                role_code=m.role.code,
                role_name=m.role.name,
                permissions=sorted(m.role.permission_codes),
            )
            for m, o in rows
        ]
    return MeOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        locale=user.locale,
        is_platform_admin=user.is_platform_admin,
        must_change_password=user.must_change_password,
        memberships=memberships,
    )


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    return _me(db, principal)


@router.patch("/me", response_model=MeOut)
def update_me(
    body: ProfileIn, principal: Principal = Depends(get_principal), db: Session = Depends(get_db)
):
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(principal.user, key, value)
    db.commit()
    return _me(db, principal)


@router.post("/change-password", status_code=204)
def change_password(
    body: ChangePasswordIn,
    request: Request,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    _limit(request, "change-password", 10)
    service.change_password(
        db, principal.user, principal.session_id, body.current_password, body.new_password
    )


@router.post("/forgot-password", status_code=202)
def forgot_password(
    body: ForgotPasswordIn,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    _limit(request, "forgot", 5)
    result = service.request_password_reset(db, body.email)
    if result:
        email, link = result
        background.add_task(send_email, email, "GovAsset 360 password reset", link)
    return {"status": "accepted"}


@router.post("/reset-password", status_code=204)
def reset_password(body: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, "reset", 10)
    service.reset_password(db, body.token, body.new_password)


@router.get("/sessions", response_model=list[SessionOut])
def sessions(principal: Principal = Depends(get_principal), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AuthSession)
        .where(
            AuthSession.user_id == principal.user.id,
            AuthSession.revoked_at.is_(None),
            AuthSession.expires_at > security.now(),
        )
        .order_by(AuthSession.last_used_at.desc())
        .limit(100)
    )
    return [
        SessionOut.model_validate(s).model_copy(update={"current": s.id == principal.session_id})
        for s in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(
    session_id: uuid.UUID,
    principal: Principal = Depends(get_principal),
    db: Session = Depends(get_db),
):
    session = db.get(AuthSession, session_id)
    if session is None or session.user_id != principal.user.id:
        raise not_found()
    session.revoked_at = session.revoked_at or security.now()
    db.commit()
