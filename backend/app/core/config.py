from pathlib import Path
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):

    APP_NAME: str = "Arthora"
    APP_VERSION: str = "0.1.0"
    APP_ENV: str = "development"

    # Optional, operator-managed India connection. Never accepted from browser requests.
    ZOHO_WORKSPACE_ID: int | None = None
    ZOHO_ACCOUNT_ID: int | None = None
    ZOHO_ORGANIZATION_ID: str = ""
    ZOHO_BANK_ID: str = ""
    ZOHO_ACCESS_TOKEN: SecretStr | None = None
    ZOHO_CONNECTIONS: SecretStr | None = None
    ZOHO_CLIENT_ID: SecretStr | None = None
    ZOHO_CLIENT_SECRET: SecretStr | None = None

    DB_HOST: str = "localhost"
    DB_PORT: int = 3306
    DB_NAME: str
    DB_USER: str
    DB_PASSWORD: SecretStr

    DB_SSL: bool = False
    DB_SSL_CA: str | None = None

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @model_validator(mode="after")
    def validate_production(self):

        if self.APP_ENV == "production" and not self.DB_SSL:
            raise ValueError(
                "Database TLS is required in production."
            )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
