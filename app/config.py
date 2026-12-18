from pathlib import Path

from pydantic import AnyHttpUrl, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr | None = None
    db_password_file: Path | None = None
    calendar_base_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:9000")
    cleanup_interval: float = Field(default=5, gt=0)

    def connection_url(self) -> str | URL:
        if self.database_url:
            return self.database_url.get_secret_value()
        if self.db_password_file:
            return URL.create(
                "postgresql+asyncpg",
                username="booking",
                password=self.db_password_file.read_text().strip(),
                host="db",
                database="booking",
            )
        raise ValueError("Укажите DATABASE_URL или DB_PASSWORD_FILE")
