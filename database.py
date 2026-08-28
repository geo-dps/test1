import logging
from telethon import events

from .utils import format_streak, today

log = logging.getLogger(__name__)

def register_handlers(client, config, streak_manager):
    @client.on(events.NewMessage(chats=config.chat_id))
    async def on_message(event):
        try:
            sender_id = event.sender_id
            if sender_id not in (config.user_a_id, config.user_b_id):
                return
            result = await streak_manager.process_message(sender_id)
            if result is not None:
                log.info("New counted day: streak=%s", result)
        except Exception:
            log.exception("Message handler failed")

    @client.on(events.NewMessage(pattern=r"^\.streak$", outgoing=True))
    async def streak_status(event):
        try:
            streak, row = await streak_manager.status()
            if row:
                a = "✅" if row["user_a"] else "❌"
                b = "✅" if row["user_b"] else "❌"
                if row["counted"]:
                    status = "🔥 Активен"
                    fire = "🔥 Зажжён"
                else:
                    status = "⏳ Ожидание"
                    fire = "⏳ Ждём второго участника"
                last = "Сегодня"
                body = (
                    "🔥 ОГОНЁК АКТИВНОСТИ\n\n"
                    f"Статус: {status}\n"
                    f"Серия: {format_streak(streak)}\n"
                    f"Последняя активность: {last}\n"
                    f"Огонёк: {fire}\n\n"
                    "━━━━━━━━━━━━━━\n\n"
                    f"Участник 1: {a}\n"
                    f"Участник 2: {b}\n\n"
                    "━━━━━━━━━━━━━━"
                )
            else:
                body = (
                    "🔥 ОГОНЁК АКТИВНОСТИ\n\n"
                    "Статус: ⏳ Ожидание\n"
                    f"Серия: {format_streak(streak)}\n"
                    "Последняя активность: Нет\n"
                    "Огонёк: ⏳ Не зажжён\n\n"
                    "━━━━━━━━━━━━━━"
                )
            await event.edit(body)
        except Exception:
            log.exception("Status command failed")

    @client.on(events.NewMessage(pattern=r"^\.streak_reset$", outgoing=True))
    async def streak_reset(event):
        try:
            await streak_manager.reset()
            await event.edit("🔥 Серия сброшена.\nИмя изменено на: 🔥 Verifure · 0")
        except Exception:
            log.exception("Reset command failed")
            await event.edit("❌ Не удалось сбросить серию.")
