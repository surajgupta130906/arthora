from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict
)


BASE_DIR = Path(__file__).resolve().parents[2]


class MigrationSettings(BaseSettings):

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: SecretStr

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env.migration",
        env_file_encoding="utf-8",
        extra="ignore"
    )


migration_settings = MigrationSettings()