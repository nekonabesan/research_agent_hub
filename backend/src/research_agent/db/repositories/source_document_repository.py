from uuid import UUID

from sqlalchemy import select

from research_agent.db.repositories.base_repository import BaseRepository
from research_agent.models.source_document import SourceDocument


class SourceDocumentRepository(
    BaseRepository[SourceDocument]
):
    async def create(
        self,
        document: SourceDocument,
    ) -> SourceDocument:

        self.session.add(document)

        await self.session.flush()
        await self.session.refresh(document)

        return document

    async def get_by_id(
        self,
        document_id: UUID,
    ) -> SourceDocument | None:

        stmt = (
            select(SourceDocument)
            .where(SourceDocument.id == document_id)
            .where(SourceDocument.deleted_at.is_(None))
        )

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def find_by_doi(
        self,
        doi: str,
    ) -> SourceDocument | None:
        """
        DOIからSourceDocumentを取得する

        Args:
            doi (str): 取得するSourceDocumentのDOI

        Returns:
            SourceDocument | None: 取得されたSourceDocument、存在しない場合はNone
        """
        # DOIからSourceDocumentを取得するためのクエリを作成
        stmt = (
            select(SourceDocument)
            .where(SourceDocument.doi == doi)
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から1件取得、存在しない場合はNoneを返す
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        project_id: UUID,
    ) -> list[SourceDocument]:
        """
        プロジェクトIDからSourceDocumentの一覧を取得する

        Args:
            project_id (UUID): 取得するSourceDocumentのプロジェクトID

        Returns:
            list[SourceDocument]: 取得されたSourceDocumentの一覧
        """
        # SourceDocumentの一覧を取得するためのクエリを作成
        stmt = (
            select(SourceDocument)
            .where(SourceDocument.project_id == project_id)
            .where(SourceDocument.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から全件取得してリストとして返す
        return list(result.scalars().all())