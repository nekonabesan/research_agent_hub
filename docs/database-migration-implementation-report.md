# Research Workspace DB・Migration対応報告書

作成日: 2026-11-16

## 1. 概要

DBモデル、Alembic運用、テストDBの分離、およびCompose設定に対するレビュー指摘を反映した。適用済みRevisionは変更せず、スキーマ変更はforward-onlyの新Revisionで行った。最新のFK除去Revisionは開発DBとテストDBの両方に適用済み。

## 2. 実施内容

### 2.1 モデルとService Layer

- 5つのエンティティモデルのUUID生成を`default=uuid.uuid4`に統一した。
- `created_at`、`updated_at`、`deleted_at`を全テーブルの必須設計とし、Citationモデルにも追加した。`deleted_at`は論理削除前の状態を表すためNULLを許容する。
- `SourceDocument.authors`を複数著者に対応するリスト型に変更した。
- ORMモデルから全ての`ForeignKey`を削除し、関連IDは通常のUUIDカラムとして保持する。metadataとDB schemaの両方にFKがないことを検証するテストを追加した。
- CitationおよびResearchArtifactの作成処理で、Project、ResearchSession、SourceDocument間の所属整合性をService Layerで検証する。参照行の検証時にはロックを利用する。

主なファイル:

- [モデル定義](../backend/src/research_agent/models/)
- [research_workspace_service.py](../backend/src/research_agent/services/research_workspace_service.py)
- [モデル設計README](../backend/src/research_agent/models/README.md)

### 2.2 Alembicと接続先管理

- Alembicの接続先を`DATABASE_URL`に一本化し、`alembic.ini`内の固定URLを廃止した。
- アプリケーション用の`postgresql+asyncpg` URLをAlembicの同期接続用URLに変換する。
- 既適用Revision `73768aed918a`、`ea25d9046650`は編集せず、Citationの監査カラムを追加するRevision `da45fceabcf9`を作成した。
- 既存の7つのFK制約を削除するRevision `f2a6c4179b8d`を追加し、開発DBとテストDBの両方に適用した。
- Migrationテストは`TEST_DATABASE_URL`がホスト`db-test`、DB名`research_agent_test`を指すことを検証する。テストコードから開発DBへ接続できないようにした。

主なファイル:

- [Alembic env.py](../backend/alembic/env.py)
- [Alembic設定](../backend/alembic.ini)
- [da45fceabcf9_add_citation_audit_columns.py](../backend/alembic/versions/da45fceabcf9_add_citation_audit_columns.py)
- [f2a6c4179b8d_remove_foreign_key_constraints.py](../backend/alembic/versions/f2a6c4179b8d_remove_foreign_key_constraints.py)
- [test_migrations.py](../backend/scripts/test_migrations.py)
- [database integration tests](../backend/tests/integration/database/)

### 2.3 Composeと環境設定

- 開発DBと独立したテスト用PostgreSQLを追加した。テストDBはnamed volumeでデータを維持し、ホストポートを公開しない。
- テストrunnerを常駐させ、通常テストは起動済みrunner内でpytestのみ実行する。migration専用テストは別Compose projectの使い捨てDBで実行し、テストDBと分離した。
- 開発DBの公開ポートをlocalhostに限定し、環境変数で設定可能にした。DBパスワードを必須化した。
- 通常のビルド処理では永続volumeを削除しないようにし、データ削除は明示確認が必要な`purge-data`に分離した。
- 実行イメージを確認済みバージョンに固定した。
  - Qdrant: `qdrant/qdrant:v1.20.0`
  - SearXNG: `searxng/searxng:2026.11.13-219b63b20`

主なファイル:

- [開発Compose](../container_arm/docker-compose.yml)
- [テストCompose](../container_arm/docker-compose.test.yml)
- [Makefile](../container_arm/Makefile)
- [テスト用Dockerfile](../container_arm/backend/Dockerfile.test)

### 2.4 依存関係と運用文書

- SQLAlchemyの非同期利用に必要な依存関係を整え、DBテスト時に不足していた`greenlet`を解消した。
- 開発DB・テストDBの接続方法、migration手順、downgrade時の注意点をREADMEに記載した。

主なファイル:

- [pyproject.toml](../backend/pyproject.toml)
- [uv.lock](../backend/uv.lock)
- [backend README](../backend/README.md)

## 3. 検証結果

| 検証 | 結果 |
|---|---|
| 開発DB migration | 成功。Revision `f2a6c4179b8d` (head) |
| テストDB migration | 成功。Revision `f2a6c4179b8d` (head) |
| Alembic schema check | 開発DB・テストDBの両方で差分なし |
| FK制約確認 | 開発DB・テストDBともに0件 |
| `pytest tests/ --ignore=tests/integration/database/repositories` | 成功。23 passed、13 subtests passed |
| Ruff | 変更ファイルで成功 |
| mypy | `source_document.py:46`に既存の`dict`型引数不足エラーを検出。今回の変更箇所外 |
| `git diff --check` | 成功 |

通常テストでは、既存のPydantic class-based configに対するdeprecated warningが1件出力された。今回のDB・migration変更とは無関係のため変更していない。

## 4. 運用上の注意と未実施事項

1. **FK除去Revisionのdowngrade**

   FK除去後に不整合な参照データが追加されている場合、`f2a6c4179b8d`をdowngradeしてFKを再作成すると失敗する可能性がある。データ整合性を確認せずにdowngradeしない。

2. **実データがあるDBでは`downgrade base`を実行しない**

   既存Revisionのdowngradeが`projects.deleted_at`を再びNOT NULLにするため、該当カラムにNULL値を含む実データDBでは失敗する可能性がある。往復検証は空のテストDBに限定する。

3. **永続化機能のAPI接続は別途必要**

   今回追加したService Layerはデータ作成・整合性検証の基盤であり、既存API経路へのDB session・repository接続までを実装したものではない。

## 5. 再実行コマンド

```bash
cd container_arm
docker compose -f docker-compose.test.yml -p research_agent_test up -d db-test test-runner
docker compose -f docker-compose.test.yml -p research_agent_test exec test-runner \
  uv run --locked --no-sync python scripts/upgrade_test_database.py
docker compose -f docker-compose.yml -p research_agent_arm exec api \
  uv run --locked --no-sync alembic upgrade head
docker compose -f docker-compose.test.yml -p research_agent_test exec test-runner \
  uv run --locked --no-sync pytest tests/ --ignore=tests/integration/database/repositories -v
```

Makefileの`test`は起動済みテストrunner内でpytestのみを実行する。チャットのE2Eテストでは、
既存のMCP・LLM等の稼働サービスが必要となる。
