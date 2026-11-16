from uuid import UUID

from sqlalchemy import select

from research_agent.db.repositories.base_repository import BaseRepository
from research_agent.models.research_session import ResearchSession


class ResearchSessionRepository(
    BaseRepository[ResearchSession]
):
    async def create(
        self,
        session_obj: ResearchSession,
    ) -> ResearchSession:

        self.session.add(session_obj)

        await self.session.flush()
        await self.session.refresh(session_obj)

        return session_obj

    async def get_by_id(
        self,
        session_id: UUID,
    ) -> ResearchSession | None:
        """
        ResearchSessionを取得する

        Args:
            session_id (UUID): 取得するResearchSessionのID

        Returns:
            ResearchSession: 作成されたResearchSession
        """
        # ResearchSessionを取得するためのクエリを作成
        stmt = (
            select(ResearchSession)
            .where(ResearchSession.id == session_id)
            .where(ResearchSession.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から1件取得、存在しない場合はNoneを返す
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        project_id: UUID,
    ) -> list[ResearchSession]:
        """
        プロジェクトIDからResearchSessionの一覧を取得する

        Args:
            project_id (UUID): 取得するResearchSessionのプロジェクトID

        Returns:
            list[ResearchSession]: 取得されたResearchSessionの一覧
        """
        # ResearchSessionの一覧を取得するためのクエリを作成
        stmt = (
            select(ResearchSession)
            .where(ResearchSession.project_id == project_id)
            .where(ResearchSession.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から全件取得してリストとして返す
        return list(result.scalars().all())