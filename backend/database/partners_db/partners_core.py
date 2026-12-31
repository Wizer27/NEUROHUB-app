import re
from datetime import datetime,timedelta,timezone
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from backend.api.config import async_engine,PARTNER_DISCOUNT,PARTNER_SHARE_MONTH,PARTNER_SHARE_YEAR,PARTNER_HOLD_DAYS
from backend.database.partners_db.partners_models import metadata_obj,partners_table,partner_sales_table
from backend.database.payments_db.payments_models import yk_payments_table

CODE_RE = re.compile(r"[A-Z0-9]{3,20}")


async def migrate_partners_tables():
    async with async_engine.begin() as conn:
        await conn.run_sync(metadata_obj.create_all)


def normalize_code(code:str | None) -> str | None:
    """The code as it's stored, or None if it can't be a promo code."""
    code = (code or "").strip().upper()
    return code if CODE_RE.fullmatch(code) else None


def percent_of(rubles:int, percent:int) -> int:
    """Whole rubles, halves up (the site rounds the same way)."""
    return (rubles * percent + 50) // 100


def discounted(price:int, discount:int) -> int:
    return percent_of(price, 100 - discount)


async def _one(statement) -> dict | None:
    async with AsyncSession(async_engine) as conn:
        row = (await conn.execute(statement)).mappings().first()
        return dict(row) if row else None


# ---- partners ----

async def create_partner(code:str, email:str) -> bool:
    """False if the code or the email is already taken."""
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            res = await conn.execute(insert(partners_table).values(
                code = code, email = email.strip().lower(), discount = PARTNER_DISCOUNT,
                share_month = PARTNER_SHARE_MONTH, share_year = PARTNER_SHARE_YEAR,
                active = True, created_at = datetime.now(timezone.utc)
            ).on_conflict_do_nothing())
            return res.rowcount > 0


async def get_partner(code:str | None, active_only:bool = False) -> dict | None:
    code = normalize_code(code)
    if not code:
        return None
    partner = await _one(select(partners_table).where(partners_table.c.code == code))
    return None if partner and active_only and not partner["active"] else partner


async def get_partner_by_email(email:str | None) -> dict | None:
    return await _one(select(partners_table).where(partners_table.c.email == email.strip().lower())) if email else None


async def list_partners() -> list:
    async with AsyncSession(async_engine) as conn:
        res = await conn.execute(select(partners_table).order_by(partners_table.c.created_at.desc()))
        return [dict(row) for row in res.mappings().all()]


async def set_partner_active(code:str, active:bool):
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            await conn.execute(partners_table.update().where(partners_table.c.code == code).values(active = active))


# ---- sales ----

async def had_plan_payment(user_id:str) -> bool:
    """The discount is for the first plan payment only (packs don't count)."""
    return await _one(select(yk_payments_table.c.payment_id).where(
        yk_payments_table.c.user_id == user_id,
        yk_payments_table.c.kind.in_(("initial", "renewal")),
        yk_payments_table.c.status == "succeeded"
    ).limit(1)) is not None


async def record_sale(payment_id:str, code:str, user_id:str, plan:str, months:int, amount:int) -> bool:
    """Saves the partner's share. Safe to repeat: one row per payment and per buyer."""
    partner = await get_partner(code)
    if not partner:
        return False
    share = partner["share_year"] if months == 12 else partner["share_month"]
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            res = await conn.execute(insert(partner_sales_table).values(
                payment_id = payment_id, code = partner["code"], user_id = user_id, plan = plan, months = months,
                amount = amount, commission = percent_of(amount, share), refunded = False,
                created_at = datetime.now(timezone.utc)
            ).on_conflict_do_nothing())
            return res.rowcount > 0


async def get_sales(code:str | None = None) -> list:
    """Newest first; without a code: everyone's."""
    statement = select(partner_sales_table).order_by(partner_sales_table.c.created_at.desc())
    if code:
        statement = statement.where(partner_sales_table.c.code == code)
    async with AsyncSession(async_engine) as conn:
        return [dict(row) for row in (await conn.execute(statement)).mappings().all()]


def sale_status(sale:dict, now:datetime | None = None) -> str:
    """refunded | paid | hold (the buyer can still ask for a refund) | due"""
    if sale["paid_out_at"]:
        return "paid"
    if sale["refunded"]:
        return "refunded"
    now = now or datetime.now(timezone.utc)
    return "hold" if sale["created_at"] > now - timedelta(days = PARTNER_HOLD_DAYS) else "due"


def totals(sales:list) -> dict:
    """{"count": sales that weren't refunded, "hold", "due", "paid": rubles for the partner}"""
    result = {"count": 0, "hold": 0, "due": 0, "paid": 0}
    now = datetime.now(timezone.utc)
    for sale in sales:
        state = sale_status(sale, now)
        if state != "refunded":
            result["count"] += 1
            result[state] += sale["commission"]
    return result


async def mark_refunded(payment_id:str):
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            await conn.execute(partner_sales_table.update().where(
                partner_sales_table.c.payment_id == payment_id, partner_sales_table.c.paid_out_at.is_(None)
            ).values(refunded = True))


async def mark_paid_out(code:str, expected:int) -> bool:
    """Marks everything due as paid, only if it still adds up to the sum the owner confirmed."""
    async with AsyncSession(async_engine) as conn:
        async with conn.begin():
            rows = (await conn.execute(select(partner_sales_table).where(
                partner_sales_table.c.code == code, partner_sales_table.c.paid_out_at.is_(None)
            ).with_for_update())).mappings().all()
            due = [row for row in rows if sale_status(row) == "due"]
            if not due or sum(row["commission"] for row in due) != expected:
                return False
            await conn.execute(partner_sales_table.update().where(
                partner_sales_table.c.payment_id.in_([row["payment_id"] for row in due])
            ).values(paid_out_at = datetime.now(timezone.utc)))
            return True
