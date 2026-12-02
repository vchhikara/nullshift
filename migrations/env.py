import os

from alembic import context
from sqlalchemy import create_engine

# The migration owner role connects. NS_DB_URL carries the URL, so no secret lives in the repo.
engine = create_engine(os.environ["NS_DB_URL"])
with engine.connect() as connection:
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
