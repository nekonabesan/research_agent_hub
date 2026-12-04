# LangGraph / Checkpointer 実働調査報告書

調査日: 2026-12-02

## 1. 調査目的

Backend APIへ導入済みのLangGraphとPostgreSQL Checkpointerについて、実行経路、初期化、Thread ID、Graph State、Runner呼び出し、Checkpoint保存を実働環境で確認する。

確認対象は次の6項目。

1. `CompletionService.execute_graph()`でLangGraphが有効化されているか
2. 起動時に`set_checkpointer()`が実行されているか
3. `thread_id`がLangGraphへ渡されているか
4. Graph実行後のState構造
5. `_graph_runner()`が呼ばれているか
6. 同一`X-LangGraph-Thread-ID`でCheckpointが保存・再利用されるか

## 2. 実施環境

- APIコンテナ: `research_agent_api`
- API公開先: `http://localhost:8001`
- エンドポイント: `POST /v1/chat/completions`
- データベースコンテナ: `research_agent_db`
- スレッドID: `test-thread`
- モデル: `qwen3:latest`

## 3. 実装上の確認経路

アプリケーション起動時は`lifespan()`からPostgreSQL Checkpointerを生成し、`CompletionService.set_checkpointer()`へ渡す構成になっている。

- 起動時接続: [main.py](../backend/src/research_agent/main.py)
- Checkpointer生成: [checkpointer.py](../backend/src/research_agent/agents/checkpointer.py)
- Checkpointer接続・Graph構築: [completion_service.py](../backend/src/research_agent/services/completion_service.py)
- HTTPヘッダーからThread IDを取得: [chat.py](../backend/src/research_agent/api/chat.py)

LangGraphが未設定の場合は従来の`complete()`へフォールバックする。

## 4. 採取ログ

同一スレッドでAPIへ2回リクエストし、以下のログを採取した。

```text
CHECKPOINTER INITIALIZED=True
LANGGRAPH ENABLED=True
LANGGRAPH THREAD=test-thread
GRAPH RUNNER START
LANGGRAPH RESULT KEYS=['request', 'events', 'error']
```

同一スレッドでの2回目の実行でも、次のログが確認できた。

```text
LANGGRAPH ENABLED=True
LANGGRAPH THREAD=test-thread
GRAPH RUNNER START
LANGGRAPH RESULT KEYS=['request', 'events', 'error']
```

## 5. 実行確認

### 5.1 LangGraph有効化

`execute_graph()`実行時の`self.graph is not None`は`True`だった。

判定:

- LangGraph実行経路: 有効

### 5.2 Checkpointer初期化

`set_checkpointer()`へCheckpointerインスタンスが渡され、初期化ログは`CHECKPOINTER INITIALIZED=True`だった。

判定:

- 起動時のCheckpointer接続: 成功

### 5.3 Thread ID

ヘッダーで指定した`X-LangGraph-Thread-ID: test-thread`が、LangGraph設定の`configurable.thread_id`として渡された。

判定:

- Thread ID伝播: 成功

### 5.4 Graph State

Graph実行後の最終Stateキーは次の構造だった。

```text
['request', 'events', 'error']
```

Stateは次のフィールドを含む。

| キー | 用途 |
|---|---|
| `request` | 補完リクエスト、メッセージ、ツール |
| `events` | `CompletionEvent`互換イベント |
| `error` | エラー情報または`None` |

判定:

- State構造の受信: 成功
- 永続化対象Stateの保存: 確認済み

### 5.5 Graph Runner

同一スレッドのリクエストごとに`GRAPH RUNNER START`が記録された。

判定:

- `_graph_runner()`実行: 確認済み

### 5.6 Checkpoint保存

PostgreSQLの`checkpoints`テーブルを確認したところ、`test-thread`に対して複数のCheckpointが保存されていた。

```text
test-thread | 1f1ee31d-9803-6cc5-8004-6b3e323c4ec9
test-thread | 1f1ee31c-cbb7-61d7-8003-245eb2f8e40f
test-thread | 1f1ee31c-cbb1-6dcc-8002-cecf898e30b3
test-thread | 1f1ee31b-a49a-638e-8001-066f4b20f781
test-thread | 1f1ee31b-54d2-6885-8000-08864e10d560
test-thread | 1f1ee31b-54cd-6269-bfff-9b8724f258df
```

判定:

- 同一ThreadへのCheckpoint保存: 確認済み
- Checkpointテーブルへの永続化: 確認済み

## 6. 実施リクエスト例

```bash
curl -N \
  -H "Content-Type: application/json" \
  -H "X-LangGraph-Thread-ID: test-thread" \
  --data '{
    "model": "qwen3:latest",
    "messages": [{"role": "user", "content": "hello"}],
    "stream": true
  }' \
  http://localhost:8001/v1/chat/completions
```

同じヘッダーを指定して複数回実行した。

## 7. テスト結果

LangGraph関連の対象ユニットテストを稼働中のBackendコンテナで実行した。

```text
11 passed, 1 warning
```

対象:

- `execute_graph()`のフォールバック
- LangGraph `custom`イベントの変換
- 最終Stateエラー処理
- `_graph_runner()`の即時ストリームとイベント返却
- Checkpointer無効化
- Thread ID伝播
- Graph結果変換
- InMemorySaverによるスレッドState復元

## 8. コード上の補正

調査中、`ResearchGraph.execute()`が`_graph_runner()`の辞書型戻り値を正しく展開せず、`events`リストとして誤った形で保存する可能性を確認した。

次の形へ補正した。

- `dict`戻り値の場合は`events`と`error`を個別に展開
- `list`戻り値は互換動作として継続
- Graph Stateへ正規化された`request`、`events`、`error`を保存

関連実装: [agents/graph.py](../backend/src/research_agent/agents/graph.py)

## 9. 総合判定

| 確認項目 | 結果 |
|---|---|
| LangGraph実行経路 | 確認済み |
| Checkpointer初期化 | 確認済み |
| Thread ID伝播 | 確認済み |
| Graph State構造 | 確認済み |
| `_graph_runner()`実行 | 確認済み |
| Checkpoint保存 | 確認済み |
| 同一ThreadでのState再利用 | 次段階で確認要 |
| Resume機能 | 次段階で確認要 |

## 10. 未確認事項と追加確認

PostgreSQLへCheckpointが保存されることは確認できたが、以下は単なる保存確認とは区別して追加検証が必要。

1. 同一Threadで後続リクエストの既存Stateが実際に読み込まれるか
2. 過去の`request`または`events`が後続実行へ影響するか
3. `astream()`を中断・再開した場合のResume動作
4. 復元時に初期Stateが上書きされず蓄積されるか
5. 異なるThread間でCheckpointが分離されるか

確認用の追加要件として、同一Threadで会話履歴を明示的に渡し、実行前後のStateと応答差分を比較することを推奨する。
