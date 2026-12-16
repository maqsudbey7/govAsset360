"""Permission codes and the default role templates copied into each new organization.

Organizations may edit their copies (except Organization Administrator, which is locked so a
tenant cannot lock itself out). Each later phase adds its own codes here plus a data migration.
"""

PERMISSIONS: tuple[str, ...] = (
    "dashboard.read",
    "organization.read",
    "organization.update",
    "departments.read",
    "departments.manage",
    "branches.read",
    "branches.manage",
    "users.read",
    "users.manage",
    "roles.read",
    "roles.manage",
    "assets.read",
    "assets.manage",
    "assets.export",
    "assets.request",
    "assets.approve",
    "categories.manage",
    "locations.read",
    "locations.manage",
    "employees.read",
    "employees.manage",
)

ADMIN_ROLE = "org_admin"

_STRUCTURE_READ = ("dashboard.read", "organization.read", "departments.read", "branches.read")
_ASSET_READ = ("assets.read", "locations.read", "employees.read")
_BASE = (*_STRUCTURE_READ, *_ASSET_READ)

# code -> (default name, permissions). Platform Super Admin is a user flag, not a tenant role.
DEFAULT_ROLES: dict[str, tuple[str, tuple[str, ...]]] = {
    ADMIN_ROLE: ("Organization Administrator", PERMISSIONS),
    "director": ("Director", (*_BASE, "users.read", "roles.read", "assets.export", "assets.approve")),
    "asset_manager": (
        "Asset Manager",
        (
            *_BASE,
            "users.read",
            "assets.manage",
            "assets.export",
            "assets.request",
            "assets.approve",
            "categories.manage",
            "locations.manage",
            "employees.manage",
        ),
    ),
    "inventory_officer": ("Inventory Officer", (*_BASE, "assets.manage", "assets.export", "assets.request")),
    "department_manager": ("Department Manager", (*_BASE, "users.read", "assets.request")),
    "warehouse_manager": ("Warehouse Manager", (*_BASE, "assets.request")),
    "maintenance_engineer": ("Maintenance Engineer", (*_BASE, "assets.request")),
    "accountant": ("Accountant / Financial Viewer", (*_BASE, "assets.export")),
    "auditor": ("Auditor", (*_BASE, "users.read", "roles.read", "assets.export")),
    "read_only": ("Read Only User", _BASE),
}

DEFAULT_CATEGORIES: tuple[tuple[str, str], ...] = (
    ("LAND", "Yer va binolar"),
    ("ROOMS", "Xonalar va inshootlar"),
    ("FURN", "Mebel"),
    ("IT", "Kompyuter va IT uskunalari"),
    ("VEH", "Transport vositalari"),
    ("IND", "Sanoat uskunalari"),
    ("MED", "Tibbiy uskunalar"),
    ("ENG", "Elektr va mexanika tizimlari"),
    ("INFRA", "Infratuzilma uskunalari"),
    ("OTHER", "Boshqa mol-mulk"),
)
