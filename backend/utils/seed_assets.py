"""Fictional locations, employees and assets for the demo organization. Deterministic."""

import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from dependencies import Tenant
from models import Asset, AssetCategory, Branch, Building, Department, Employee, Membership, Organization, Room, User
from permissions.catalog import PERMISSIONS
from services import assets

BUILDINGS = [
    ("B1", "Bosh bino", "MAIN"),
    ("B2", "Kutubxona binosi", "MAIN"),
    ("B3", "Muhandislik korpusi", "TECH"),
    ("B4", "Tibbiyot korpusi", "MED"),
    ("B5", "Markaziy ombor binosi", "MAIN"),
]
ROOM_NAMES = ["Kabinet", "Auditoriya", "Laboratoriya", "Server xonasi", "Qabulxona"]
FIRST = ["Aziz", "Dilnoza", "Jasur", "Malika", "Otabek", "Nodira", "Sardor", "Kamola", "Rustam", "Zarina"]
LAST = ["Namunaviy", "Sinovov", "Demoyev"]
# category, name, manufacturer, model, min price, max price (UZS)
ITEMS = [
    ("IT", "Noutbuk", "DemoTech", "Book 14", 7_000_000, 14_000_000),
    ("IT", "Kompyuter", "DemoTech", "Station 5", 6_000_000, 12_000_000),
    ("IT", "Printer", "PrintCo", "Laser 200", 2_000_000, 5_000_000),
    ("IT", "Proyektor", "Lumen", "P-30", 4_000_000, 9_000_000),
    ("FURN", "Ish stoli", "MebelDemo", "Classic", 800_000, 2_000_000),
    ("FURN", "Ofis kreslosi", "MebelDemo", "Comfort", 600_000, 1_500_000),
    ("VEH", "Xizmat avtomobili", "DemoMotors", "Sedan", 150_000_000, 260_000_000),
    ("MED", "Tonometr", "MedSample", "T-2", 300_000, 900_000),
    ("ENG", "Generator", "PowerDemo", "G-50", 40_000_000, 90_000_000),
    ("IND", "Dastgoh", "IndDemo", "CNC-1", 60_000_000, 120_000_000),
]


def seed_registry(db: Session, organization: Organization, count: int = 150) -> None:
    org = organization.id
    if db.scalar(select(Asset.id).where(Asset.organization_id == org).limit(1)):
        print("Demo assets already exist; nothing to do.")
        return
    rng = random.Random(360)

    def by_code(model):
        return {r.code: r for r in db.scalars(select(model).where(model.organization_id == org))}

    branches, departments, categories = by_code(Branch), by_code(Department), by_code(AssetCategory)

    rooms = []
    for code, name, branch in BUILDINGS:
        building = Building(organization_id=org, code=code, name=name, branch_id=branches[branch].id)
        db.add(building)
        db.flush()
        for floor in range(1, 4):
            for number in range(1, 5):
                room = Room(
                    organization_id=org,
                    building_id=building.id,
                    floor=floor,
                    code=f"{floor}{number:02d}",
                    name=rng.choice(ROOM_NAMES),
                )
                db.add(room)
                rooms.append(room)
    employees = []
    department_list = list(departments.values())
    for index in range(30):
        employee = Employee(
            organization_id=org,
            code=f"T-{index + 1:03d}",
            name=f"{FIRST[index % 10]} {LAST[index // 10]}",
            position=rng.choice(["Mutaxassis", "O‘qituvchi", "Laborant", "Muhandis"]),
            department_id=rng.choice(department_list).id,
        )
        db.add(employee)
        employees.append(employee)
    db.flush()

    def actor(local: str) -> Tenant:
        user = db.scalar(
            select(User)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.organization_id == org, User.email == f"{local}@demo.example.com")
        )
        return Tenant(organization, user, set(PERMISSIONS))

    clerk, director = actor("assets"), actor("director")

    def request(asset, kind, approve=True, **data):
        created = assets.create_request(db, clerk, asset.id, {"kind": kind, "reason": "Demo: xizmat ehtiyoji", **data})
        if approve:
            assets.decide(db, director, created.id, True, None)

    registered = []
    today = date.today()
    for index in range(count):
        category, name, maker, model, low, high = ITEMS[index % len(ITEMS)]
        acquired = today - timedelta(days=rng.randint(30, 1800))
        asset = assets.register(
            db,
            clerk,
            {
                "inventory_number": f"DSU-{index + 1:05d}",
                "name": f"{name} {maker} {model}",
                "category_id": categories[category].id,
                "manufacturer": maker,
                "model": model,
                "serial_number": f"SN-{rng.randrange(10**7, 10**8)}-{index}",
                "acquisition_date": acquired,
                "acquisition_value": Decimal(rng.randrange(low, high, 50_000)),
                "warranty_until": acquired + timedelta(days=rng.choice([365, 730, 1095])),
                "supplier": "Demo Ta’minot MChJ",
                "condition": rng.choices(["NEW", "GOOD", "FAIR", "POOR"], [2, 6, 3, 1])[0],
                "status": "IN_STORAGE",
                "department_id": rng.choice(department_list).id,
                "room_id": rng.choice(rooms).id,
            },
        )
        registered.append(asset)

    for index, asset in enumerate(registered):
        if index % 4:
            request(asset, "assign", employee_id=rng.choice(employees).id)
    for asset in registered[4:60:8]:
        request(asset, "status", status="UNDER_MAINTENANCE")
    request(registered[13], "status", status="DAMAGED")
    request(registered[21], "status", status="MISSING")
    other = departments["ENG"].id
    pending = [a for a in registered[30:] if a.department_id != other][:3]
    for asset in pending:
        request(asset, "transfer", approve=False, department_id=other)
    db.commit()
    print(f"Seeded {len(BUILDINGS)} buildings, {len(rooms)} rooms, {len(employees)} employees, {count} assets.")
