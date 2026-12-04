# LangGraph / PostgreSQL Checkpoint 導入記録

## 概要

backendのチャット補完処理にLangGraphとPostgreSQL Checkpointerを段階導入しました。

現時点のグラフは既存の補完処理を永続スレッド上で実行する互換ラップです。

```text
START -> execute_completion -> END
```

サブエージェント、スーパーバイザー、研究／検索サブエージェントへの分割は実装済みではありません。
現行のLLMとMCPツール呼び出しループは、[completion_service.py](../backend/src/research_agent/services/completion_service.py)で従来通り実行されます。

## 新規に導入したパッケージ

[backend/pyproject.toml](../backend/pyproject.toml)へ以下を追加し、[backend/uv.lock](../backend/uv.lock)を更新しました。

| パッケージ | 用途 |
|---|---|
| `langgraph` | Stateful Agent Graph、ノード、エッジ、スレッド、ストリーミングのオーケストレーション |
| `langgraph-checkpoint-postgres` | PostgreSQLバックエンドのLangGraph Checkpointer |

導入時点の直接指定バージョンは次の通りです。

```toml
"langgraph>=1.2.24",
"langgraph-checkpoint-postgres>=3.2.1",
```

PostgreSQL CheckpointerはPsycopg 3で動作します。既存のSQLAlchemy接続は`postgresql+asyncpg://`を使用するため、
[checkpointer.py](../backend/src/research_agent/agents/checkpointer.py)でCheckpointer用に
`postgresql+asyncpg://`または`postgresql+psycopg://`を標準の`postgresql://`へ変換します。

## コンテナ定義の修正

### Dockerfile

[container_arm/backend/Dockerfile](../container_arm/backend/Dockerfile)から、固定値として設定していた
`ENV LANGGRAPH_STRICT_MSGPACK=true`を削除しました。

厳格なMessagePack復元設定はコンテナ環境変数ではなく、PydanticのSettings経由で読み込みます。

### docker-compose.yml

[container_arm/docker-compose.yml](../container_arm/docker-compose.yml)の`api`環境へ以下を追加しました。

```yaml
LANGGRAPH_ENABLED: ${LANGGRAPH_ENABLED:-true}
```

既存の設定は次の通りです。

```yaml
DATABASE_URL: "${DATABASE_URL:-postgresql+asyncpg://${POSTGRES_USER}:${POSTGRES_PASSWORD}@db:5432/${POSTGRES_DB}}"
LANGGRAPH_STRICT_MSGPACK: ${LANGGRAPH_STRICT_MSGPACK:-true}
LANGGRAPH_ENABLED: ${LANGGRAPH_ENABLED:-true}
```

### .env

[container_arm/.env](../container_arm/.env)に以下を追加しました。

```dotenv
LANGGRAPH_STRICT_MSGPACK=true
LANGGRAPH_ENABLED=true
```

この設定は次の経路で読み込まれます。

```text
container_arm/.env
  -> docker-compose.yml environment
  -> backend Settings
  -> LangGraph Checkpointer初期化
```

## 改修方針

1. 既存のOpenAI互換API、Ollama、MCPクライアント、SSE、tool call再開契約を維持する。
2. LangGraphは最初に既存補完処理の実行ラップとして導入する。
3. 状態は辞書へ正規化し、Pydanticモデルや例外オブジェクトを直接チェックポイントへ保存しない。
4. CheckpointerにはPostgreSQLを使用し、既存の`DATABASE_URL`を利用する。
5. LangGraphの厳格なMessagePack復元を既定で有効にする。
6. スレッド単位で会話実行状態を保存し、後続リクエストから復元できるようにする。
7. サブエージェント分割は後続フェーズとし、現段階では単一ノードへ既存処理を委譲する。
8. LangGraph無効時やテスト時には既存の直接補完ループへフォールバックできる互換構造を維持する。

PostgreSQL Checkpointerのテーブルは`AsyncPostgresSaver.setup()`で初期化します。
テストでは専用の`db-test`・`research_agent_test`のみを使用します。

## Requestインターフェース

LangGraphグラフを実行する公開エンドポイントは次の1つです。

```text
POST /v1/chat/completions
```

専用のLangGraphエンドポイントは追加していません。

スレッド継続には任意のヘッダーを指定できます。

```text
X-LangGraph-Thread-ID: research-mpc-1
```

ヘッダーを省略した場合は、リクエストごとにサーバーが新しいスレッドIDを生成します。

```bash
curl http://localhost:8001/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "X-LangGraph-Thread-ID: research-mpc-1" \
  -d '{
    "model": "qwen3:latest",
    "messages": [
      {
        "role": "user",
        "content": "Model predictive control of legged and humanoid robots のアルゴリズムを数式レベルで説明してください。論文本文を参照してください。"
      }
    ]
  }'
```

実行時のスレッド設定は次の形式です。

```python
config = {
    "configurable": {
        "thread_id": "research-mpc-1"
    }
}
```

## 改修対象ファイル

### 設定

- [backend/src/research_agent/config/settings.py](../backend/src/research_agent/config/settings.py)
  - `database_url`
  - `langgraph_enabled`
  - `langgraph_checkpoint_schema`
  - `langgraph_strict_msgpack`

### アプリケーションライフサイクル

- [backend/src/research_agent/main.py](../backend/src/research_agent/main.py)
  - FastAPIの`lifespan`を追加
  - 起動時にPostgreSQL Checkpointerを生成
  - Checkpointerを`CompletionService`へ接続
  - 終了時にCheckpointerコンテキストをクローズ

### チャットAPI

- [backend/src/research_agent/api/chat.py](../backend/src/research_agent/api/chat.py)
  - `Request`を追加
  - `X-LangGraph-Thread-ID`を取得
  - ヘッダー未指定時はサーバー生成スレッドIDを使用
  - LangGraph有効時はグラフイベントへ変換して既存レスポンス形式へ渡す

### 補完処理

- [backend/src/research_agent/services/completion_service.py](../backend/src/research_agent/services/completion_service.py)
  - CheckpointerからLangGraphグラフを構築
  - `execute_graph()`を追加
  - グラフ状態と既存`CompletionEvent`を相互変換
  - LangGraph無効時は既存の`complete()`へフォールバック

## 新規実装

### LangGraph Checkpointer

[backend/src/research_agent/agents/checkpointer.py](../backend/src/research_agent/agents/checkpointer.py)

- asyncpg接続URLからPsycopg接続URLへの変換
- `AsyncPostgresSaver.from_conn_string()`による接続
- `await saver.setup()`によるテーブル初期化
- application lifespanとのコンテキスト管理
- 厳格なMessagePack復元設定の適用

### LangGraph状態とグラフ

[backend/src/research_agent/agents/graph.py](../backend/src/research_agent/agents/graph.py)

状態スキーマ:

```python
class ResearchGraphState(TypedDict):
    request: dict[str, object]
    events: list[dict[str, object]]
    error: dict[str, object] | None
```

グラフ構成:

```python
graph = StateGraph(ResearchGraphState)
graph.add_node("execute_completion", execute)
graph.add_edge(START, "execute_completion")
graph.add_edge("execute_completion", END)
graph.compile(checkpointer=saver)
```

エラー時は例外本文ではなく例外型または構造化された`ChatFailure`情報のみを状態へ保存します。

### パッケージ

- [backend/pyproject.toml](../backend/pyproject.toml)
- [backend/uv.lock](../backend/uv.lock)

## 実施したテスト

### 単体テスト

追加したファイル:

- [backend/tests/unit/agent/test_checkpointer.py](../backend/tests/unit/agent/test_checkpointer.py)
- [backend/tests/unit/agent/test_graph.py](../backend/tests/unit/agent/test_graph.py)

テスト内容:

- asyncpg接続URLをPsycopg形式へ変換
- psycopg接続URLを正規化
- 標準PostgreSQL URLを維持
- `InMemorySaver`で補完イベントを返す
- 例外本文をチェックポイントへ保存せず型名へ正規化
- 同一スレッドで保存状態を復元
- `execute_graph()`へスレッドIDが渡される
- グラフ結果を既存`CompletionEvent`へ変換

既存の補完サービステストも併せて実行し、既存ループとの互換性を確認しました。

実行結果:

```text
LangGraph unit tests + completion unit tests: 9 passed
```

### 結合テスト

追加したファイル:

- [backend/tests/integration/database/test_langgraph_checkpointer.py](../backend/tests/integration/database/test_langgraph_checkpointer.py)

テスト内容:

- `TEST_DATABASE_URL`が専用テストDBを指していることを検証
- `AsyncPostgresSaver`へ接続
- `setup()`でチェックポイントテーブルを初期化
- LangGraphスレッドへ状態を保存
- 同一スレッド設定で保存済み状態を復元
- 保存したイベント内容と復元値を照合

実行環境:

```text
postgresql+asyncpg://postgres:postgres@db-test:5432/research_agent_test
```

実行結果:

```text
PostgreSQL Checkpointer integration test: 1 passed
```

テスト用DBは検証後に停止しました。

### コンテナ・稼働確認

- backendイメージを再ビルド
- backendコンテナを再作成
- コンテナ内のLangGraph importを確認
- `AsyncPostgresSaver` importを確認
- Pydantic設定から`langgraph_enabled=True`と`langgraph_strict_msgpack=True`を確認
- `/health`が正常応答することを確認
- 実際の`/v1/chat/completions`へリクエストを送り回答を取得

稼働確認結果:

```text
GET /health -> {"status":"ok"}
POST /v1/chat/completions -> 200 応答
```

## 現時点の制約

- サブエージェントは未実装
- スーパーバイザーによるルーティングは未実装
- グラフは単一の`execute_completion`ノード
- ツール分岐とツール選択は引き続き既存のOllama／CompletionServiceループが担当
- 現在のthread headerは任意実装であり、認証ユーザーとの紐付けは未実装
- チェックポイント保持期間や削除ジョブは未実装
