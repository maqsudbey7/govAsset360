"""Operator commands.  python -m utils.cli create-platform-admin --email a@b.uz --name "Full Name"

The password comes from ADMIN_PASSWORD or an interactive prompt, never from the command line.
"""

import argparse
import getpass
import os
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from database import SessionLocal
from models import User
from schemas.common import NewPassword
from services import audit
from utils import demo_logins, security


def create_platform_admin(email: str, name: str) -> None:
    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
    try:
        TypeAdapter(NewPassword).validate_python(password)
    except ValidationError:
        sys.exit("Password needs at least 12 characters, with a letter and a digit.")
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email.lower())):
            sys.exit("A user with this email already exists.")
        user = User(
            email=email.lower(),
            full_name=name,
            password_hash=security.hash_password(password),
            is_platform_admin=True,
        )
        db.add(user)
        db.flush()
        audit.record(db, "platform_admin.created", "user", user.id)
        db.commit()
        demo_logins.apply(db)
    print("Platform administrator created.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-platform-admin")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    args = parser.parse_args()
    create_platform_admin(args.email, args.name)
