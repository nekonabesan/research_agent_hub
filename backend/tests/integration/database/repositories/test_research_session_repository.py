
"""
make test TEST_PATH=tests/integration/database/repositories/test_research_session_repository.py
"""
from uuid import uuid4

import pytest

from research_agent.db.repositories.project_repository import (
    ProjectRepository,
)
from research_agent.db.repositories.research_session_repository import (
    ResearchSessionRepository,
)
from research_agent.models.project import Project
from research_agent.models.research_session import (
    ResearchSession,
)


@pytest.mark.asyncio
async def test_list_by_project(
    db_session,
):
    project_repository = ProjectRepository(
        db_session,
    )

    project = Project(
        id=uuid4(),
        name="Project",
        project_type="research",
        status="active",
    )

    await project_repository.create(project)

    repository = ResearchSessionRepository(
        db_session,
    )

    session = ResearchSession(
        id=uuid4(),
        project_id=project.id,
        query="OpenAlex Query",
    )

    await repository.create(
        session,
    )

    await db_session.commit()

    result = await repository.list_by_project(
        project.id,
    )

    assert len(result) == 1
    assert result[0].id == session.id
    assert result[0].project_id == project.id
    assert result[0].query == "OpenAlex Query"