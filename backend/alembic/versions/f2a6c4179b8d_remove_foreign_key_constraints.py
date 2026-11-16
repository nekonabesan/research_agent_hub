"""remove foreign key constraints

Revision ID: f2a6c4179b8d
Revises: da45fceabcf9
Create Date: 2026-11-16 17:41:00.000000

"""
from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "f2a6c4179b8d"
down_revision: str | None = "da45fceabcf9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "research_sessions_project_id_fkey",
        "research_sessions",
        type_="foreignkey",
    )
    op.drop_constraint(
        "source_documents_project_id_fkey",
        "source_documents",
        type_="foreignkey",
    )
    op.drop_constraint(
        "citations_project_id_fkey",
        "citations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "citations_research_session_id_fkey",
        "citations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "citations_source_document_id_fkey",
        "citations",
        type_="foreignkey",
    )
    op.drop_constraint(
        "research_artifacts_project_id_fkey",
        "research_artifacts",
        type_="foreignkey",
    )
    op.drop_constraint(
        "research_artifacts_research_session_id_fkey",
        "research_artifacts",
        type_="foreignkey",
    )


def downgrade() -> None:
    op.create_foreign_key(
        "research_artifacts_research_session_id_fkey",
        "research_artifacts",
        "research_sessions",
        ["research_session_id"],
        ["id"],
    )
    op.create_foreign_key(
        "research_artifacts_project_id_fkey",
        "research_artifacts",
        "projects",
        ["project_id"],
        ["id"],
    )
    op.create_foreign_key(
        "citations_source_document_id_fkey",
        "citations",
        "source_documents",
        ["source_document_id"],
        ["id"],
    )
    op.create_foreign_key(
        "citations_research_session_id_fkey",
        "citations",
        "research_sessions",
        ["research_session_id"],
        ["id"],
    )
    op.create_foreign_key(
        "citations_project_id_fkey",
        "citations",
        "projects",
        ["project_id"],
        ["id"],
    )
    op.create_foreign_key(
        "source_documents_project_id_fkey",
        "source_documents",
        "projects",
        ["project_id"],
        ["id"],
    )
    op.create_foreign_key(
        "research_sessions_project_id_fkey",
        "research_sessions",
        "projects",
        ["project_id"],
        ["id"],
    )
