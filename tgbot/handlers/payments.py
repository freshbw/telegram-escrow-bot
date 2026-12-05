import logging
from html import escape
from secrets import token_urlsafe

import aiohttp
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.utils import deep_linking

from tgbot.data.loader import bot, db, settings, transactions
from tgbot.handlers.callbacks import MessageCallback
from tgbot.keyboards.deals import back_to_deal
from tgbot.keyboards.navigation import back_to_user_menu_kb
from tgbot.keyboards.payments import deal_payment_kb, fetch_pay_link_kb, payment_kb
from tgbot.services.crypto_bot import MAX_INVOICE_ID, CryptoBot, ProviderRejected
from tgbot.services.deal_transactions import DealError, PayoutNotice, total_due
from tgbot.services.payout_worker import process_payouts

logger = logging.getLogger(__name__)
crypto = CryptoBot(
    api_token=settings.crypto_bot_token.get_secret_value(), network=settings.crypto_pay_network
)


router = Router(name=__name__)


@router.callback_query(F.data.startswith("check_refill:"))
async def check_refill(call: MessageCallback, state: FSMContext):
    await state.clear()
    try:
        _, raw_invoice_id, deal_id = call.data.split(":")
        invoice_id = int(raw_invoice_id)
    except ValueError:
        return await call.answer("Invalid invoice.", show_alert=True)
    if not deal_id or not 0 < invoice_id <= MAX_INVOICE_ID:
        return await call.answer("Invalid invoice.", show_alert=True)
    try:
        payment = await transactions.recorded_payment(deal_id, call.from_user.id, invoice_id)
        if payment is None:
            try:
                invoice = await crypto.get_invoice(invoice_id)
            except (
                TimeoutError,
                aiohttp.ClientError,
                ArithmeticError,
                ValueError,
                TypeError,
                KeyError,
                ProviderRejected,
            ):
                return await call.answer(
                    "Could not check this payment. Try again later.", show_alert=True
                )
            payment = await transactions.confirm_payment(
                deal_id, call.from_user.id, invoice_id, invoice
            )
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    if payment.already_recorded:
        return await call.answer("This payment has already been recorded.", show_alert=True)

    await call.answer("Payment confirmed.")
    await call.message.answer(
        f"<b>🌟 Payment recorded for deal #<code>{deal_id}</code></b>",
        reply_markup=await back_to_deal(deal_id),
    )
    link = await deep_linking.create_start_link(bot, deal_id, encode=True)
    await bot.send_message(
        text=f"{call.from_user.mention_html()} confirmed payment for deal <code>#{deal_id}</code> | {link}",
        chat_id=payment.seller_id,
    )


@router.callback_query(F.data.startswith("pay_for_deal:"))
async def pay_for_deal(call: MessageCallback, state: FSMContext):
    await state.clear()
    deal_id = call.data.split(":")[1]

    deal = await db.get_deal(deal_id=deal_id)

    if deal is None:
        await call.message.answer("❗ Deal not found.", reply_markup=await back_to_user_menu_kb())
        return
    elif deal["status"] != "claimed":
        await call.message.answer(
            "❗ This deal is not awaiting payment.", reply_markup=await back_to_user_menu_kb()
        )
        return
    else:
        await call.message.delete()
        await call.message.answer(
            "<b>💱 Choose the currency you want to pay in:</b>"
            "\n❗ Payments are processed by Crypto Bot.",
            reply_markup=await payment_kb(deal_id),
        )


@router.callback_query(F.data.startswith("deal_payment:"))
async def deal_payment(call: MessageCallback, state: FSMContext):
    await state.clear()
    _, deal_id, asset = call.data.split(":")
    if asset not in {"USDT", "BTC", "USDC", "ETH", "TON"}:
        return await call.answer("Unsupported payment asset.", show_alert=True)
    try:
        invoice = await transactions.begin_invoice(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)

    if invoice is None:
        try:
            deal = await db.get_deal(deal_id=deal_id)
            amount_due = total_due(deal["price"], settings.commission)
            payload = token_urlsafe(24)
            remote = await crypto.create_bill(amount_due, asset, payload=payload)
            invoice = await transactions.finish_invoice(
                deal_id,
                call.from_user.id,
                {
                    "id": remote.id,
                    "asset": remote.asset,
                    "amount": remote.amount,
                    "amount_usd": amount_due,
                    "url": remote.url,
                    "provider_payload": payload,
                },
            )
        except ProviderRejected:
            await transactions.fail_invoice_operation(deal_id, "creating", uncertain=False)
            return await call.answer("Crypto Pay rejected the invoice request.", show_alert=True)
        except Exception as error:
            logger.error(
                "Invoice creation requires review, deal %s (%s).", deal_id, type(error).__name__
            )
            await transactions.fail_invoice_operation(deal_id, "creating", uncertain=True)
            return await call.answer("This invoice request needs review.", show_alert=True)
    await call.message.answer(
        f"💱 Payment for deal #<code>{deal_id}</code>\n\n"
        f"💰 Total due, including fees: <code>${invoice['amount_usd']}</code>\n"
        f"🆔 Invoice ID: <code>{invoice['id']}</code>\n\n"
        "💎 Tap the button below to pay.",
        reply_markup=await deal_payment_kb(invoice["id"], invoice["url"], deal_id),
    )


@router.callback_query(F.data.startswith("fetch_pay_link:"))
async def fetch_pay_link(call: MessageCallback, state: FSMContext):
    await state.clear()
    deal_id = call.data.split(":")[1]
    deal = await db.get_deal(deal_id=deal_id)
    if deal is None or deal["client_id"] != call.from_user.id or deal["status"] != "claimed":
        return await call.answer("This deal is not available for payment.", show_alert=True)
    if deal["invoice_operation"] is not None:
        return await call.answer(
            "A payment request is in progress or needs review.", show_alert=True
        )

    invoice = await db.get_active_invoice(deal_id)
    await call.message.delete()
    if invoice is None:
        await call.message.answer(
            "💱 Choose the currency you want to pay in:", reply_markup=await payment_kb(deal_id)
        )
    else:
        await call.message.answer(
            f"🧊 Payment for deal #<code>{deal_id}</code> | Invoice ID: <code>{invoice['id']}</code>",
            reply_markup=await fetch_pay_link_kb(deal_id, invoice["url"], invoice["id"]),
        )


@router.callback_query(F.data.startswith("new_pay_link:"))
async def new_pay_link(call: MessageCallback, state: FSMContext):
    await state.clear()
    deal_id = call.data.split(":")[1]
    try:
        invoice_id = await transactions.begin_invoice_cancellation(deal_id, call.from_user.id)
    except DealError as error:
        return await call.answer(str(error), show_alert=True)
    if invoice_id is not None:
        try:
            await crypto.delete_invoice(invoice_id)
            await transactions.finish_invoice_cancellation(deal_id, invoice_id)
        except ProviderRejected:
            await transactions.fail_invoice_operation(deal_id, "cancelling", uncertain=False)
            return await call.answer(
                "The invoice could not be cancelled. Check its payment status.", show_alert=True
            )
        except Exception as error:
            logger.error(
                "Invoice cancellation requires review, deal %s (%s).", deal_id, type(error).__name__
            )
            await transactions.fail_invoice_operation(deal_id, "cancelling", uncertain=True)
            return await call.answer("This invoice cancellation needs review.", show_alert=True)
    await call.message.delete()
    await call.message.answer(
        "💱 Choose the currency you want to pay in:", reply_markup=await payment_kb(deal_id)
    )


async def make_all_payments():
    async def notify_recipient(payout: PayoutNotice) -> None:
        deal_id = payout["deal_id"]
        await bot.send_message(
            payout["user_id"],
            f"Deal #<code>{deal_id}</code> is closed.\n"
            f"Your {payout['asset']} payout is ready to claim: {escape(payout['check_url'])}",
            reply_markup=await back_to_deal(deal_id),
        )

    async def notify_other_party(payout: PayoutNotice) -> None:
        deal_id = payout["deal_id"]
        deal = await db.get_deal(deal_id=deal_id)
        other_party = (
            deal["client_id"] if payout["user_id"] == deal["seller_id"] else deal["seller_id"]
        )
        await bot.send_message(
            other_party,
            f"Deal #<code>{deal_id}</code> is closed.",
            reply_markup=await back_to_deal(deal_id),
        )

    await process_payouts(transactions, crypto, notify_recipient, notify_other_party)
