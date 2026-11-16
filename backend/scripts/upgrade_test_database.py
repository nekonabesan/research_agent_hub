import os

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url


def main() -> None:
    test_url = make_url(os.environ["TEST_DATABASE_URL"])
    if test_url.host != "db-test" or test_url.database != "research_agent_test":
        raise RuntimeError(
            "Test database upgrades must target research_agent_test on db-test"
        )

    os.environ["DATABASE_URL"] = test_url.render_as_string(hide_password=False)
    command.upgrade(Config("alembic.ini"), "head")


if __name__ == "__main__":
    main()
