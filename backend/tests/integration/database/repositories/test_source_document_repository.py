
"""
docker-compose -f docker-compose.test.yml \
-p research_agent_test \
exec db-test \
psql -U postgres -d research_agent_test \
-c "SELECT id, doi, title FROM source_documents WHERE doi = '10.1000/test';"


docker-compose -f docker-compose.test.yml \
-p research_agent_test \
exec db-test \
psql -U postgres -d research_agent_test \
-c "DELETE FROM source_documents WHERE doi = '10.1000/test';"


make test TEST_PATH=tests/integration/database/repositories/test_source_document_repository.py
"""

from uuid import uuid4

import pytest

from research_agent.db.repositories.project_repository import (
    ProjectRepository,
)
from research_agent.db.repositories.source_document_repository import (
    SourceDocumentRepository,
)
from research_agent.models.project import Project
from research_agent.models.source_document import (
    SourceDocument,
)


@pytest.mark.asyncio
async def test_find_by_doi(
    db_session,
):
    project_repository = ProjectRepository(
        db_session,
    )

    project = Project(
        id=uuid4(),
        name="Research",
        project_type="research",
        status="active",
    )

    await project_repository.create(project)

    repository = SourceDocumentRepository(
        db_session,
    )

    document = SourceDocument(
        id=uuid4(),
        project_id=project.id,
        title="Sample Paper",
        source_type="paper",
        provider="openalex",
        doi="10.1000/test",
    )

    await repository.create(
        document,
    )

    await db_session.commit()

    loaded = await repository.find_by_doi(
        "10.1000/test",
    )

    assert loaded is not None
    assert loaded.title == "Sample Paper"