"""Management estimate of carrying value. Not an accounting calculation.

Base: the latest revaluation, else the acquisition value. Start date: that record's date.
STRAIGHT_LINE: residual = base * residual%; value falls evenly over useful_life_months.
DECLINING: value = base * (1 - annual_rate%) ** (months / 12), never below the residual.
Without a rule for the asset's category, no depreciation is applied.
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Asset, DepreciationRule, Valuation
from repositories import tenant as repo


def months_between(start: date, end: date) -> int:
    return max(0, (end.year - start.year) * 12 + end.month - start.month - (end.day < start.day))


def compute(base: Decimal, months: int, method: str, life: int, residual_percent: Decimal,
            rate_percent: Decimal | None) -> Decimal:
    residual = base * residual_percent / 100
    if method == "STRAIGHT_LINE":
        value = base - (base - residual) * Decimal(min(months, life)) / Decimal(life)
    else:
        factor = float(1 - (rate_percent or 0) / 100) ** (months / 12)
        value = max(residual, base * Decimal(str(factor)))
    return value.quantize(Decimal("0.01"), ROUND_HALF_UP)


def estimate(db: Session, organization_id, asset: Asset, today: date | None = None) -> dict:
    today = today or date.today()
    latest = db.scalar(
        repo.scoped(Valuation, organization_id).where(Valuation.asset_id == asset.id)
        .order_by(Valuation.on_date.desc(), Valuation.created_at.desc()).limit(1)
    )
    base = latest.value if latest else asset.acquisition_value
    since = latest.on_date if latest else asset.acquisition_date
    rule = db.scalar(select(DepreciationRule).where(DepreciationRule.category_id == asset.category_id,
                                                    DepreciationRule.organization_id == organization_id))
    result = {"currency": asset.currency, "base_value": base, "current_value": base, "method": None}
    if base is not None and since and rule:
        result["method"] = rule.method
        result["current_value"] = compute(base, months_between(since, today), rule.method,
                                          rule.useful_life_months, rule.residual_percent, rule.annual_rate_percent)
    return result
