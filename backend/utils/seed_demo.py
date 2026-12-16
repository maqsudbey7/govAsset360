"""Creates the fictional "Demo State University" tenant.  python -m utils.seed_demo

Synthetic data only. Refuses to run in production. Accounts use DEMO_PASSWORD from the
environment. Adds structure, users, locations, employees and sample assets.
"""

import os
import sys

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select

from config import get_settings
from database import SessionLocal
from models import Branch, Department, Membership, Organization, Role, User
from schemas.common import NewPassword
from services import organizations
from utils.seed_assets import seed_registry
from utils import security

SLUG = "demo-state-university"

BRANCHES = [("MAIN", "Main Campus"), ("TECH", "Technology Campus"), ("MED", "Medical Campus")]

# code, name, branch, parent
DEPARTMENTS = [
    ("ADM", "Administration", "MAIN", None),
    ("FIN", "Finance Office", "MAIN", "ADM"),
    ("AHO", "Facilities and Maintenance", "MAIN", "ADM"),
    ("WH", "Central Warehouse", "MAIN", "AHO"),
    ("IT", "IT Services", "TECH", None),
    ("ENG", "Faculty of Engineering", "TECH", None),
    ("MEDF", "Faculty of Medicine", "MED", None),
    ("LIB", "University Library", "MAIN", None),
]

# role, email local part, name, department
USERS = [
    ("org_admin", "admin", "Demo Administrator", "IT"),
    ("director", "director", "Demo Director", "ADM"),
    ("asset_manager", "assets", "Demo Asset Manager", "AHO"),
    ("inventory_officer", "inventory", "Demo Inventory Officer", "AHO"),
    ("department_manager", "dean.engineering", "Demo Dean of Engineering", "ENG"),
    ("warehouse_manager", "warehouse", "Demo Warehouse Manager", "WH"),
    ("maintenance_engineer", "engineer", "Demo Maintenance Engineer", "AHO"),
    ("accountant", "accountant", "Demo Accountant", "FIN"),
    ("auditor", "auditor", "Demo Auditor", "ADM"),
    ("read_only", "viewer", "Demo Viewer", "LIB"),
]


def seed() -> None:
    if get_settings().environment == "production":
        sys.exit("Demo data cannot be seeded in a production environment.")
    password = os.environ.get("DEMO_PASSWORD", "")
    try:
        TypeAdapter(NewPassword).validate_python(password)
    except ValidationError:
        sys.exit("Set DEMO_PASSWORD (12+ characters, with a letter and a digit).")

    with SessionLocal() as db:
        if existing := db.scalar(select(Organization).where(Organization.slug == SLUG)):
            seed_registry(db, existing)
            return
        organization = organizations.create_organization(
            db,
            None,
            {
                "name": "Demo State University",
                "slug": SLUG,
                "org_type": "university",
                "settings": {"default_currency": "UZS", "default_locale": "uz", "timezone": "Asia/Tashkent"},
                "is_demo": True,
            },
        )
        branches = {c: Branch(organization_id=organization.id, code=c, name=n) for c, n in BRANCHES}
        db.add_all(branches.values())
        db.flush()

        departments: dict[str, Department] = {}
        for code, name, branch, parent in DEPARTMENTS:
            departments[code] = Department(
                organization_id=organization.id,
                code=code,
                name=name,
                branch_id=branches[branch].id,
                parent_id=departments[parent].id if parent else None,
            )
            db.add(departments[code])
            db.flush()

        roles = {r.code: r for r in db.scalars(select(Role).where(Role.organization_id == organization.id))}
        password_hash = security.hash_password(password)
        for role, local, name, department in USERS:
            user = User(email=f"{local}@demo.example.com", full_name=name, password_hash=password_hash)
            db.add(user)
            db.flush()
            db.add(
                Membership(
                    organization_id=organization.id,
                    user_id=user.id,
                    role_id=roles[role].id,
                    department_id=departments[department].id,
                )
            )
        db.commit()
        seed_registry(db, organization)
    print(f"Seeded Demo State University: {len(BRANCHES)} branches, {len(DEPARTMENTS)} departments, {len(USERS)} users.")


if __name__ == "__main__":
    seed()
