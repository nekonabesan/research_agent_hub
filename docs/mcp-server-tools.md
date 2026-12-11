# MCPサーバー インターフェース一覧

## 接続情報

- - サーバー名: `research-agent-mcp`
- 待受: コンテナ内`0.0.0.0:9000`
- ホストURL: `http://127.0.0.1:9000/mcp`
- Backend URL: `http://mcp:9000/mcp`
- Compose公開: `127.0.0.1:9000 -> 9000`
- ワークスペース: `/workspace`

Composeの`MCP_URL`は`http://mcp:9000/mcp`です。ホスト公開はlocalhostのみ。ソース変更時はwatchfilesで再起動します。

## 公開中のツール

| ツール | 主な引数 |
|---|---|
| `health` | 引数なし |
| `list_files` | `directory`（既定`.`） |
| `read_file` | `filepath` |
| `websearch` | `query`, `max_results`, `region` |
| `openalex_search` | `query`, `limit` |
| `openalex_hybrid_search` | `query`, `limit` |
| `get_pdf` | `url` |
| `list_container_files` | `directory`（既定`./workspace`） |
| `read_container_file` | `get_pdf`の`document_id` |

稼働確認済みの公開ツールは9個です。本文取得には`document_id`を渡します。

### `get_pdf`の失敗

`status`が`failed`の場合、`error.code`と`error.message`で失敗段階を確認できます。
ダウンロード時は`download_failed`、`download_timeout`、`download_http_error`、
`download_network_error`、Docling変換時は`conversion_failed`、
`conversion_timeout`、`conversion_http_error`、`conversion_network_error`を返します。
HTTPエラーのメッセージにはステータスコードが含まれます。失敗時は`document_id`を使った本文参照はできません。

## 無効または未公開

現在、以下は登録されません。

- `write_file`（`MCP_FILESYSTEM_WRITE_ENABLED=true`で有効化可能）
- `download_pdf`
- `document_exruct`

`github.py`もサーバーへ登録されていません。

関連先: SearXNG `http://searxng:8080`、Docling `http://docling:5001`。
