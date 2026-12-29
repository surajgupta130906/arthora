"""Read-only local check for the API environment, risk tables and database revision."""
from importlib import import_module


def main():
    for module in ("sqlalchemy", "pymysql", "numpy", "pandas", "scipy", "sklearn"):
        try:
            import_module(module)
        except (ImportError, OSError):
            print(f"Could not load {module}. Check the backend virtual environment and requirements.txt.")
            return 1
    try:
        from app.core.config import settings
        from app.database.engine import engine
    except (ValueError, ImportError, OSError):
        print("Check the backend environment and DB settings.")
        return 1
    from sqlalchemy import inspect, text
    from sqlalchemy.exc import SQLAlchemyError

    def target(config):
        return config.DB_HOST, config.DB_PORT, config.DB_NAME

    print("Prediction libraries loaded.")
    print("API target:", *target(settings))
    try:
        from app.core.migration_config import migration_settings
        if target(migration_settings) != target(settings):
            print("Migration target differs from the API. Check settings before migrating.")
    except (ValueError, ImportError, OSError):
        print("Migration settings not configured. Check them before migrating.")
    try:
        with engine.connect() as connection:
            schema = inspect(connection)
            revision = (connection.scalar(text("SELECT version_num FROM alembic_version"))
                        if schema.has_table("alembic_version") else None)
            print("Database revision:", revision or "unknown")
            tables = ["risk_models", "risk_predictions"]
            missing = [table for table in tables if not schema.has_table(table)]
            if missing:
                print("Missing tables:", ", ".join(missing))
                if len(missing) == 2 and revision == "b5a15e04d701":
                    print("Iteration 4.5 detected. Back up the local database and apply the Iteration 5 migration.")
                else:
                    print("Check the schema and migration history before making changes.")
                return 1
            for table in tables:
                connection.execute(text(f"SELECT id FROM {table} LIMIT 0"))
    except SQLAlchemyError as error:
        code = getattr(getattr(error, "orig", None), "args", ())
        print("Database check failed. MySQL error number:", code[0] if code and isinstance(code[0], int) else "unknown")
        return 1
    print("Both risk tables are readable. This check does not test writes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
