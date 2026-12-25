import os

from alembic import context
from sqlalchemy import create_engine, pool

url = os.environ["DATABASE_URL"].replace("postgresql://", "postgresql+psycopg://", 1)

with create_engine(url, poolclass=pool.NullPool).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        # Two releases migrating at once would race for the same tables.
        connection.exec_driver_sql("SELECT pg_advisory_xact_lock(727001)")
        context.run_migrations()
