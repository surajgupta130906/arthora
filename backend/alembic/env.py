import ssl
import certifi

from logging.config import fileConfig

from sqlalchemy import create_engine, pool
from sqlalchemy.engine import URL

from alembic import context

from app.core.migration_config import migration_settings
from app.database.base import Base

from app.modules.auth.models import User, AuthSession

from app.modules.organizations.models import (
    Organization,
    Membership
)

from app.modules.finance.models import (
    FinancialAccount,
    Transaction,
    ExpectedPayment
)

from app.modules.budgets.models import BudgetItem
from app.modules.accounting.models import StatementLink
from app.modules.intelligence.models import RiskModel, RiskPrediction


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)


target_metadata = Base.metadata


database_url = URL.create(
    drivername="mysql+pymysql",
    username=migration_settings.DB_USER,
    password=migration_settings.DB_PASSWORD.get_secret_value(),
    host=migration_settings.DB_HOST,
    port=migration_settings.DB_PORT,
    database=migration_settings.DB_NAME,
    query={"charset": "utf8mb4"}
)


connect_args = {
    "connect_timeout": 15
}


if migration_settings.DB_SSL:

    ssl_context = ssl.create_default_context(
        cafile=(
            migration_settings.DB_SSL_CA
            or certifi.where()
        )
    )

    ssl_context.check_hostname = True
    ssl_context.verify_mode = ssl.CERT_REQUIRED
    ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2

    connect_args["ssl"] = ssl_context


def run_migrations_offline():

    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():

    connectable = create_engine(
        database_url,
        poolclass=pool.NullPool,
        connect_args=connect_args
    )

    try:
        with connectable.connect() as connection:

            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True
            )

            with context.begin_transaction():
                context.run_migrations()

    finally:
        connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
