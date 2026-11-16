
"""
make test TEST_PATH=tests/integration/database/repositories/test_citation_repository.py
"""
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from research_agent.db.repositories.citation_repository import (
    CitationRepository,
)
from research_agent.db.repositories.project_repository import (
    ProjectRepository,
)
from research_agent.db.repositories.research_session_repository import (
    ResearchSessionRepository,
)
from research_agent.db.repositories.source_document_repository import (
    SourceDocumentRepository,
)
from research_agent.models.citation import Citation
from research_agent.models.project import Project
from research_agent.models.research_session import (
    ResearchSession,
)
from research_agent.models.source_document import (
    SourceDocument,
)


@pytest.mark.asyncio
async def test_create_citation(
    db_session: AsyncSession,
):
    project_repository = ProjectRepository(db_session)
    session_repository = ResearchSessionRepository(db_session)
    document_repository = SourceDocumentRepository(db_session)
    citation_repository = CitationRepository(db_session)

    project = Project(
        id=uuid4(),
        name="Citation Test Project",
        project_type="research",
        status="active",
    )
    await project_repository.create(project)

    research_session = ResearchSession(
        id=uuid4(),
        project_id=project.id,
        query="Citation Query",
    )
    await session_repository.create(research_session)

    source_document = SourceDocument(
        id=uuid4(),
        project_id=project.id,
        title="Citation Source",
        source_type="paper",
        provider="openalex",
        doi="10.1000/citation-test",
    )
    await document_repository.create(source_document)

    citation = Citation(
        id=uuid4(),
        project_id=project.id,
        research_session_id=research_session.id,
        source_document_id=source_document.id,
        citation_text="Citation Test",
    )
    result = await citation_repository.create(citation)

    await db_session.commit()

    assert result.id == citation.id

    loaded = await citation_repository.list_by_project(project.id)
    assert len(loaded) == 1
    assert loaded[0].id == citation.id
