from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncEngine

from tgbot.data.config import PROJECT_ROOT


def _check_schema(connection: Connection) -> None:
    expected = ScriptDirectory.from_config(Config(str(PROJECT_ROOT / "alembic.ini"))).get_heads()
    current = MigrationContext.configure(connection).get_current_heads()
    if set(current) != set(expected):
        raise RuntimeError(
            "The database schema is out of date. Run python -m alembic upgrade head."
        )


async def require_current_schema(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        await connection.run_sync(_check_schema)
