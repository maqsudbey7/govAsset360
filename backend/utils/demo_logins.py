"""Short demo logins where the password equals the login.

Deliberately weak. Works only with DEMO_SIMPLE_LOGINS=true outside production, and only for the
fictional @demo.example.com accounts.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from config import get_settings
from models import User
from utils import security

ALIASES = {
    "admin": "admin",
    "platforma": "platform",
    "direktor": "director",
    "menejer": "assets",
    "inventar": "inventory",
    "dekan": "dean.engineering",
    "omborchi": "warehouse",
    "usta": "engineer",
    "buxgalter": "accountant",
    "auditor": "auditor",
    "mehmon": "viewer",
}


def enabled() -> bool:
    settings = get_settings()
    return settings.demo_simple_logins and settings.environment != "production"


def resolve(login: str) -> str:
    """Turns a short demo login into its account e-mail; anything else is returned unchanged."""
    local = ALIASES.get(login.strip().lower()) if enabled() else None
    return f"{local}@demo.example.com" if local else login


def apply(db: Session) -> None:
    """Sets each demo account's password to its short login."""
    if not enabled():
        return
    for login, local in ALIASES.items():
        user = db.scalar(select(User).where(User.email == f"{local}@demo.example.com"))
        if user:
            user.password_hash = security.hash_password(login)
            user.failed_login_count, user.locked_until, user.must_change_password = 0, None, False
    db.commit()
