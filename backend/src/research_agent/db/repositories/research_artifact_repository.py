from uuid import UUID

from sqlalchemy import select

from research_agent.db.repositories.base_repository import BaseRepository
from research_agent.models.research_artifact import ResearchArtifact


class ResearchArtifactRepository(
    BaseRepository[ResearchArtifact]
):
    async def create(
        self,
        artifact: ResearchArtifact,
    ) -> ResearchArtifact:
        """
        ResearchArtifactを作成する

        Args:
            artifact (ResearchArtifact): 作成するResearchArtifactオブジェクト

        Returns:
            ResearchArtifact: 作成されたResearchArtifact
        """
        # ResearchArtifactを作成するためにセッションに追加
        self.session.add(artifact)
        # セッションに追加した後、フラッシュしてオブジェクトを更新
        await self.session.flush()
        await self.session.refresh(artifact)
        # ResearchArtifactの作成が完了したので返す
        return artifact

    async def get_by_id(
        self,
        artifact_id: UUID,
    ) -> ResearchArtifact | None:
        """
        IDからResearchArtifactを取得する

        Args:
            artifact_id (UUID): 取得するResearchArtifactのID

        Returns:
            ResearchArtifact | None: 取得されたResearchArtifact、存在しない場合はNone
        """
        # ResearchArtifactを取得するためのクエリを作成
        stmt = (
            select(ResearchArtifact)
            .where(ResearchArtifact.id == artifact_id)
            .where(ResearchArtifact.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から1件取得して返す、存在しない場合はNone
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        project_id: UUID,
    ) -> list[ResearchArtifact]:
        """
        プロジェクトIDからResearchArtifactの一覧を取得する

        Args:
            project_id (UUID): 取得するResearchArtifactのプロジェクトID

        Returns:
            list[ResearchArtifact]: 取得されたResearchArtifactの一覧
        """
        # ResearchArtifactの一覧を取得するためのクエリを作成
        stmt = (
            select(ResearchArtifact)
            .where(ResearchArtifact.project_id == project_id)
            .where(ResearchArtifact.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から全件取得してリストとして返す
        return list(result.scalars().all())