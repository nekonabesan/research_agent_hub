"""
make test TEST_PATH=tests/integration/database/repositories/test_research_artifact_repository.py
"""
import pytest
from uuid import uuid4

from research_agent.db.repositories.research_artifact_repository import (
    ResearchArtifactRepository,
)
from research_agent.db.repositories.base_repository import BaseRepository
from research_agent.models.research_artifact import ResearchArtifact


@pytest.fixture
async def repository_delete_entity(artifact: ResearchArtifact):
    stmt = BaseRepository.delete_statement(ResearchArtifact, artifact.id)
    await artifact._sa_instance_state.session.execute(stmt)
    await artifact._sa_instance_state.session.commit()



@pytest.mark.asyncio
async def test_create_artifact(
    db_session,
):
    research_artifact_repository = ResearchArtifactRepository(
        db_session,
    )

    research_artifact = ResearchArtifact(
        id=uuid4(),
        project_id=uuid4(),
        research_session_id=uuid4(),
        artifact_type="test_type",
        title="Test Title",
        content="Test Content",
    )

    result = await research_artifact_repository.create(
        research_artifact,
    )

    await db_session.commit()

    assert result.id == research_artifact.id

    loaded = await research_artifact_repository.get_by_id(
        research_artifact.id,
    )

    assert loaded is not None
    assert loaded.id == research_artifact.id
    assert loaded.project_id == research_artifact.project_id
    assert loaded.research_session_id == research_artifact.research_session_id
    assert loaded.artifact_type == research_artifact.artifact_type
    assert loaded.title == research_artifact.title
    assert loaded.content == research_artifact.content