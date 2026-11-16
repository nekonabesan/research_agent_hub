from uuid import UUID

from sqlalchemy import select

from research_agent.db.repositories.base_repository import BaseRepository
from research_agent.models.project import Project


class ProjectRepository(
    BaseRepository[Project]
):
    async def create(
        self,
        project: Project,
    ) -> Project:
        """
        プロジェクトを作成する

        Args:
            project (Project): 作成するプロジェクト

        Returns:
            Project: 作成されたプロジェクト
        """
        # プロジェクトをセッションに追加して保存
        self.session.add(project)
        # コミットは呼び出し元で行う
        await self.session.flush()
        # コミットは呼び出し元で行う
        await self.session.refresh(project)

        return project

    async def get_by_id(
        self,
        project_id: UUID,
    ) -> Project | None:
        """
        プロジェクトIDからプロジェクトを取得する

        Args:
            project_id (UUID): 取得するプロジェクトのID

        Returns:
            Project | None: 取得されたプロジェクト、存在しない場合はNone
        """
        # プロジェクトIDからプロジェクトを取得するためのクエリを作成
        stmt = (
            select(Project)
            .where(Project.id == project_id)
            .where(Project.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から1件取得、存在しない場合はNoneを返す
        return result.scalar_one_or_none()

    async def list_active(
        self,
    ) -> list[Project]:
        """
        アクティブなプロジェクトの一覧を取得する

        Returns:
            list[Project]: アクティブなプロジェクトの一覧
        """
        # アクティブなプロジェクトを取得するためのクエリを作成
        stmt = (
            select(Project)
            .where(Project.deleted_at.is_(None))
        )
        # クエリを実行して結果を取得
        result = await self.session.execute(stmt)
        # 結果から全件取得してリストとして返す
        return list(result.scalars().all())

    async def soft_delete(
        self,
        project: Project,
    ) -> None:
        """
        プロジェクトをソフト削除する

        Args:
            project (Project): ソフト削除するプロジェクト

        Returns:
            None
        """
        # プロジェクトをセッションに追加して保存
        self.session.add(project)
        # 
        await self.session.flush()