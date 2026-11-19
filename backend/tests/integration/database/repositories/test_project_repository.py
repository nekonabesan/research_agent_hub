
"""
make test TEST_PATH=tests/integration/database/repositories/test_project_repository.py
"""

from uuid import uuid4

import pytest

from research_agent.db.repositories.project_repository import (
    ProjectRepository,
)
from research_agent.models.project import Project


@pytest.mark.asyncio
async def test_create_project(
    db_session,
):
    project_repository = ProjectRepository(db_session)

    project = Project(
        id=uuid4(),
        name="Test Project",
        project_type="research",
        status="active",
    )

    result = await project_repository.create(
        project,
    )

    await db_session.commit()

    assert result.id == project.id
    assert result.name == "Test Project"


@pytest.mark.asyncio
async def test_get_project_by_id(
    db_session,
):
    project_repository = ProjectRepository(
        db_session,
    )

    project = Project(
        id=uuid4(),
        name="Project A",
        project_type="research",
        status="active",
    )

    await project_repository.create(project)

    await db_session.commit()

    loaded = await project_repository.get_by_id(
        project.id,
    )

    assert loaded is not None
    assert loaded.id == project.id