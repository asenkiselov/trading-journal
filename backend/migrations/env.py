from alembic import context

from app.db import make_engine
from app.settings import Settings

with make_engine(Settings.load()).connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
