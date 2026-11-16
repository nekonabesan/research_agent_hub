from uuid import UUID

from sqlalchemy import select

from research_agent.db.repositories.base_repository import BaseRepository
from research_agent.models.citation import Citation


class CitationRepository(
    BaseRepository[Citation]
):
    async def create(
        self,
        citation: Citation,
    ) -> Citation:
        """
        Citationを作成する

        Args:
            citation (Citation): 作成するCitationオブジェクト

        Returns:
            Citation: 作成されたCitation
        """
        # Citationを作成するためにセッションに追加
        self.session.add(citation)
        # セッションに追加した後、フラッシュしてオブジェクトを更新
        await self.session.flush()
        await self.session.refresh(citation)
        # Citationの作成が完了したので返す
        return citation

    async def list_by_project(
        self,
        project_id: UUID,
    ) -> list[Citation]:
        """
        プロジェクトIDからCitationの一覧を取得する

        Args:
            project_id (UUID): 取得するCitationのプロジェクトID

        Returns:
            list[Citation]: 取得されたCitationの一覧
        """
        # Citationの一覧を取得するためのクエリを作成
        stmt = (
            select(Citation)
            .where(Citation.project_id == project_id)
            .where(Citation.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から全件取得してリストとして返す
        return list(result.scalars().all())