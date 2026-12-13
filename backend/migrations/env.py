from alembic import context

from app.db import make_engine
from app.models import Base
from app.settings import Settings

settings = context.config.attributes.get("settings") or Settings.load()
with make_engine(settings).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
