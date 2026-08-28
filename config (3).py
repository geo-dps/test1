from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.db import Streak, User


def main_menu_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔥 Мои огоньки", callback_data="menu:streaks")
    b.button(text="➕ Пригласить на огонёк", callback_data="menu:invite")
    b.button(text="ℹ️ Как это работает", callback_data="menu:help")
    b.adjust(1)
    return b.as_markup()


def back_to_menu_kb() -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="⬅️ В меню", callback_data="menu:main")
    return b.as_markup()


def contacts_kb(users: list[User], viewer_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for u in users:
        if u.id == viewer_id:
            continue
        name = u.first_name or (f"@{u.username}" if u.username else str(u.id))
        b.button(text=f"👤 {name}", callback_data=f"invite:{u.id}")
    b.button(text="⬅️ В меню", callback_data="menu:main")
    b.adjust(1)
    return b.as_markup()


def invite_response_kb(streak_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🔥 Принять", callback_data=f"accept:{streak_id}")
    b.button(text="✖️ Отклонить", callback_data=f"decline:{streak_id}")
    b.adjust(2)
    return b.as_markup()


def streak_list_kb(streaks_with_names: list[tuple[Streak, str]]) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    for streak, name in streaks_with_names:
        emoji = "🔥" if streak.status == "active" else "⏳"
        b.button(
            text=f"{emoji} {name} — {streak.current_count} дн.",
            callback_data=f"streak:{streak.id}",
        )
    b.button(text="⬅️ В меню", callback_data="menu:main")
    b.adjust(1)
    return b.as_markup()


def streak_detail_kb(streak_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="🗑 Разорвать огонёк", callback_data=f"break:{streak_id}")
    b.button(text="⬅️ К списку", callback_data="menu:streaks")
    b.adjust(1)
    return b.as_markup()


def confirm_break_kb(streak_id: int) -> InlineKeyboardMarkup:
    b = InlineKeyboardBuilder()
    b.button(text="✅ Да, разорвать", callback_data=f"break_confirm:{streak_id}")
    b.button(text="⬅️ Отмена", callback_data=f"streak:{streak_id}")
    b.adjust(1)
    return b.as_markup()
