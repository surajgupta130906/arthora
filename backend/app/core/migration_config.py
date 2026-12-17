import os
from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import (
    BaseSettings,
    SettingsConfigDict
)


BASE_DIR = Path(__file__).resolve().parents[2]

MIGRATION_TARGET = os.getenv("MIGRATION_TARGET", "local")

if MIGRATION_TARGET not in {"local", "cloud"}:
    raise ValueError("Invalid migration target.")

ENV_FILE = (
    ".env.migration.cloud"
    if MIGRATION_TARGET == "cloud"
    else ".env.migration"
)


class MigrationSettings(BaseSettings):

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: SecretStr

    DB_SSL: bool = False
    DB_SSL_CA: str | None = None

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ENV_FILE,
        env_file_encoding="utf-8",
        env_prefix="MIGRATION_",
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_target(self):

        if MIGRATION_TARGET == "cloud":

            if not self.DB_SSL:
                raise ValueError(
                    "Cloud migrations require TLS."
                )

            if self.DB_HOST in {
                "localhost", "127.0.0.1", "::1"
            }:
                raise ValueError(
                    "Invalid cloud database host."
                )

        return self


migration_settings = MigrationSettings()