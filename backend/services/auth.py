import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from config import get_settings
from models import AuthSession, PasswordResetToken, RefreshToken, User
from services import audit
from utils import security
from utils.context import request_meta
from utils.errors import AppError, unauthorized


def _invalid_credentials() -> AppError:
    return unauthorized("invalid_credentials", "Invalid credentials or account temporarily locked")


def _issue_refresh_token(db: Session, session: AuthSession) -> str:
    raw = security.new_token()
    db.add(RefreshToken(session_id=session.id, token_hash=security.token_digest(raw)))
    return raw


def login(db: Session, email: str, password: str) -> tuple[User, AuthSession, str]:
    settings = get_settings()
    user = db.scalar(select(User).where(User.email == email.lower()).with_for_update())
    locked = bool(user and user.locked_until and user.locked_until > security.now())
    valid = security.verify_password(password, user.password_hash if user else None)

    if user is None or locked or not user.is_active or not valid:
        if user is not None and not locked and not valid:
            user.failed_login_count += 1
            if user.failed_login_count >= settings.login_max_attempts:
                user.locked_until = security.now() + timedelta(minutes=settings.lockout_minutes)
                user.failed_login_count = 0
                audit.record(db, "auth.account_locked", "user", user.id, actor_id=user.id)
        audit.record(db, "auth.login_failed", "user", user.id if user else None)
        db.commit()
        raise _invalid_credentials()

    user.failed_login_count = 0
    user.locked_until = None
    if security.needs_rehash(user.password_hash):
        user.password_hash = security.hash_password(password)

    meta = request_meta.get() or {}
    session = AuthSession(
        id=uuid.uuid4(),
        user_id=user.id,
        expires_at=security.now() + timedelta(days=settings.refresh_token_days),
        ip_address=meta.get("ip"),
        user_agent=meta.get("user_agent"),
    )
    db.add(session)
    db.flush()
    raw = _issue_refresh_token(db, session)
    audit.record(db, "auth.login", "session", session.id, actor_id=user.id)
    db.commit()
    return user, session, raw


def rotate(db: Session, raw_token: str) -> tuple[User, AuthSession, str]:
    token = db.scalar(
        select(RefreshToken)
        .where(RefreshToken.token_hash == security.token_digest(raw_token))
        .with_for_update()
    )
    if token is None:
        raise unauthorized()
    session = db.get_one(AuthSession, token.session_id, with_for_update=True)
    if token.used_at is not None:
        if session.revoked_at is None:
            session.revoked_at = security.now()
            audit.record(db, "auth.refresh_reuse_detected", "session", session.id, actor_id=session.user_id)
            db.commit()
        raise unauthorized()
    user = db.get_one(User, session.user_id)
    if session.revoked_at or session.expires_at <= security.now() or not user.is_active:
        raise unauthorized()
    token.used_at = security.now()
    session.last_used_at = security.now()
    raw = _issue_refresh_token(db, session)
    db.commit()
    return user, session, raw


def logout_by_refresh_token(db: Session, raw_token: str) -> None:
    token = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == security.token_digest(raw_token))
    )
    if token is None:
        return
    session = db.get_one(AuthSession, token.session_id)
    if session.revoked_at is None:
        session.revoked_at = security.now()
        audit.record(db, "auth.logout", "session", session.id, actor_id=session.user_id)
        db.commit()


def revoke_sessions(db: Session, user_id: uuid.UUID, *, keep: uuid.UUID | None = None) -> None:
    query = update(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
    if keep:
        query = query.where(AuthSession.id != keep)
    db.execute(query.values(revoked_at=security.now()))


def change_password(db: Session, user: User, session_id: uuid.UUID, current: str, new: str) -> None:
    if not security.verify_password(current, user.password_hash):
        raise AppError(400, "wrong_password", "Current password is incorrect")
    if current == new:
        raise AppError(400, "password_unchanged", "New password must differ from the current one")
    user.password_hash = security.hash_password(new)
    user.must_change_password = False
    revoke_sessions(db, user.id, keep=session_id)
    audit.record(db, "auth.password_changed", "user", user.id, actor_id=user.id)
    db.commit()


def request_password_reset(db: Session, email: str) -> tuple[str, str] | None:
    """Returns (email, link) for delivery, or None. The API response is identical either way."""
    user = db.scalar(select(User).where(User.email == email.lower(), User.is_active))
    if user is None:
        return None
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=security.now())
    )
    raw = security.new_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=security.token_digest(raw),
            expires_at=security.now() + timedelta(minutes=get_settings().password_reset_minutes),
        )
    )
    audit.record(db, "auth.password_reset_requested", "user", user.id)
    db.commit()
    # Token travels in the URL fragment, which browsers never send to servers or proxies.
    return user.email, f"{get_settings().frontend_url}/reset-password#token={raw}"


def reset_password(db: Session, raw_token: str, new_password: str) -> None:
    token = db.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.token_hash == security.token_digest(raw_token))
        .with_for_update()
    )
    if token is None or token.used_at or token.expires_at <= security.now():
        raise AppError(400, "invalid_reset_token", "Reset link is invalid or expired")
    user = db.get_one(User, token.user_id)
    user.password_hash = security.hash_password(new_password)
    user.must_change_password = False
    user.failed_login_count = 0
    user.locked_until = None
    token.used_at = security.now()
    revoke_sessions(db, user.id)
    audit.record(db, "auth.password_reset", "user", user.id, actor_id=user.id)
    db.commit()
