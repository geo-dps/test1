from __future__ import annotations

import datetime as dt

import pytz
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db import DailyActivity, Streak, get_pair_key


def local_today(tz_name: str) -> dt.date:
    tz = pytz.timezone(tz_name)
    return dt.datetime.now(tz).date()


def fire_emoji_for(count: int) -> str:
    """Немного визуальной динамики в зависимости от длины серии."""
    if count >= 100:
        return "🔥💯"
    if count >= 30:
        return "🔥🔥🔥"
    if count >= 7:
        return "🔥🔥"
    return "🔥"


async def register_message(
    session: AsyncSession,
    streak: Streak,
    sender_id: int,
    tz_name: str,
) -> dict | None:
    """Регистрирует сообщение sender_id в паре. Возвращает событие для
    уведомлений, если день был только что засчитан целиком:
    {"type": "day_counted", "count": N} — иначе None.
    """
    if streak.status != "active":
        return None

    today = local_today(tz_name)

    # уже засчитан день целиком раньше — просто фиксируем активность,
    # чтобы не задваивать при повторных сообщениях
    exists = await session.execute(
        select(DailyActivity).where(
            DailyActivity.streak_id == streak.id,
            DailyActivity.day == today,
            DailyActivity.user_id == sender_id,
        )
    )
    if exists.scalar_one_or_none() is None:
        session.add(DailyActivity(streak_id=streak.id, user_id=sender_id, day=today))
        await session.flush()

    if streak.last_counted_date == today:
        # день уже засчитан ранее сегодня
        return None

    # проверяем — писали ли уже ОБА участника сегодня
    result = await session.execute(
        select(DailyActivity.user_id).where(
            DailyActivity.streak_id == streak.id,
            DailyActivity.day == today,
        )
    )
    participants_today = {row[0] for row in result.all()}

    if streak.user_a_id in participants_today and streak.user_b_id in participants_today:
        # день засчитан!
        gap_ok = _is_continuous(streak.last_counted_date, today)
        if not gap_ok and streak.last_counted_date is not None:
            # пропуск дня — стрик обнуляется и начинается заново с этого дня
            streak.current_count = 1
        else:
            streak.current_count += 1

        streak.last_counted_date = today
        if streak.current_count > streak.best_count:
            streak.best_count = streak.current_count
        await session.flush()
        return {"type": "day_counted", "count": streak.current_count}

    return None


def _is_continuous(last_date: dt.date | None, today: dt.date) -> bool:
    if last_date is None:
        return True  # первый засчитанный день
    return (today - last_date).days == 1


async def check_and_break_expired(
    session: AsyncSession, tz_name: str
) -> list[Streak]:
    """Вызывается раз в сутки (по расписанию, ближе к полуночи локального
    времени). Разрывает огоньки, где последний засчитанный день —
    не вчера и не сегодня (т.е. пропущен целый день без переписки).
    Возвращает список разорванных стриков (уже с current_count сброшенным
    в БД в 0, но с полем last_counted_date == None), чтобы разослать
    уведомления."""
    today = local_today(tz_name)
    result = await session.execute(select(Streak).where(Streak.status == "active"))
    streaks = list(result.scalars().all())

    broken: list[Streak] = []
    for s in streaks:
        if s.last_counted_date is None:
            # огонёк только создан, ещё ни разу не засчитан — даём день на старт
            continue
        days_since = (today - s.last_counted_date).days
        if days_since >= 2:
            # пропущен как минимум один полный день
            s.status = "broken"
            broken.append(s)
    await session.flush()
    return broken


async def get_or_create_streak(
    session: AsyncSession, initiator_id: int, target_id: int
) -> tuple[Streak, bool]:
    """Возвращает (streak, created)."""
    from bot.db import get_streak_between

    existing = await get_streak_between(session, initiator_id, target_id)
    if existing is not None:
        return existing, False

    ua, ub = get_pair_key(initiator_id, target_id)
    streak = Streak(
        user_a_id=ua,
        user_b_id=ub,
        status="pending",
        initiator_id=initiator_id,
        current_count=0,
        best_count=0,
    )
    session.add(streak)
    await session.flush()
    return streak, True


def other_user_id(streak: Streak, viewer_id: int) -> int:
    return streak.user_b_id if streak.user_a_id == viewer_id else streak.user_a_id
