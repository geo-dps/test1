from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    select,
)
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    """Пользователь бота (учитывается, только если он подключил
    Business Mode — т.е. писал боту через бизнес-чат хотя бы раз,
    либо взаимодействовал с ботом напрямую)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # telegram user id
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    first_name: Mapped[str] = mapped_column(String(128), default="")
    business_connection_id: Mapped[str | None] = mapped_column(
        String(128), nullable=True
    )
    business_connected: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=dt.datetime.utcnow
    )


class Streak(Base):
    """Огонёк между двумя пользователями. user_a_id < user_b_id всегда,
    чтобы пара была уникальной независимо от порядка."""

    __tablename__ = "streaks"
    __table_args__ = (UniqueConstraint("user_a_id", "user_b_id", name="uq_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_a_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    user_b_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))

    current_count: Mapped[int] = mapped_column(Integer, default=0)
    best_count: Mapped[int] = mapped_column(Integer, default=0)

    # последний день (по локальной дате), когда засчитан обмен сообщениями
    last_counted_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)

    # статус: pending (приглашение отправлено), active (огонёк идёт), broken
    status: Mapped[str] = mapped_column(String(16), default="pending")

    initiator_id: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime, default=dt.datetime.utcnow
    )

    # напоминание за сегодня уже отправлено?
    reminder_sent_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)


class DailyActivity(Base):
    """Кто из пары писал в конкретный локальный день — нужно для того,
    чтобы засчитать день только когда ОБА участника написали хотя бы раз."""

    __tablename__ = "daily_activity"
    __table_args__ = (
        UniqueConstraint("streak_id", "day", "user_id", name="uq_activity"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    streak_id: Mapped[int] = mapped_column(Integer, ForeignKey("streaks.id"))
    user_id: Mapped[int] = mapped_column(BigInteger)
    day: Mapped[dt.date] = mapped_column(Date)


engine = None
SessionLocal: async_sessionmaker[AsyncSession] | None = None


async def init_db(database_path: str) -> None:
    global engine, SessionLocal
    engine = create_async_engine(f"sqlite+aiosqlite:///{database_path}")
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def get_pair_key(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a < b else (b, a)


async def get_or_create_user(
    session: AsyncSession,
    user_id: int,
    username: str | None = None,
    first_name: str = "",
) -> User:
    user = await session.get(User, user_id)
    if user is None:
        user = User(id=user_id, username=username, first_name=first_name)
        session.add(user)
        await session.flush()
    else:
        changed = False
        if username and user.username != username:
            user.username = username
            changed = True
        if first_name and user.first_name != first_name:
            user.first_name = first_name
            changed = True
        if changed:
            await session.flush()
    return user


async def get_streak_between(
    session: AsyncSession, a: int, b: int
) -> Streak | None:
    ua, ub = get_pair_key(a, b)
    result = await session.execute(
        select(Streak).where(Streak.user_a_id == ua, Streak.user_b_id == ub)
    )
    return result.scalar_one_or_none()
