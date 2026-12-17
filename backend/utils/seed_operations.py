"""Fictional maintenance, inventory, warehouse, vehicle, contract and expense records."""

import random
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from dependencies import Tenant
from models import (
    Asset,
    AssetCategory,
    Building,
    Contract,
    DepreciationRule,
    Employee,
    Expense,
    FuelRecord,
    MaintenanceRequest,
    MaintenanceSchedule,
    Membership,
    Notification,
    Organization,
    Room,
    StockItem,
    User,
    Vehicle,
    Warehouse,
)
from permissions.catalog import PERMISSIONS
from services import inventory, maintenance, notifications

STOCK = [
    ("SP-001", "Printer kartriji", "IT ehtiyot qismlari", "dona", 10, 24),
    ("SP-002", "Printer barabani", "IT ehtiyot qismlari", "dona", 4, 6),
    ("SP-003", "Tezkor xotira 8 GB", "IT ehtiyot qismlari", "dona", 8, 15),
    ("SP-004", "SSD disk 512 GB", "IT ehtiyot qismlari", "dona", 5, 3),
    ("SP-005", "Klaviatura", "IT jihozlari", "dona", 10, 32),
    ("SP-006", "Sichqoncha", "IT jihozlari", "dona", 10, 41),
    ("SP-007", "Tarmoq kabeli", "Tarmoq", "metr", 200, 600),
    ("SP-008", "Konnektor RJ-45", "Tarmoq", "dona", 100, 340),
    ("SP-009", "LED chiroq", "Elektr", "dona", 30, 85),
    ("SP-010", "Avtomat o‘chirgich", "Elektr", "dona", 10, 7),
    ("SP-011", "Motor moyi", "Transport", "litr", 40, 120),
    ("SP-012", "Moy filtri", "Transport", "dona", 6, 14),
    ("SP-013", "Havo filtri", "Transport", "dona", 6, 9),
    ("SP-014", "Akkumulyator", "Transport", "dona", 2, 4),
    ("SP-015", "Konditsioner freoni", "Sovutish", "kg", 10, 18),
    ("SP-016", "Konditsioner filtri", "Sovutish", "dona", 15, 22),
    ("SP-017", "Eshik qulfi", "Umumiy", "dona", 5, 11),
    ("SP-018", "Stul g‘ildiragi", "Mebel", "dona", 20, 48),
    ("SP-019", "Proyektor lampasi", "IT ehtiyot qismlari", "dona", 3, 2),
    ("SP-020", "Generator yoqilg‘i filtri", "Elektr", "dona", 4, 8),
]


def seed_operations(db: Session, organization: Organization) -> None:
    org = organization.id
    if db.scalar(select(Warehouse.id).where(Warehouse.organization_id == org).limit(1)):
        return
    rng = random.Random(720)
    today = date.today()

    def actor(local: str) -> Tenant:
        user = db.scalar(select(User).join(Membership, Membership.user_id == User.id).where(
            Membership.organization_id == org, User.email == f"{local}@demo.example.com"))
        return Tenant(organization, user, set(PERMISSIONS))

    engineer, director, storekeeper, officer, manager = (
        actor(n) for n in ("engineer", "director", "warehouse", "inventory", "assets"))

    building = db.scalar(select(Building).where(Building.organization_id == org, Building.code == "B5"))
    stores = [Warehouse(organization_id=org, code=c, name=n, building_id=building.id)
              for c, n in (("WH-1", "Markaziy ombor"), ("WH-2", "IT ombori"))]
    items = [StockItem(organization_id=org, code=c, name=n, group_name=g, unit=u, min_level=Decimal(low),
                       supplier="Demo Ta’minot MChJ") for c, n, g, u, low, _ in STOCK]
    db.add_all([*stores, *items])
    db.flush()
    for item, row in zip(items, STOCK, strict=True):
        maintenance.stock_move(db, storekeeper, {
            "kind": "RECEIPT", "item_id": item.id, "warehouse_id": stores[0].id, "quantity": Decimal(row[5]),
            "unit_cost": Decimal(rng.randrange(20, 400) * 1000), "note": "Boshlang‘ich qoldiq"}, commit=False)

    assets = db.scalars(select(Asset).where(Asset.organization_id == org, Asset.archived_at.is_(None))
                        .order_by(Asset.inventory_number)).all()
    printers = [a for a in assets if a.name.startswith("Printer")]
    titles = ["Qog‘oz tiqilib qolyapti", "Yoqilmayapti", "Ekran xiralashgan", "Shovqin chiqaryapti",
              "Sovutmayapti", "Profilaktika kerak", "Batareya tez tugayapti", "Qulfi singan"]
    path = ["APPROVED", "ASSIGNED", "IN_PROGRESS", "COMPLETED", "VERIFIED"]
    used: set = set()
    for index in range(50):
        asset = printers[0] if index < 3 else rng.choice([a for a in assets if a.id not in used])
        used.add(asset.id)
        if asset.status in ("DISPOSED", "MISSING"):
            continue
        work = maintenance.report(db, engineer, {
            "asset_id": asset.id, "title": titles[index % len(titles)],
            "priority": rng.choice(["LOW", "MEDIUM", "MEDIUM", "HIGH", "URGENT"]),
            "deadline": today + timedelta(days=rng.randint(-5, 20))}, commit=False)
        depth = [0, 1, 2, 3, 4, 5, 5, 5, 5, 5][index % 10]
        for status in path[:depth]:
            data = {"assignee_id": engineer.user.id}
            if status == "COMPLETED":
                data.update(labor_cost=Decimal(rng.randrange(50, 400) * 1000), completion_note="Ta’mirlandi")
                if index < 3:
                    maintenance.stock_move(db, storekeeper, {
                        "kind": "ISSUE", "item_id": items[1].id, "warehouse_id": stores[0].id,
                        "quantity": Decimal(1), "unit_cost": Decimal(250_000), "maintenance_id": work.id},
                        commit=False)
            maintenance.move(db, director if status == "VERIFIED" else engineer, work.id, status, data, commit=False)

    for title, name, days, offset in (
        ("Generatorni ko‘rikdan o‘tkazish", "Generator", 90, 3), ("Printerga profilaktika", "Printer", 180, 25),
        ("Avtomobilga texnik xizmat", "Xizmat avtomobili", 180, 6), ("Tibbiy asbobni tekshirish", "Tonometr", 365, 40),
        ("Proyektorni tozalash", "Proyektor", 120, -2),
    ):
        asset = next(a for a in assets if a.name.startswith(name))
        db.add(MaintenanceSchedule(organization_id=org, asset_id=asset.id, title=title, interval_days=days,
                                   next_due=today + timedelta(days=offset)))

    drivers = db.scalars(select(Employee).where(Employee.organization_id == org).order_by(Employee.code)).all()
    for index, asset in enumerate([a for a in assets if a.name.startswith("Xizmat avtomobili")][:12]):
        vehicle = Vehicle(organization_id=org, asset_id=asset.id, plate=f"DEMO {index + 1:03d}",
                          vehicle_type="Sedan", driver_id=drivers[index].id, mileage=rng.randint(5_000, 90_000),
                          insurance_until=today + timedelta(days=rng.randint(10, 300)),
                          inspection_until=today + timedelta(days=rng.randint(10, 300)))
        db.add(vehicle)
        db.flush()
        for month in range(3):
            litres = Decimal(rng.randint(30, 60))
            db.add(FuelRecord(organization_id=org, vehicle_id=vehicle.id, on_date=today - timedelta(days=30 * month + 3),
                              litres=litres, cost=litres * 12_000, mileage=vehicle.mileage - month * 900))

    for index, (kind, provider, start, end, amount, status) in enumerate((
        ("Texnik xizmat", "Demo Servis MChJ", -200, 20, 48_000_000, "APPROVED"),
        ("Internet xizmati", "Demo Telekom", -100, 265, 36_000_000, "APPROVED"),
        ("Lift xizmati", "Demo Lift", -30, 335, 24_000_000, "APPROVED"),
        ("Sug‘urta", "Demo Sug‘urta", 0, 365, 60_000_000, "DRAFT"),
    )):
        contract = Contract(organization_id=org, number=f"SH-{today.year}-{index + 1:03d}", contract_type=kind,
                            provider=provider, start_date=today + timedelta(days=start),
                            end_date=today + timedelta(days=end), amount=Decimal(amount), status=status,
                            scope="Demo shartnoma", created_by=manager.user.id,
                            approved_by=director.user.id if status == "APPROVED" else None)
        db.add(contract)
        db.flush()
        if status == "APPROVED":
            db.add(Expense(organization_id=org, contract_id=contract.id, kind="SERVICE",
                           amount=Decimal(amount) / 12, on_date=today - timedelta(days=15),
                           description=f"{kind}: oylik to‘lov"))

    categories = {c.code: c.id for c in db.scalars(select(AssetCategory).where(AssetCategory.organization_id == org))}
    for code, months, residual in (("IT", 60, 10), ("FURN", 120, 5), ("VEH", 120, 15), ("ENG", 180, 10)):
        db.add(DepreciationRule(organization_id=org, category_id=categories[code], method="STRAIGHT_LINE",
                                useful_life_months=months, residual_percent=Decimal(residual)))
    db.commit()

    # One finished and one running inventory, showing matches and discrepancies.
    library = db.scalar(select(Building).where(Building.organization_id == org, Building.code == "B2"))
    main = db.scalar(select(Building).where(Building.organization_id == org, Building.code == "B1"))
    rooms = db.scalars(select(Room).where(Room.organization_id == org)).all()
    for name, scope, finish, share in (("Kutubxona binosi: yillik inventarizatsiya", library, True, 1.0),
                                       ("Bosh bino: choraklik tekshiruv", main, False, 0.4)):
        session = inventory.create_session(db, manager, {
            "name": name, "building_id": scope.id, "department_id": None, "assigned_to": officer.user.id,
            "due_date": today + timedelta(days=14)})
        in_scope = [a for a in assets if a.room_id in {r.id for r in rooms if r.building_id == scope.id}]
        for index, asset in enumerate(in_scope[: int(len(in_scope) * share)]):
            data = {"code": asset.inventory_number}
            if finish and index == 2:
                data["missing"] = True
            elif finish and index in (4, 9):
                data["actual_room_id"] = rng.choice([r.id for r in rooms if r.id != asset.room_id])
            inventory.scan(db, officer, session.id, data)
        if finish:
            inventory.submit(db, officer, session.id)
            inventory.approve(db, director, session.id)
    notifications.refresh_reminders(db, org)
    db.execute(update(Notification).where(
        Notification.organization_id == org,
        Notification.kind.in_(("fault_reported", "work_completed", "work_assigned", "approval_needed",
                               "request_approved", "asset_missing"))).values(read_at=func.now()))
    db.commit()
    total = db.query(MaintenanceRequest).filter(MaintenanceRequest.organization_id == org).count()
    print(f"Seeded operations: {total} maintenance requests, {len(STOCK)} stock items.")
