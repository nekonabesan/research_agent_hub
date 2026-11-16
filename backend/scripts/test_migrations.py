import os

from alembic.config import Config
from sqlalchemy.engine import make_url

from alembic import command

test_url = make_url(os.environ["TEST_DATABASE_URL"])
if test_url.host != "db-test" or test_url.database != "research_agent_test":
    raise RuntimeError(
        "Migration tests must use the isolated research_agent_test database on db-test"
    )

os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
config = Config("alembic.ini")

command.upgrade(config, "head")
command.downgrade(config, "base")
command.upgrade(config, "head")
command.check(config)
