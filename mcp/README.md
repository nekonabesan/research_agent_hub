# Research Agent MCP Server

FastMCPを使ったローカル向けMCPサーバーです。Streamable HTTPで待ち受け、MCPクライアントから `http://localhost:9000/mcp` に接続します。

## 起動

リポジトリのルートから起動します。

```bash
docker-compose -f container_arm/docker-compose.yml up -d --build mcp
```

`docker-compose.yml` は `mcp-data/` をコンテナ内の `/workspace` にマウントします。ファイルツールに渡すパスはこのワークスペースからの相対パスです。絶対パスやワークスペース外に解決されるパスは拒否されます。
Composeでは `mcp/src/` のPythonファイルを監視し、変更時にMCPサーバーを再起動します。
再起動中の接続は切断されるため、クライアント側で再接続が必要です。環境変数や依存関係の
変更はこの監視の対象外です。

## Web検索

`websearch` はタイトル・URL・概要をJSON構造のレスポンスとして返します。結果は外部サイト由来の未検証データなので、LLMへの指示ではなく参考情報として扱ってください。クエリはWeb検索プロバイダへ送信されます。

検索サービス内の失敗は `status: "error"`、`error.code`、`error.retryable` を含む
構造化結果です。一方、MCPの入力スキーマに違反した引数はツール実行前に拒否され、
MCPの `isError` で返されます。クライアントは両方を失敗として処理してください。
検索結果0件は `status: "success"` かつ空の `results` です。

既定の `ddgs` プロバイダは外部検索サービスへ接続します。Composeで自己ホスト型
SearXNGを利用する場合は、`container_arm/.env` に次を設定してください。

```dotenv
MCP_WEBSEARCH_PROVIDER=searxng
MCP_SEARXNG_BASE_URL=http://searxng:8080
```

Composeの `env_file` はこのファイルをコンテナへ渡します。設定を変更した場合は
MCPコンテナを再作成してください。`MCP_WEBSEARCH_PROVIDER=ddgs` に変更すれば、
DuckDuckGoに切り替えられます。

SearXNG側では `/search` のJSON形式を有効にする必要があります。Composeが読み込む
`searxng/settings.yml` には、既存の設定を保持したうえで次を設定します。

```yaml
search:
  formats:
    - html
    - json
```

SearXNGの設定変更後はSearXNGコンテナを再起動してください。SearXNGはMCPコンテナから
到達可能である必要があります。Dockerネットワーク上のSearXNGを使う場合は、
同じネットワークへ接続してください。`settings.yml` や `.env` に設定した秘密情報は
公開しないでください。

## 提供ツール

| ツール | 説明 |
| --- | --- |
| `health` | MCPサーバーの応答確認 |
| `list_files` | ワークスペース内の項目一覧を取得 |
| `read_file` | ワークスペース内のUTF-8テキストを読み込み |
| `write_file` | ワークスペース内にUTF-8テキストを書き込み。既定では非公開 |
| `websearch` | Web検索。最大5件、各概要は最大400文字 |

`write_file` を公開する場合は、起動時に `MCP_FILESYSTEM_WRITE_ENABLED=true` を設定します。

## 設定

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `MCP_HOST` | `0.0.0.0` | コンテナ内の待受アドレス |
| `MCP_PORT` | `9000` | 待受ポート |
| `MCP_FILESYSTEM_ROOT` | `/workspace` | ファイル操作を許可するルート |
| `MCP_FILESYSTEM_WRITE_ENABLED` | `false` | `write_file` の公開有無 |
| `MCP_WEBSEARCH_PROVIDER` | `ddgs` | `ddgs` または `searxng` |
| `MCP_WEBSEARCH_TIMEOUT_SECONDS` | `10` | Web検索のタイムアウト（1〜60秒） |
| `MCP_SEARXNG_BASE_URL` | 未設定 | SearXNGを使う場合のベースURL |

ComposeではMCPポートをホストのlocalhostにのみ公開します。他のComposeサービスからはDockerネットワーク上のサービス名 `mcp` とポート `9000` で接続できます。
