# Research Agent Hub

## チャットとWeb検索

`POST /chat` は `{"message": "..."}` を受け取り、Ollamaが必要と判断した場合に
MCPの `websearch` を実行します。検索結果を参考情報としてLLMに渡し、出典URL付きの
回答を生成します。今回LLMに公開するMCPツールは `websearch` のみです。

成功時はHTTP 200と `{"response": "...", "status": "success", "error": null}` を返します。
LLM・MCP・検索の障害時はHTTP 502、503または504と、次の形式のJSONを返します。
検索失敗を隠してLLMの知識だけで回答するフォールバックは行いません。

```json
{
  "response": "Web検索がタイムアウトしました。",
  "status": "error",
  "error": {"code": "search_timeout", "message": "Web検索がタイムアウトしました。", "retryable": true}
}
```

空のメッセージなど入力検証に失敗した場合はFastAPIのHTTP 422を返します。
一度のチャットでの検索呼び出しは最大3回です。検索結果は未検証の外部データとして
扱うようLLMに指示しますが、モデルによる回答内容の正確性は保証できません。

### 設定

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `LLM_HOST` | 必須 | OllamaのURL |
| `LLM_MODEL` | 必須 | ツール呼び出しに対応したモデル名 |
| `LLM_TIMEOUT_SECONDS` | `120` | 1回のLLM応答の最大待ち時間 |
| `MCP_URL` | `http://mcp:9000/mcp` | APIコンテナから見たMCPのURL |
| `MCP_TIMEOUT_SECONDS` | `20` | 1回のMCP接続・操作の最大待ち時間 |
| `QDRANT_URL`、`LOG_LEVEL` | 必須 | 既存のアプリケーション設定 |
| `DATABASE_URL` | Composeから生成 | Alembicとアプリケーションが使う唯一のDB接続URL |
| `TEST_DATABASE_URL` | `research_agent_test`へのURL | テスト専用ComposeのPostgreSQL接続先。開発DBのURLは禁止 |

コンテナ外からバックエンドを起動する場合は、`MCP_URL` を
`http://localhost:9000/mcp` など到達可能なアドレスに変更してください。
MCPの検索タイムアウトよりもバックエンドのMCPタイムアウトを長く設定すると、
検索側の構造化エラーを受け取れます。MCPが利用できない場合、検索可能なツールを
提示できないため、検索不要のチャットも含めて明示的にエラーを返します。

既定のDDGSでは検索クエリが外部検索サービスに送信されます。機密情報を含む
クエリの送信に注意してください。MCP側の設定は[こちら](../mcp/README.md)を参照してください。

### Redisと追加ライブラリ

ComposeにはRedisを追加しています。Composeネットワーク内からは `redis://redis:6379/0`
で接続でき、ホスト側へのポート公開はありません。データ用のnamed volumeを使用しますが、
Redisの既定のスナップショット方式では直近の変更が障害時に失われる可能性があります。
この構成には認証がないため、信頼できるネットワーク内で利用してください。

Redisクライアント、arq、PDF・HTML処理、BibTeX処理の依存関係は利用可能です。
タスクキュー、キャッシュ、セッション管理、文献処理自体はまだ実装していません。

### DBマイグレーションとテスト

Alembicは `DATABASE_URL` から接続先を取得します。ComposeのAPIサービスでは
`POSTGRES_*` 設定からURLを生成します。独自のDB認証情報やURLを使う場合は
`container_arm/.env` で `DATABASE_URL` を明示し、認証情報にURL予約文字がある場合は
ユーザー名とパスワードをURLエンコードしてください。

```bash
cd container_arm
docker compose -f docker-compose.test.yml -p research_agent_test up -d db-test test-runner
docker compose -f docker-compose.test.yml -p research_agent_test exec test-runner \
  uv run --locked --no-sync python scripts/upgrade_test_database.py
make test
make test TEST_PATH=tests/integration/database
make test TEST_PATH=tests/integration/database/repositories/test_project_repository.py
```

テスト用Composeは開発DBと別のPostgreSQLを起動し、テストDBのnamed volumeを維持します。
Makefileの `test` は起動済みrunnerでpytestのみを実行し、`TEST_PATH` を省略すると
`tests/` 全体、指定するとそのディレクトリまたは単一ファイルが対象になります。
DB起動・停止・リセットは `docker compose` で直接操作してください。

`TEST_DATABASE_URL` は `db-test` 上の `research_agent_test` を指します。DBテストと
`upgrade_test_database.py` は接続先を検証し、それ以外の接続先を拒否します。モデルや
Alembic revisionを変更した場合のみ、上記のupgradeコマンドを実行してください。
停止時は `docker compose -f docker-compose.test.yml -p research_agent_test stop db-test`
を使います。データも破棄して作り直す場合は、同じCompose projectで
`down --volumes --remove-orphans` を実行します。開発DBのCompose projectとは分離されています。

`make migration-test` は通常のテストDBとは別のCompose projectで使い捨てDBを作成し、
空DBに `upgrade head`、`downgrade base`、`upgrade head` を順に実行してAlembic schema
checkを行います。通常のテストDBや開発DBには影響しません。Revision `73768aed918a` と
`ea25d9046650` は適用済みのため編集しません。既存データがあるDBでは古いrevisionの
downgradeが失敗する可能性があるため、開発DBや実データのあるDBに `downgrade base` を
実行しないでください。

チャットのE2EテストはMCP・Ollama等の稼働サービスを必要とします。外部検索をモックする
単体・結合テストとは区別して実行してください。

### テストの配置ルール

`backend/tests` はテストの目的ごとに分類します。

- `unit/` は外部サービスやDBに接続せず、mockを使う単体テストです。アプリケーションの機能領域に合わせて配置します。
- `integration/` はPostgreSQL、MCPなど複数コンポーネントの連携を検証します。DB接続テストは `integration/database/`、RepositoryのDBテストは `integration/database/repositories/` に配置します。
- `e2e/` はユーザーシナリオを検証し、機能フロー別に配置します。Web検索を含むチャットのE2Eは `e2e/websearch/` に置きます。

現時点ではChat機能のmockを利用するテストが `unit/api/`、DB整合性テストが
`integration/database/`、MCP連携テストが `integration/mcp/`、Web検索フローが
`e2e/websearch/` にあります。まだテストがない機能用の空ディレクトリは作成せず、
対象テストを追加するときに作成します。