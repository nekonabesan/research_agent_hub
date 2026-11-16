import uuid

import pytest
from sqlalchemy import func, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from research_agent.db.base import Base
from research_agent.models import (
    Citation,
    Project,
    ResearchArtifact,
    ResearchSession,
    SourceDocument,
)
from research_agent.services.research_workspace_service import (
    ResearchWorkspaceService,
    WorkspaceReferenceError,
)


def test_all_application_tables_have_audit_columns() -> None:
    audit_columns = {"created_at", "updated_at", "deleted_at"}

    for table in Base.metadata.tables.values():
        assert audit_columns <= set(table.columns.keys()), table.name


def test_application_tables_have_no_foreign_key_constraints() -> None:
    for table in Base.metadata.tables.values():
        assert not table.foreign_key_constraints, table.name


@pytest.mark.asyncio
async def test_database_tables_have_no_foreign_key_constraints(
    db_session: AsyncSession,
) -> None:
    connection = await db_session.connection()
    foreign_keys = await connection.run_sync(
        lambda sync_connection: {
            table_name: inspect(sync_connection).get_foreign_keys(table_name)
            for table_name in Base.metadata.tables
        }
    )

    assert not {table_name: constraints for table_name, constraints in foreign_keys.items() if constraints}


@pytest.mark.asyncio
async def test_workspace_models_generate_uuids_and_store_author_lists(
    db_session: AsyncSession,
) -> None:
    project = Project(name="test project")
    db_session.add(project)
    await db_session.flush()

    research_session = ResearchSession(project_id=project.id, query="test query")
    source_document = SourceDocument(
        project_id=project.id,
        source_type="paper",
        provider="manual",
        title="test source",
        authors=[{"name": "Author A"}, {"name": "Author B"}],
    )
    db_session.add_all([research_session, source_document])
    await db_session.flush()

    citation = await ResearchWorkspaceService().create_citation(
        db_session,
        project_id=project.id,
        research_session_id=research_session.id,
        source_document_id=source_document.id,
        citation_text="test citation",
    )
    artifact = await ResearchWorkspaceService().create_artifact(
        db_session,
        project_id=project.id,
        research_session_id=research_session.id,
        artifact_type="memo",
        title="test artifact",
        content="test content",
    )
    await db_session.flush()

    for entity in (project, research_session, source_document, citation, artifact):
        assert isinstance(entity.id, uuid.UUID)
        assert entity.created_at is not None
        assert entity.updated_at is not None
        assert entity.deleted_at is None

    assert source_document.authors == [{"name": "Author A"}, {"name": "Author B"}]


@pytest.mark.asyncio
async def test_workspace_service_rejects_cross_project_references(
    db_session: AsyncSession,
) -> None:
    project_a = Project(name="project A")
    project_b = Project(name="project B")
    db_session.add_all([project_a, project_b])
    await db_session.flush()

    session_a = ResearchSession(project_id=project_a.id, query="query A")
    source_a = SourceDocument(
        project_id=project_a.id,
        source_type="paper",
        provider="manual",
        title="source A",
    )
    source_b = SourceDocument(
        project_id=project_b.id,
        source_type="paper",
        provider="manual",
        title="source B",
    )
    db_session.add_all([session_a, source_a, source_b])
    await db_session.flush()

    citation_count_before = await db_session.scalar(select(func.count(Citation.id)))
    artifact_count_before = await db_session.scalar(select(func.count(ResearchArtifact.id)))
    service = ResearchWorkspaceService()
    with pytest.raises(WorkspaceReferenceError, match="different project"):
        await service.create_citation(
            db_session,
            project_id=project_a.id,
            research_session_id=session_a.id,
            source_document_id=source_b.id,
        )

    with pytest.raises(WorkspaceReferenceError, match="different project"):
        await service.create_artifact(
            db_session,
            project_id=project_b.id,
            research_session_id=session_a.id,
            artifact_type="memo",
            title="invalid",
            content="invalid",
        )

    citation_count = await db_session.scalar(select(func.count(Citation.id)))
    artifact_count = await db_session.scalar(select(func.count(ResearchArtifact.id)))
    assert citation_count == citation_count_before
    assert artifact_count == artifact_count_before
