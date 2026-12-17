import ssl
import certifi

from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from app.core.config import settings


database_url = URL.create(
    drivername="mysql+pymysql",
    username=settings.DB_USER,
    password=settings.DB_PASSWORD.get_secret_value(),
    host=settings.DB_HOST,
    port=settings.DB_PORT,
    database=settings.DB_NAME,
    query={"charset": "utf8mb4"}
)


connect_args = {
    "connect_timeout": 10,
}


if settings.DB_SSL:

    ssl_context = ssl.create_default_context(
        cafile=settings.DB_SSL_CA or certifi.where()
    )

    ssl_context.check_hostname = True
    ssl_context.verify_mode = ssl.CERT_REQUIRED
    ssl_context.minimum_version = ssl.TLSVersion.TLSv1_2

    connect_args["ssl"] = ssl_context


engine = create_engine(
    database_url,

    pool_size=3,
    max_overflow=2,

    pool_timeout=30,
    pool_recycle=1800,
    pool_pre_ping=True,

    connect_args=connect_args,

    echo=False
)