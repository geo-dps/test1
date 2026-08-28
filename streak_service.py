from __future__ import annotations

import logging

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select

from bot.config import Config
from bot.db import SessionLocal, Streak, User
from bot.streak_service import (
    check_and_break_expired,
    local_today,
    other_user_id,
)

logger = logging.getLogger(__name__)


def _display_name(user: User | None, fallback_id: int) -> str:
    if user is None:
        return f"id{fallback_id}"
    if user.first_name:
        return user.first_name
    if user.username:
        return f"@{user.username}"
    return f"id{user.id}"


async def run_daily_expiration_check(bot: Bot, config: Config):
    """Разрывает огоньки без переписки за прошедший день и уведомляет обоих."""
    async with SessionLocal() as session:
        broken = await check_and_break_expired(session, config.timezone)
        # подгружаем имена до commit, пока сессия жива
        notifications = []
        for s in broken:
            user_a = await session.get(User, s.user_a_id)
            user_b = await session.get(User, s.user_b_id)
            notifications.append(
                (s.user_a_id, s.user_b_id, _display_name(user_b, s.user_b_id),
                 _display_name(user_a, s.user_a_id), s.best_count)
            )
        await session.commit()

    for user_a_id, user_b_id, name_b, name_a, best in notifications:
        text_a = (
            f"💨 <b>Огонёк с {name_b} потух</b>\n\n"
            f"Переписка прервалась на день. Ваш рекорд серии: {best} дн.\n"
            f"Хотите начать заново? Отправьте новое приглашение из меню."
        )
        text_b = (
            f"💨 <b>Огонёк с {name_a} потух</b>\n\n"
            f"Переписка прервалась на день. Ваш рекорд серии: {best} дн.\n"
            f"Хотите начать заново? Отправьте новое приглашение из меню."
        )
        for uid, text in ((user_a_id, text_a), (user_b_id, text_b)):
            try:
                await bot.send_message(uid, text)
            except Exception:
                logger.info("Не удалось уведомить %s о потухшем огоньке", uid)

    if notifications:
        logger.info("Разорвано огоньков: %d", len(notifications))


async def run_evening_reminders(bot: Bot, config: Config):
    """Напоминает участникам активных огоньков, если сегодня ещё не оба
    написали друг другу (и день ещё не засчитан)."""
    today = local_today(config.timezone)

    async with SessionLocal() as session:
        result = await session.execute(select(Streak).where(Streak.status == "active"))
        streaks = list(result.scalars().all())

        to_remind = []
        for s in streaks:
            if s.last_counted_date == today:
                continue  # день уже засчитан
            if s.reminder_sent_date == today:
                continue  # уже напоминали сегодня
            user_a = await session.get(User, s.user_a_id)
            user_b = await session.get(User, s.user_b_id)
            to_remind.append(
                (s, s.user_a_id, s.user_b_id,
                 _display_name(user_b, s.user_b_id),
                 _display_name(user_a, s.user_a_id))
            )
            s.reminder_sent_date = today

        await session.commit()

    for s, user_a_id, user_b_id, name_b, name_a in to_remind:
        streak_len = s.current_count
        text_a = (
            f"⏰ <b>Не забудьте про огонёк с {name_b}!</b>\n\n"
            f"Сегодня вы ещё не переписывались. Серия из {streak_len} "
            f"{'дней' if streak_len != 1 else 'дня'} под угрозой 🔥"
        )
        text_b = (
            f"⏰ <b>Не забудьте про огонёк с {name_a}!</b>\n\n"
            f"Сегодня вы ещё не переписывались. Серия из {streak_len} "
            f"{'дней' if streak_len != 1 else 'дня'} под угрозой 🔥"
        )
        for uid, text in ((user_a_id, text_a), (user_b_id, text_b)):
            try:
                await bot.send_message(uid, text)
            except Exception:
                logger.info("Не удалось отправить напоминание %s", uid)

    if to_remind:
        logger.info("Отправлено напоминаний: %d", len(to_remind))


def setup_scheduler(bot: Bot, config: Config) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=config.timezone)

    scheduler.add_job(
        run_daily_expiration_check,
        trigger=CronTrigger(
            hour=config.daily_check_hour,
            minute=config.daily_check_minute,
            timezone=config.timezone,
        ),
        args=[bot, config],
        id="daily_expiration_check",
        replace_existing=True,
    )

    if config.reminder_hour is not None:
        scheduler.add_job(
            run_evening_reminders,
            trigger=CronTrigger(
                hour=config.reminder_hour,
                minute=config.reminder_minute,
                timezone=config.timezone,
            ),
            args=[bot, config],
            id="evening_reminders",
            replace_existing=True,
        )

    return scheduler
