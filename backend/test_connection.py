from sqlalchemy import text

from app.database.engine import engine


with engine.connect() as connection:

    result = connection.execute(
        text("SELECT VERSION()")
    )

    print("MySQL version:", result.scalar())

    result = connection.execute(
        text("SELECT DATABASE()")
    )

    print("Connected database:", result.scalar())

    result = connection.execute(
        text("SELECT CURRENT_USER()")
    )

    print("Authenticated user:", result.scalar())