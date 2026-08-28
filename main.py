import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

def _int_env(name: str, required: bool = True) -> int:
    value = os.getenv(name)
    if required and not value:
        raise ValueError(f"{name} is required in .env")
    return int(value) if value else 0

@dataclass(frozen=True)
class Config:
    api_id: int
    api_hash: str
    session_name: str
    chat_id: int
    user_a_id: int
    user_b_id: int
    base_first_name: str
    base_last_name: str
    timezone: str

def load_config() -> Config:
    api_hash = os.getenv("API_HASH")
    if not api_hash:
        raise ValueError("API_HASH is required in .env")

    return Config(
        api_id=_int_env("API_ID"),
        api_hash=api_hash,
        session_name=os.getenv("SESSION_NAME", "streak_userbot"),
        chat_id=_int_env("CHAT_ID"),
        user_a_id=_int_env("USER_A_ID"),
        user_b_id=_int_env("USER_B_ID"),
        base_first_name=os.getenv("BASE_FIRST_NAME", "Verifure"),
        base_last_name=os.getenv("BASE_LAST_NAME", ""),
        timezone=os.getenv("TIMEZONE", "Europe/Warsaw"),
    )
