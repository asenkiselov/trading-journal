from alembic import context

from app.agents import models as agent_models  # noqa: F401 - registers the tables
from app.backup import models as backup_models  # noqa: F401 - registers the tables
from app.bars import models as bar_models  # noqa: F401 - registers the tables
from app.db import make_engine
from app.importer import models as import_models  # noqa: F401 - registers the tables
from app.journal import models as journal_models  # noqa: F401 - registers the tables
from app.ledger import models as ledger_models  # noqa: F401 - registers the tables
from app.models import Base
from app.plans import models as plan_models  # noqa: F401 - registers the tables
from app.research import models as research_models  # noqa: F401 - registers the tables
from app.rules import models as rules_models  # noqa: F401 - registers the tables
from app.settings import Settings
from app.sync import models as sync_models  # noqa: F401 - registers the tables

settings = context.config.attributes.get("settings") or Settings.load()
with make_engine(settings).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
