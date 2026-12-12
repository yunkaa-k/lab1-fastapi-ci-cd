from logging import basicConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.database import Base
from app.settings import database_url

basicConfig(level="INFO")
url = database_url()
if url is None:
    raise RuntimeError("Set DATABASE_URL or the POSTGRES_* connection settings")

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
