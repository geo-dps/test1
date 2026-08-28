import asyncio
import logging
from telethon import TelegramClient
from telethon.errors import FloodWaitError, RPCError
from telethon.tl.functions.account import UpdateProfileRequest

log = logging.getLogger(__name__)

class TelegramService:
    def __init__(self, client: TelegramClient, config):
        self.client = client
        self.config = config
        self._profile_lock = asyncio.Lock()

    async def set_streak_name(self, streak: int):
        first_name = f"🔥 {self.config.base_first_name} · {streak}"
        last_name = self.config.base_last_name

        async with self._profile_lock:
            me = await self.client.get_me()
            if me.first_name == first_name and (me.last_name or "") == last_name:
                return

            for attempt in range(2):
                try:
                    await self.client(UpdateProfileRequest(
                        first_name=first_name,
                        last_name=last_name,
                    ))
                    log.info("Profile name changed to: %s", first_name)
                    return
                except FloodWaitError as e:
                    if attempt == 1:
                        raise
                    log.warning("FloodWait: sleeping %s seconds", e.seconds)
                    await asyncio.sleep(e.seconds)
                except RPCError:
                    log.exception("Telegram RPC error while changing profile")
                    raise
