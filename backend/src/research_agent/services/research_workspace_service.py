import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from research_agent.models.citation import Citation
from research_agent.models.project import Project
from research_agent.models.research_artifact import ResearchArtifact
from research_agent.models.research_session import ResearchSession
from research_agent.models.source_document import SourceDocument


class WorkspaceReferenceError(ValueError):
    """A workspace entity is missing or belongs to a different project."""


class ResearchWorkspaceService:
    """Create workspace records while enforcing project-scope consistency."""

    async def create_citation(
        self,
        session: AsyncSession,
        *,
        project_id: uuid.UUID,
        research_session_id: uuid.UUID,
        source_document_id: uuid.UUID,
        citation_text: str | None = None,
    ) -> Citation:
        await self._validate_project(session, project_id)
        await self._validate_session_project(
            session,
            project_id=project_id,
            research_session_id=research_session_id,
        )
        await self._validate_source_project(
            session,
            project_id=project_id,
            source_document_id=source_document_id,
        )

        citation = Citation(
            project_id=project_id,
            research_session_id=research_session_id,
            source_document_id=source_document_id,
            citation_text=citation_text,
        )
        session.add(citation)
        await session.flush()
        return citation

    async def create_artifact(
        self,
        session: AsyncSession,
        *,
        project_id: uuid.UUID,
        research_session_id: uuid.UUID,
        artifact_type: str,
        title: str,
        content: str,
    ) -> ResearchArtifact:
        await self._validate_project(session, project_id)
        await self._validate_session_project(
            session,
            project_id=project_id,
            research_session_id=research_session_id,
        )

        artifact = ResearchArtifact(
            project_id=project_id,
            research_session_id=research_session_id,
            artifact_type=artifact_type,
            title=title,
            content=content,
        )
        session.add(artifact)
        await session.flush()
        return artifact

    @staticmethod
    async def _validate_project(
        session: AsyncSession,
        project_id: uuid.UUID,
    ) -> None:
        project = await session.scalar(
            select(Project.id)
            .where(Project.id == project_id)
            .with_for_update()
        )
        if project is None:
            raise WorkspaceReferenceError("Project does not exist")

    @staticmethod
    async def _validate_session_project(
        session: AsyncSession,
        *,
        project_id: uuid.UUID,
        research_session_id: uuid.UUID,
    ) -> None:
        session_project_id = await session.scalar(
            select(ResearchSession.project_id).where(
                ResearchSession.id == research_session_id
            ).with_for_update()
        )
        if session_project_id is None:
            raise WorkspaceReferenceError("Research session does not exist")
        if session_project_id != project_id:
            raise WorkspaceReferenceError(
                "Research session belongs to a different project"
            )

    @staticmethod
    async def _validate_source_project(
        session: AsyncSession,
        *,
        project_id: uuid.UUID,
        source_document_id: uuid.UUID,
    ) -> None:
        source_project_id = await session.scalar(
            select(SourceDocument.project_id).where(
                SourceDocument.id == source_document_id
            ).with_for_update()
        )
        if source_project_id is None:
            raise WorkspaceReferenceError("Source document does not exist")
        if source_project_id != project_id:
            raise WorkspaceReferenceError(
                "Source document belongs to a different project"
            )
