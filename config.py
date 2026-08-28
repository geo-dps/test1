from datetime import datetime, date
from zoneinfo import ZoneInfo

def local_now(tz_name: str) -> datetime:
    return datetime.now(ZoneInfo(tz_name))

def today(tz_name: str) -> date:
    return local_now(tz_name).date()

def plural_days(n: int) -> str:
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return "день"
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return "дня"
    return "дней"

def format_streak(n: int) -> str:
    return f"{n} {plural_days(n)}"
