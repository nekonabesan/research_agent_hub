# LangGraph サブエージェント構成実装状況調査報告書

調査日: 2026-12-02

## 1. 調査目的

LangGraph / PostgreSQL Checkpointer導入後について、以下を調査する。

1. Graphノード構成
2. ResearchAgent / WebAgent の実行有無
3. サブエージェント制御用Stateキー
4. 同一ThreadでのCheckpoint復元
5. 実際のリクエスト実行経路

本調査ではアプリケーション実装を変更しない。

## 2. 調査結論

結論として、現在の構成はサブエージェント実装ではなく、既存の単一補完処理をLangGraphノードへ委譲する互換ラップである。

判定:

- LangGraphによるGraph実行: 実装済み
- PostgreSQL Checkpointerによる保存: 実装済み
- Supervisorノード: 未実装
- ResearchAgentノード: 未実装
- WebAgentノード: 未実装
- ToolAgentノード: 未実装
- Finalizeノード: 未実装
- サブエージェント起動ログ: 未確認
- サブエージェント制御用State: 未実装
- 明示的なCheckpoint復元処理: 未実装

## 3. Graphノード構成

調査対象は[graph.py](../backend/src/research_agent/agents/graph.py)。

### 3.1 実装内容

```python
graph = StateGraph(ResearchGraphState)
graph.add_node("execute_completion", self.execute)
graph.add_edge(START, "execute_completion")
graph.add_edge("execute_completion", END)
```

明示的に登録されているノードは、次の1種類だけである。

```text
execute_completion
```

加えてLangGraphの内部Graphには、通常`__start__`および`__end__`が内部ノードとして存在し得る。

### 3.2 確認対象ノードとの対応

| ノード名 | 実装状況 |
|---|---|
| `Supervisor` | 未実装 |
| `ResearchAgent` | 未実装 |
| `WebAgent` | 未実装 |
| `ToolAgent` | 未実装 |
| `Finalize` | 未実装 |
| `execute_completion` | 実装済み |

要求された`GRAPH NODES=...`ログは現在の実装には存在しない。

## 4. SubAgent実行有無

以下の実装またはログを調査した。

- `RESEARCH AGENT START`
- `WEB AGENT START`
- `ResearchAgent`
- `WebAgent`
- `Supervisor`
- `ToolAgent`
- `Finalize`

いずれもBackend実装内に存在しない。

したがって、リクエストごとのResearchAgentまたはWebAgent起動は確認できない。

SubAgent起動に相当する経路は、現在の`_graph_runner()`だけである。

判定:

```text
RESEARCH AGENT START: 未採取
WEB AGENT START: 未採取
```

## 5. LangGraph State確認

調査対象のState定義は次の通り。

```python
class ResearchGraphState(TypedDict):
    request: dict[str, object]
    events: list[dict[str, object]]
    error: dict[str, object] | None
```

### 5.1 確認項目との対応

| Stateキー | 実装状況 |
|---|---|
| `agent_type` | 未実装 |
| `current_node` | 未実装 |
| `tool_budget` | 未実装 |
| `route` | 未実装 |
| `request` | 実装済み |
| `events` | 実装済み |
| `error` | 実装済み |

実行時に確認されたStateキーは次の通り。

```text
['request', 'events', 'error']
```

したがって、サブエージェント種別・現在ノード・ツール予算・ルーティングはStateで管理されていない。

## 6. 実行経路

### 6.1 実装上の経路

[completion_service.py](../backend/src/research_agent/services/completion_service.py)では、`execute_graph()`がLangGraphを呼び出し、ノードから`_graph_runner()`へ委譲する。

```text
execute_graph()
  ↓
execute_completion ノード
  ↓
_graph_runner()
  ↓
complete()
  ↓
MCP Tool Calling / LLM
```

### 6.2 採取ログ

稼働APIへ同一Threadでリクエストし、次のログを確認した。

```text
LANGGRAPH ENABLED=True
LANGGRAPH THREAD=test-thread
GRAPH RUNNER START
LANGGRAPH RESULT KEYS=['request', 'events', 'error']
```

同一Threadでの再実行でも、同じ経路のログが採取された。

```text
LANGGRAPH ENABLED=True
LANGGRAPH THREAD=test-thread
GRAPH RUNNER START
LANGGRAPH RESULT KEYS=['request', 'events', 'error']
```

これは現状推定経路と一致する。

## 7. Routerの実装状況

[query_classifier.py](../backend/src/research_agent/router/query_classifier.py)と[source_selector.py](../backend/src/research_agent/router/source_selector.py)には、キーワード分類とソース選択クラスが存在する。

ただし、調査対象の`execute_graph()`経路からこれらは呼び出されていない。

したがって、ルールベースの分類・ソース選択は現行リクエスト経路へ接続されておらず、Supervisor相当のルーティングとして機能していない。

## 8. Checkpoint復元確認

### 8.1 保存確認

同一`X-LangGraph-Thread-ID: test-thread`でリクエストを再実行した結果、PostgreSQLの`checkpoints`テーブルにCheckpointが保存されていることを確認した。

```text
test-thread | 1f1ee31d-9803-6cc5-8004-6b3e323c4ec9
test-thread | 1f1ee31c-cbb7-61d7-8003-245eb2f8e40f
test-thread | 1f1ee31c-cbb1-6dcc-8002-cecf898e30b3
test-thread | 1f1ee31b-a49a-638e-8001-066f4b20f781
test-thread | 1f1ee31b-54d2-6885-8000-08864e10d560
test-thread | 1f1ee31b-54cd-6269-bfff-9b8724f258df
```

親Checkpointの連鎖も確認できた。

```text
checkpoint_id                            | parent_checkpoint_id
1f1ee31d-9803-6cc5-8004-6b3e323c4ec9     | 1f1ee31c-cbb7-61d7-8003-245eb2f8e40f
1f1ee31c-cbb7-61d7-8003-245eb2f8e40f     | 1f1ee31c-cbb1-6dcc-8002-cecf898e30b3
1f1ee31c-cbb1-6dcc-8002-cecf898e30b3     | 1f1ee31b-a49a-638e-8001-066f4b20f781
```

### 8.2 実装上の復元

同一Threadでグラフを再実行するとき、LangGraphは同じ`thread_id`を設定として渡される。

```python
config = {
    "configurable": {
        "thread_id": thread_id,
    },
}
```

ただし、Backend実装には次の処理がない。

- `graph.aget_state(config)`による明示的な復元
- 復元されたCheckpoint IDのログ
- 従来Stateの確認と再利用
- Resume機能

同一Threadでの再実行時にLangGraphフレームワークが内部的にCheckpointを参照する余地はあるが、今回の調査では読まれたことを示すログや、復元後のState変化を確認できなかった。

判定:

```text
CHECKPOINT RESTORED=未確認
CURRENT NODE=未実装
```

## 9. 採取状況

| ログ項目 | 採取結果 |
|---|---|
| `GRAPH NODES=...` | 実装・採取なし |
| `RESEARCH AGENT START` | 未採取 |
| `WEB AGENT START` | 未採取 |
| `STATE KEYS=...` | `['request', 'events', 'error']` |
| `CHECKPOINT RESTORED=...` | 未採取 |
| `CURRENT NODE=...` | 未採取 |

## 10. 総合判定

現在の実装は「Checkpoint保存のみ」であり、サブエージェントによるタスク分離には至っていない。

```text
確認済み:
LangGraph実行
PostgreSQL Checkpointer初期化
Thread ID伝播
単一ノードによる既存処理の保存

未確認・未実装:
Supervisor
ResearchAgent
WebAgent
ToolAgent
Finalize
agent_type
current_node
tool_budget
route
明示的なCheckpoint復元
Resume
サブエージェントタスク分離
```
