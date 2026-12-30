from alembic import context

from dealerdefense import models  # noqa: F401
from dealerdefense.core.db import Base, get_engine

config = context.config


def run() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _migrate(connection)
        return
    with get_engine().connect() as conn:
        _migrate(conn)
        conn.commit()


def _migrate(conn) -> None:
    context.configure(connection=conn, target_metadata=Base.metadata, compare_type=True, transactional_ddl=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported")
run()
