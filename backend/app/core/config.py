from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from cryptography.fernet import Fernet
from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    APP_NAME: str = "Arthora"
    APP_VERSION: str = "0.1.0"
    APP_ENV: Literal["development", "test", "production", "staging"] = "development"
    AUTH_MAIL_MODE: Literal["local", "smtp"] = "local"
    AUTH_SECRET_KEY: SecretStr | None = None
    AUTH_APP_URL: str = "http://localhost:5173"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_FROM: str = ""
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: SecretStr | None = None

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
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", hide_input_in_errors=True, extra="ignore"
    )

    @model_validator(mode="after")
    def validate_production(self):

        if self.APP_ENV in ("production", "staging") and (
            self.AUTH_MAIL_MODE != "smtp" or not self.AUTH_SECRET_KEY
        ):
            raise ValueError("Hosted authentication requires SMTP and AUTH_SECRET_KEY.")
        url = urlsplit(self.AUTH_APP_URL)
        hosted = self.APP_ENV in ("production", "staging")
        loopback = url.hostname in ("localhost", "127.0.0.1", "::1")
        if (
            not url.hostname
            or url.username is not None
            or url.password is not None
            or url.path not in ("", "/")
            or url.query
            or url.fragment
            or (hosted and loopback)
            or not (url.scheme == "https" or (url.scheme == "http" and loopback and not hosted))
            or url.port == 0
            or any(c in self.AUTH_APP_URL for c in "?#")
            or any(c.isspace() or c in '<>"\\' for c in self.AUTH_APP_URL)
        ):
            raise ValueError("AUTH_APP_URL must be a trusted HTTPS origin or local development origin.")
        if self.AUTH_SECRET_KEY:
            try:
                Fernet(self.AUTH_SECRET_KEY.get_secret_value().encode())
            except ValueError:
                raise ValueError("AUTH_SECRET_KEY must be a valid Fernet key.") from None
        if self.AUTH_MAIL_MODE == "smtp":
            if (
                not self.SMTP_HOST
                or not self.SMTP_FROM
                or bool(self.SMTP_USERNAME) != bool(self.SMTP_PASSWORD)
            ):
                raise ValueError("Configure SMTP sender, server and matching login settings.")
        if self.APP_ENV in ("production", "staging") and not self.DB_SSL:
            raise ValueError("Database TLS is required in production.")

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
