# Research Agent Hub

## OpenAI互換チャットとWeb検索

- `GET /v1/models`: 設定された `LLM_MODEL` を返します。
- `POST /v1/chat/completions`: OpenAI形式の会話履歴とfunction toolsを受け取ります。
- `/health` と `/` は運用確認用として維持します。独自の `POST /chat` は廃止しました。

```bash
curl http://localhost:8001/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"<LLM_MODEL>","messages":[{"role":"user","content":"こんにちは"}]}'
```

Open WebUIやOpenAI互換クライアントのベースURLには、クライアントから到達可能な
`http://<backend-host>:8001/v1` を設定し、モデルには `/v1/models` のIDを指定します。
APIキーによる認証は実装していません。キー必須のクライアントには任意の値を設定できますが、
この値は認証には使われません。信頼できないネットワークへ公開する場合は別途認証とTLSが必要です。

テキストの複数ターン、SSEストリーミング、クライアントのfunction tools、
`temperature`、`top_p`、`max_tokens`／`max_completion_tokens`、`stop`、`seed`に対応します。
`stream_options.include_usage` にも対応し、Ollamaから取得したトークン数を返します。
内部検索など複数回のLLM呼び出しを伴う場合、トークン数はその合計です。Ollamaが
必要なカウントを返さない場合は `usage` が `null` になります。
画像・音声、JSON mode、構造化出力、旧形式のfunctions、複数候補など未対応の項目は
HTTP 400で拒否します。モデルが生成を打ち切った場合の `finish_reason` は `length` です。
対応クライアントのすべての機能やOpenAI API全体との互換性を保証するものではありません。

クライアントのfunction toolsと内部MCP検索は併用できます。内部で自動実行するMCPツールは
`websearch` のみで、クライアントツール名に同名は使用できません。`tool_choice` は
クライアントツールを対象とし、`none` の場合も内部Web検索は可能です。
Ollamaはツール選択を強制するAPIを持たないため、`required` や指定されたfunctionを
モデルが呼び出さなければエラーを返します。`parallel_tool_calls=false` の場合も、
モデルが複数のクライアントツールを選んだときはエラーを返します。
検索は一度のリクエストにつき最大3回です。検索失敗時に知識だけで回答するフォールバックは
行いません。検索結果は未検証の外部データとして扱うようLLMに指示しますが、回答の正確性は
保証できません。

内部検索後にクライアントツールが呼ばれた場合、ツール結果を返す次のリクエストで内部の
検索結果を復元するため、Redisに会話状態を1時間保存します。Redisには検索結果が保存されます。
クライアントは前の会話履歴と返却されたtool callを変更せず送信してください。状態が期限切れ、
消失、または履歴が変更された場合は明示的にエラーとなります。

入力エラーと上流障害はOpenAI形式の `error` オブジェクトで返します。ストリーム開始後の障害は
SSEの `error` イベントで通知し、`[DONE]` を送信しません。モデルがテキスト送信後に内部検索を
要求した場合も、既送信テキストを取り消せないためストリームをエラーとして終了します。
OpenAI公式Python SDKによる接続は検証していますが、Open WebUI、Continue、Clineの実画面での
接続は未検証です。

稼働中のAPIコンテナは自動リロードされないため、変更後は再作成してください。
テストrunnerにもOpenAI SDKを追加しているため、テスト用イメージも再ビルドします。

```bash
cd container_arm
docker compose -p research_agent_arm up -d --no-deps --force-recreate api
docker compose -f docker-compose.test.yml -p research_agent_test up -d --no-deps --build test-runner
```

### 設定

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `LLM_HOST` | 必須 | OllamaのURL |
| `LLM_MODEL` | 必須 | ツール呼び出しに対応したモデル名 |
| `LLM_TIMEOUT_SECONDS` | `120` | 1回のLLM応答の最大待ち時間 |
| `MCP_URL` | `http://mcp:9000/mcp` | APIコンテナから見たMCPのURL |
| `MCP_TIMEOUT_SECONDS` | `20` | 1回のMCP接続・操作の最大待ち時間 |
| `REDIS_URL` | `redis://redis:6379/0` | 内部検索とクライアントツールを併用する場合の会話状態保存先 |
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
上記のツール会話状態を除き、タスクキュー、汎用キャッシュ、セッション管理、文献処理は
まだ実装していません。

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