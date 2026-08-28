import asyncio
import logging

from telethon import TelegramClient

from .config import load_config
from .database import Database
from .telegram import TelegramService
from .streak import StreakManager
from .handlers import register_handlers

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger(__name__)

async def main():
    config = load_config()
    db = Database()
    await db.init()

    client = TelegramClient(config.session_name, config.api_id, config.api_hash)
    await client.start()

    me = await client.get_me()
    log.info("Authorized as: %s (%s)", me.first_name, me.id)
    log.info("Monitoring chat: %s", config.chat_id)
    log.info("User A: %s | User B: %s", config.user_a_id, config.user_b_id)
    log.info("Timezone: %s", config.timezone)

    telegram = TelegramService(client, config)
    streak = StreakManager(db, config, telegram)
    register_handlers(client, config, streak)

    log.info("Streak: %s", await streak.load())
    log.info("Userbot started successfully.")

    await client.run_until_disconnected()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
