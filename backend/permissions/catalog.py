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
    "inventory.read",
    "inventory.manage",
    "inventory.scan",
    "inventory.approve",
    "maintenance.read",
    "maintenance.report",
    "maintenance.manage",
    "maintenance.verify",
    "warehouse.read",
    "warehouse.manage",
    "vehicles.read",
    "vehicles.manage",
    "contracts.read",
    "contracts.manage",
    "contracts.approve",
    "expenses.read",
    "expenses.manage",
    "valuation.read",
    "valuation.manage",
    "reports.read",
    "audit.read",
    "demo.reset",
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

# Permissions added for operations modules, per built-in role.
_OPERATIONS = {
    "director": "inventory.read maintenance.read maintenance.report inventory.approve maintenance.verify warehouse.read vehicles.read contracts.read contracts.approve expenses.read valuation.read reports.read audit.read",
    "asset_manager": "inventory.read maintenance.read maintenance.report inventory.manage inventory.scan inventory.approve maintenance.manage maintenance.verify warehouse.read vehicles.read vehicles.manage contracts.read contracts.manage expenses.read expenses.manage valuation.read reports.read",
    "inventory_officer": "inventory.read maintenance.read maintenance.report inventory.manage inventory.scan reports.read",
    "department_manager": "inventory.read maintenance.read maintenance.report inventory.scan",
    "warehouse_manager": "inventory.read maintenance.read maintenance.report warehouse.read warehouse.manage reports.read",
    "maintenance_engineer": "inventory.read maintenance.read maintenance.report maintenance.manage warehouse.read vehicles.read",
    "accountant": "maintenance.read warehouse.read vehicles.read contracts.read expenses.read expenses.manage valuation.read valuation.manage reports.read",
    "auditor": "inventory.read maintenance.read warehouse.read vehicles.read contracts.read expenses.read valuation.read reports.read audit.read",
    "read_only": "inventory.read maintenance.read",
}
DEFAULT_ROLES = {
    code: (name, permissions if code == ADMIN_ROLE else (*permissions, *_OPERATIONS[code].split()))
    for code, (name, permissions) in DEFAULT_ROLES.items()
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
