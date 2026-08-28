from datetime import timedelta
from .utils import today

class StreakManager:
    def __init__(self, db, config, telegram):
        self.db = db
        self.config = config
        self.telegram = telegram

    async def load(self):
        value = await self.db.get_state("streak", "0")
        return int(value)

    async def process_message(self, sender_id: int):
        if sender_id not in (self.config.user_a_id, self.config.user_b_id):
            return None

        day = today(self.config.timezone).isoformat()
        user = "a" if sender_id == self.config.user_a_id else "b"
        became_counted = await self.db.mark_user(day, user)

        if not became_counted:
            return None

        streak = await self.load()
        previous_day = (today(self.config.timezone) - timedelta(days=1)).isoformat()

        # A newly counted day extends the streak only if the immediately
        # previous calendar day was also counted. Otherwise it starts at 1.
        if streak > 0:
            previous = await self.db.get_day(previous_day)
            if not previous or not previous["counted"]:
                streak = 1
            else:
                streak += 1
        else:
            streak = 1

        await self.db.set_state("streak", streak)
        await self.db.set_state("last_counted_day", day)
        await self.telegram.set_streak_name(streak)
        return streak

    async def reset(self):
        await self.db.reset()
        await self.db.set_state("streak", 0)
        await self.telegram.set_streak_name(0)

    async def status(self):
        day = today(self.config.timezone).isoformat()
        row = await self.db.get_day(day)
        streak = await self.load()
        return streak, row
