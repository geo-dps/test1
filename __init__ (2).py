from __future__ import annotations

import logging

from aiogram import Router, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, BusinessConnection
from sqlalchemy import select

from bot.config import Config
from bot.db import SessionLocal, User, get_or_create_user, get_streak_between
from bot.keyboards import (
    main_menu_kb,
    back_to_menu_kb,
    contacts_kb,
    invite_response_kb,
    streak_list_kb,
    streak_detail_kb,
    confirm_break_kb,
)
from bot.streak_service import (
    get_or_create_streak,
    other_user_id,
    register_message,
    fire_emoji_for,
)

logger = logging.getLogger(__name__)
router = Router()


WELCOME_TEXT = (
    "🔥 <b>Огонёк</b> — бот для стриков переписки\n\n"
    "Подключи меня в <b>Business Mode</b> (Настройки → Telegram для бизнеса → "
    "Чат-боты), и я буду считать дни подряд, когда вы с выбранным контактом "
    "непрерывно переписываетесь.\n\n"
    "Если хотя бы один день переписки пропущен — огонёк гаснет.\n\n"
    "Выбирай ниже, что сделать 👇"
)

HELP_TEXT = (
    "ℹ️ <b>Как это работает</b>\n\n"
    "1️⃣ Подключи бота через <b>Business Mode</b>: "
    "Настройки → Telegram для бизнеса → Чат-боты → выбери этого бота.\n\n"
    "2️⃣ Выбери контакт, с кем хочешь держать огонёк, и отправь приглашение.\n\n"
    "3️⃣ Когда контакт примет приглашение — начнётся отсчёт. "
    "Каждый день, когда <b>оба</b> написали друг другу хотя бы одно "
    "сообщение, засчитывается +1 день к огоньку.\n\n"
    "4️⃣ Если за сутки переписки не было — огонёк гаснет, и придётся "
    "начинать заново.\n\n"
    "🔔 Бот пришлёт напоминание вечером, если вы ещё не написали друг другу, "
    "и уведомление, если огонёк потух.\n\n"
    "Команды:\n"
    "/start — главное меню\n"
    "/streaks — список огоньков\n"
    "/invite — пригласить на огонёк"
)


def display_name(user: User) -> str:
    if user.first_name:
        return user.first_name
    if user.username:
        return f"@{user.username}"
    return f"id{user.id}"


# ---------------------------------------------------------------------------
# Базовые команды
# ---------------------------------------------------------------------------


@router.message(CommandStart())
async def cmd_start(message: Message):
    async with SessionLocal() as session:
        await get_or_create_user(
            session,
            message.from_user.id,
            message.from_user.username,
            message.from_user.first_name or "",
        )
        await session.commit()

    await message.answer(WELCOME_TEXT, reply_markup=main_menu_kb())


@router.message(Command("streaks"))
async def cmd_streaks(message: Message):
    await show_streaks_list(message.from_user.id, message)


@router.message(Command("invite"))
async def cmd_invite(message: Message):
    await show_contacts_for_invite(message.from_user.id, message)


@router.callback_query(F.data == "menu:main")
async def cb_menu_main(callback: CallbackQuery):
    await callback.message.edit_text(WELCOME_TEXT, reply_markup=main_menu_kb())
    await callback.answer()


@router.callback_query(F.data == "menu:help")
async def cb_menu_help(callback: CallbackQuery):
    await callback.message.edit_text(HELP_TEXT, reply_markup=back_to_menu_kb())
    await callback.answer()


# ---------------------------------------------------------------------------
# Список огоньков
# ---------------------------------------------------------------------------


async def show_streaks_list(user_id: int, target: Message):
    async with SessionLocal() as session:
        from bot.db import Streak

        result = await session.execute(
            select(Streak).where(
                (Streak.user_a_id == user_id) | (Streak.user_b_id == user_id)
            )
        )
        streaks = list(result.scalars().all())

        if not streaks:
            await target.answer(
                "У тебя пока нет огоньков 🙁\n\n"
                "Нажми «Пригласить на огонёк», чтобы начать с кем-то стрик!",
                reply_markup=back_to_menu_kb(),
            )
            return

        pairs = []
        for s in streaks:
            other_id = other_user_id(s, user_id)
            other = await session.get(User, other_id)
            name = display_name(other) if other else f"id{other_id}"
            pairs.append((s, name))

        pairs.sort(key=lambda p: (-p[0].current_count, p[1]))

        await target.answer(
            "🔥 <b>Твои огоньки</b>\n\nВыбери, чтобы посмотреть подробности:",
            reply_markup=streak_list_kb(pairs),
        )


@router.callback_query(F.data == "menu:streaks")
async def cb_menu_streaks(callback: CallbackQuery):
    async with SessionLocal() as session:
        from bot.db import Streak

        result = await session.execute(
            select(Streak).where(
                (Streak.user_a_id == callback.from_user.id)
                | (Streak.user_b_id == callback.from_user.id)
            )
        )
        streaks = list(result.scalars().all())

        if not streaks:
            await callback.message.edit_text(
                "У тебя пока нет огоньков 🙁\n\n"
                "Нажми «Пригласить на огонёк», чтобы начать с кем-то стрик!",
                reply_markup=back_to_menu_kb(),
            )
            await callback.answer()
            return

        pairs = []
        for s in streaks:
            other_id = other_user_id(s, callback.from_user.id)
            other = await session.get(User, other_id)
            name = display_name(other) if other else f"id{other_id}"
            pairs.append((s, name))

        pairs.sort(key=lambda p: (-p[0].current_count, p[1]))

        await callback.message.edit_text(
            "🔥 <b>Твои огоньки</b>\n\nВыбери, чтобы посмотреть подробности:",
            reply_markup=streak_list_kb(pairs),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("streak:"))
async def cb_streak_detail(callback: CallbackQuery):
    streak_id = int(callback.data.split(":")[1])
    async with SessionLocal() as session:
        from bot.db import Streak

        streak = await session.get(Streak, streak_id)
        if streak is None:
            await callback.answer("Огонёк не найден", show_alert=True)
            return

        other_id = other_user_id(streak, callback.from_user.id)
        other = await session.get(User, other_id)
        name = display_name(other) if other else f"id{other_id}"

        status_text = {
            "active": "🔥 Активен",
            "pending": "⏳ Ждём подтверждения",
            "broken": "💨 Потух",
        }.get(streak.status, streak.status)

        emoji = fire_emoji_for(streak.current_count)
        text = (
            f"{emoji} <b>Огонёк с {name}</b>\n\n"
            f"Статус: {status_text}\n"
            f"Текущая серия: <b>{streak.current_count} "
            f"{_day_word(streak.current_count)}</b>\n"
            f"Рекорд: {streak.best_count} {_day_word(streak.best_count)}\n"
        )

        await callback.message.edit_text(text, reply_markup=streak_detail_kb(streak.id))
    await callback.answer()


def _day_word(n: int) -> str:
    n_abs = abs(n) % 100
    n1 = n_abs % 10
    if 11 <= n_abs <= 14:
        return "дней"
    if n1 == 1:
        return "день"
    if 2 <= n1 <= 4:
        return "дня"
    return "дней"


@router.callback_query(F.data.startswith("break:"))
async def cb_break_confirm_ask(callback: CallbackQuery):
    streak_id = int(callback.data.split(":")[1])
    await callback.message.edit_text(
        "Точно хочешь разорвать этот огонёк? Это действие необратимо.",
        reply_markup=confirm_break_kb(streak_id),
    )
    await callback.answer()


@router.callback_query(F.data.startswith("break_confirm:"))
async def cb_break_confirm(callback: CallbackQuery):
    streak_id = int(callback.data.split(":")[1])
    async with SessionLocal() as session:
        from bot.db import Streak

        streak = await session.get(Streak, streak_id)
        if streak is None:
            await callback.answer("Огонёк не найден", show_alert=True)
            return

        other_id = other_user_id(streak, callback.from_user.id)
        streak.status = "broken"
        await session.commit()

        try:
            initiator = await session.get(User, callback.from_user.id)
            name = display_name(initiator) if initiator else "Пользователь"
        except Exception:
            name = "Пользователь"

    await callback.message.edit_text(
        "Огонёк разорван 💨", reply_markup=back_to_menu_kb()
    )
    await callback.answer()

    bot = callback.bot
    try:
        await bot.send_message(
            other_id,
            f"💨 {name} разорвал(а) ваш общий огонёк.",
        )
    except Exception:
        logger.info("Не удалось уведомить пользователя %s о разрыве", other_id)


# ---------------------------------------------------------------------------
# Приглашение на огонёк
# ---------------------------------------------------------------------------


async def show_contacts_for_invite(user_id: int, target: Message):
    async with SessionLocal() as session:
        result = await session.execute(select(User))
        users = [u for u in result.scalars().all() if u.id != user_id]

        if not users:
            await target.answer(
                "Пока никто, кроме тебя, не запускал этого бота 🙁\n\n"
                "Попроси человека, с кем хочешь держать огонёк, "
                "нажать /start в этом боте — тогда он появится в списке.",
                reply_markup=back_to_menu_kb(),
            )
            return

        await target.answer(
            "👥 <b>С кем хочешь держать огонёк?</b>\n\nВыбери контакт из списка:",
            reply_markup=contacts_kb(users, user_id),
        )


@router.callback_query(F.data == "menu:invite")
async def cb_menu_invite(callback: CallbackQuery):
    async with SessionLocal() as session:
        result = await session.execute(select(User))
        users = [u for u in result.scalars().all() if u.id != callback.from_user.id]

        if not users:
            await callback.message.edit_text(
                "Пока никто, кроме тебя, не запускал этого бота 🙁\n\n"
                "Попроси человека, с кем хочешь держать огонёк, "
                "нажать /start в этом боте — тогда он появится в списке.",
                reply_markup=back_to_menu_kb(),
            )
            await callback.answer()
            return

        await callback.message.edit_text(
            "👥 <b>С кем хочешь держать огонёк?</b>\n\nВыбери контакт из списка:",
            reply_markup=contacts_kb(users, callback.from_user.id),
        )
    await callback.answer()


@router.callback_query(F.data.startswith("invite:"))
async def cb_invite_send(callback: CallbackQuery):
    target_id = int(callback.data.split(":")[1])
    initiator_id = callback.from_user.id

    if target_id == initiator_id:
        await callback.answer("Нельзя пригласить самого себя 🙂", show_alert=True)
        return

    async with SessionLocal() as session:
        streak, created = await get_or_create_streak(session, initiator_id, target_id)

        if not created:
            if streak.status == "active":
                await callback.answer(
                    "У вас уже есть активный огонёк с этим контактом 🔥",
                    show_alert=True,
                )
                return
            if streak.status == "pending":
                await callback.answer(
                    "Приглашение уже отправлено и ожидает ответа ⏳",
                    show_alert=True,
                )
                return
            if streak.status == "broken":
                streak.status = "pending"
                streak.current_count = 0
                streak.last_counted_date = None
                streak.initiator_id = initiator_id
                await session.flush()

        initiator = await get_or_create_user(
            session,
            initiator_id,
            callback.from_user.username,
            callback.from_user.first_name or "",
        )
        initiator_name = display_name(initiator)
        streak_id = streak.id
        await session.commit()

    await callback.message.edit_text(
        f"✅ Приглашение отправлено! Как только контакт примет — "
        f"начнём считать огонёк 🔥",
        reply_markup=back_to_menu_kb(),
    )
    await callback.answer()

    bot = callback.bot
    try:
        await bot.send_message(
            target_id,
            f"🔥 <b>{initiator_name}</b> приглашает тебя держать огонёк!\n\n"
            f"Если примешь — каждый день, когда вы оба будете писать друг "
            f"другу, будет засчитываться +1 день к серии. Пропустите день — "
            f"огонёк потухнет.",
            reply_markup=invite_response_kb(streak_id),
        )
    except Exception:
        logger.info("Не удалось отправить приглашение пользователю %s", target_id)
        await bot.send_message(
            initiator_id,
            "⚠️ Не удалось отправить приглашение — возможно, контакт ещё "
            "не запускал бота или заблокировал его.",
        )


@router.callback_query(F.data.startswith("accept:"))
async def cb_invite_accept(callback: CallbackQuery):
    streak_id = int(callback.data.split(":")[1])
    async with SessionLocal() as session:
        from bot.db import Streak

        streak = await session.get(Streak, streak_id)
        if streak is None or streak.status != "pending":
            await callback.answer("Приглашение уже неактуально", show_alert=True)
            return

        other_id = other_user_id(streak, callback.from_user.id)
        streak.status = "active"
        await session.flush()

        acceptor = await get_or_create_user(
            session,
            callback.from_user.id,
            callback.from_user.username,
            callback.from_user.first_name or "",
        )
        acceptor_name = display_name(acceptor)
        await session.commit()

    await callback.message.edit_text(
        "🔥 Огонёк зажжён! Пишите друг другу каждый день, чтобы серия росла.",
    )
    await callback.answer("Приглашение принято!")

    bot = callback.bot
    try:
        await bot.send_message(
            other_id,
            f"🎉 <b>{acceptor_name}</b> принял(а) твоё приглашение!\n\n"
            f"🔥 Огонёк зажжён. Пишите друг другу каждый день, чтобы серия росла.",
        )
    except Exception:
        logger.info("Не удалось уведомить пользователя %s о принятии", other_id)


@router.callback_query(F.data.startswith("decline:"))
async def cb_invite_decline(callback: CallbackQuery):
    streak_id = int(callback.data.split(":")[1])
    async with SessionLocal() as session:
        from bot.db import Streak

        streak = await session.get(Streak, streak_id)
        if streak is None or streak.status != "pending":
            await callback.answer("Приглашение уже неактуально", show_alert=True)
            return

        other_id = other_user_id(streak, callback.from_user.id)
        streak.status = "broken"
        await session.commit()

    await callback.message.edit_text("Приглашение отклонено.")
    await callback.answer()

    bot = callback.bot
    try:
        await bot.send_message(
            other_id,
            "😔 Твоё приглашение на огонёк отклонили.",
        )
    except Exception:
        logger.info("Не удалось уведомить пользователя %s об отказе", other_id)


# ---------------------------------------------------------------------------
# Business Mode: подключение и сообщения из бизнес-чатов
# ---------------------------------------------------------------------------


@router.business_connection()
async def on_business_connection(bc: BusinessConnection):
    async with SessionLocal() as session:
        user = await get_or_create_user(session, bc.user.id, bc.user.username, bc.user.first_name or "")
        user.business_connection_id = bc.id
        user.business_connected = bc.is_enabled
        await session.commit()
    logger.info(
        "Business connection %s для user %s: enabled=%s",
        bc.id, bc.user.id, bc.is_enabled,
    )


@router.business_message()
async def on_business_message(message: Message, config: Config):
    """Сообщение, отправленное через бизнес-аккаунт (владельцем бизнес-чата
    ИЛИ его собеседником) — именно на этих сообщениях считаем стрик.
    """
    if message.from_user is None or message.from_user.is_bot:
        return

    business_connection_id = message.business_connection_id
    if business_connection_id is None:
        return

    async with SessionLocal() as session:
        # находим владельца подключения (пользователя бота с этим bc.id)
        result = await session.execute(
            select(User).where(User.business_connection_id == business_connection_id)
        )
        owner = result.scalar_one_or_none()
        if owner is None:
            return

        sender_id = message.from_user.id
        chat_id = message.chat.id

        # определяем "второго" участника переписки: если пишет владелец
        # бизнес-аккаунта — второй участник это chat_id (собеседник);
        # если пишет собеседник — второй участник это owner.id
        if sender_id == owner.id:
            counterpart_id = chat_id
        else:
            counterpart_id = owner.id

        streak = await get_streak_between(session, owner.id, counterpart_id)
        if streak is None or streak.status != "active":
            return

        event = await register_message(session, streak, sender_id, config.timezone)
        await session.commit()

        if event and event["type"] == "day_counted":
            count = event["count"]
            emoji = fire_emoji_for(count)
            text = (
                f"{emoji} <b>Вы держите огонёк {count} "
                f"{_day_word(count)}!</b>\n\nПродолжайте переписываться "
                f"каждый день, чтобы не потерять серию 🔥"
            )
            bot = message.bot
            for uid in (streak.user_a_id, streak.user_b_id):
                try:
                    await bot.send_message(uid, text)
                except Exception:
                    logger.info("Не удалось отправить уведомление %s", uid)
