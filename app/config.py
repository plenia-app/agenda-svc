from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    mongodb_url: str
    database_name: str = "conference_db"
    stand_mongodb_url: Optional[str] = None
    stand_database_name: Optional[str] = None
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-3.5-flash"
    port: int = 8000
    host: str = "127.0.0.1"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
