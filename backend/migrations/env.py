from alembic import context

from backend.app.database import DatabaseConfigError, create_database_engine

options = {
    "version_table": "goldwise_alembic_version",
    "version_table_schema": "public",
}

if context.is_offline_mode():
    context.configure(dialect_name="postgresql", literal_binds=True, **options)
    with context.begin_transaction():
        context.run_migrations()
else:
    try:
        engine = create_database_engine()
    except DatabaseConfigError as error:
        raise SystemExit(str(error)) from None
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, **options)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
