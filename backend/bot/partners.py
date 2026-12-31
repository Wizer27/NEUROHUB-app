"""Partner programme for the bot: codes, the free Premium for bloggers and payouts."""
import os
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.api import yookassa_client
from backend.api.config import PARTNER_GIFT_PLAN, SUBSCRIPTIONS, async_engine
from backend.database.main_database.main_core import subscribe
from backend.database.main_database.main_models import main_table
from backend.database.partners_db.partners_core import (
    create_partner, get_partner, get_sales, list_partners, mark_paid_out, mark_refunded, normalize_code,
    sale_status, set_partner_active, totals,
)
from backend.database.payments_db.payments_core import upsert_subscription

SITE_URL = os.getenv("SITE_URL", "https://web.nexi.center")
GIFT_DAYS = 30


async def overview() -> list:
    """[(partner, totals)], the biggest payouts first."""
    by_code = {}
    for sale in await get_sales():
        by_code.setdefault(sale["code"], []).append(sale)
    rows = [(p, totals(by_code.get(p["code"], []))) for p in await list_partners()]
    return sorted(rows, key = lambda row: (-row[1]["due"], -row[1]["count"]))


async def create(text:str) -> tuple:
    """(error, code) from "email CODE"."""
    parts = text.split()
    if len(parts) != 2 or "@" not in parts[0]:
        return "Нужны почта и код через пробел", None
    code = normalize_code(parts[1])
    if not code:
        return "Код: только латинские буквы и цифры, от 3 до 20", None
    if not await create_partner(code, parts[0]):
        return "Такой код или почта уже есть", None
    return None, code


async def _accounts(email:str) -> list:
    async with AsyncSession(async_engine) as conn:
        res = await conn.execute(select(main_table).where(func.lower(main_table.c.email) == email))
        return [dict(row) for row in res.mappings().all()]


async def card(code:str) -> tuple | None:
    """(partner, totals, their account or None)"""
    partner = await get_partner(code)
    if not partner:
        return None
    accounts = await _accounts(partner["email"])
    return partner, totals(await get_sales(partner["code"])), accounts[0] if accounts else None


async def toggle(code:str):
    partner = await get_partner(code)
    if partner:
        await set_partner_active(partner["code"], not partner["active"])


async def gift(code:str) -> str | None:
    """Turns on the free plan for GIFT_DAYS; returns the reason if it can't."""
    partner = await get_partner(code)
    accounts = await _accounts(partner["email"]) if partner else []
    if not accounts:
        return "Блогер ещё не зарегистрирован на сайте с этой почтой"
    account = accounts[0]
    if any(account.get(plan["column"]) for plan in SUBSCRIPTIONS.values()):
        return "У блогера уже есть тариф"
    if not await subscribe(account["user_id"], PARTNER_GIFT_PLAN):
        return "Не получилось включить тариф"
    # The API's renewal loop ends the plan on this day: there's no card to charge.
    await upsert_subscription(
        account["user_id"], plan = PARTNER_GIFT_PLAN, months = 1, status = "active", auto_renew = False,
        payment_method_id = None, card_title = None, retries = 0, last_attempt = None,
        period_end = datetime.now().date() + timedelta(days = GIFT_DAYS),
    )
    return None


async def check_refunds(code:str) -> int:
    """Asks YooKassa about every sale that is due; refunded ones are taken out. Returns how many."""
    found = 0
    for sale in await get_sales(code):
        if sale_status(sale) != "due":
            continue
        payment = await yookassa_client.get_payment(sale["payment_id"])
        if float((payment.get("refunded_amount") or {}).get("value") or 0) > 0:
            await mark_refunded(sale["payment_id"])
            found += 1
    return found
