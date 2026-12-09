# Strata応答遅延の定性的調査報告

## 1. 目的と制約

LLMエンジンとしてStrataを使用する前提で、応答速度に関係し得る実装・設定上の要因をソースコードと設定ファイルから定性的に調査した。今回はユーザー指定に従い、ターミナルコマンド、実行時テスト、ベンチマーク、ソースコード編集は行っていない。稼働中のモデル、Strataの実効設定、GPU/CPU、実際に読み込まれた環境変数は確認していないため、遅延の原因を特定したものではなく、検証すべき仮説の整理である。

## 2. 結論の要約

実装上、特に優先度が高い仮説は次の3点。

1. `/v1/chat/completions` は直接回答ではなくマルチエージェント経路を使う。まずSupervisorがLLMを呼び、その後に最大3件のワーカーが並列起動し、最後に最終回答を生成するため、LLM呼び出し回数と初回の実回答までの待ち時間が増える。
2. グラフに渡す `request` は、会話履歴・ツール定義を含むcompletion全体を保持する。Supervisorとワーカーのプロンプトにもこれを文字列化して含めるため、入力が肥大化・重複する可能性がある。
3. グラフのワーカーは並列実行される。Strata側の同時推論数やキュー制御が不明なため、複数workerの要求が待ち行列になる可能性がある。

この報告書ではStrataを使用する前提とする。設定ファイルには接続先・モデルの設定があるが、実行中のStrata endpoint、model、APIコンテナに渡された実効値は未確認である。実測の前にこれらを確定する必要がある。

## 3. 実装から確認できた遅延要因

### 3.1 API経路はマルチエージェント推論を実行する

`POST /v1/chat/completions` は `ResearchGraphService.execute()` に進み、`create_llm()` で作った `ChatOpenAI` 互換モデルを使用する。FastAPIのlifespanではLangGraphを既定で有効化している。

- [api/chat.py](../backend/src/research_agent/api/chat.py) — `research_agents()` が `research_graph_service.execute()` を呼ぶ。
- [main.py](../backend/src/research_agent/main.py) — `settings.langgraph_enabled` が有効ならcheckpointerを設定する。
- [settings.py](../backend/src/research_agent/config/settings.py) — `langgraph_enabled` の既定値は `True`。

グラフの流れは `supervisor → worker(s) → supervisor → finalize`。SupervisorはLLMでタスクを決定し、ツール予算の既定値は3。タスクが複数なら `Send` でworkerを並列起動する。各workerはLLM付きReAct agentを `ainvoke()` し、最終化ノードだけが `astream()` で本文をストリーミングする。

- [research_graph_service.py](../backend/src/research_agent/services/research_graph_service.py) — `default_tool_budget=3` と初期状態を設定する。
- [graph.py](../backend/src/research_agent/agents/graph.py) — タスク予算、並列worker dispatch、Supervisor/worker/finalizeの辺を定義する。
- [supervisor.py](../backend/src/research_agent/agents/supervisor.py) — 各判断でLLMを呼び出す。
- [research_agent.py](../backend/src/research_agent/agents/research_agent.py) — ReAct agentの `ainvoke()`。再帰上限12。
- [web_agent.py](../backend/src/research_agent/agents/web_agent.py) — ReAct agentの `ainvoke()`。再帰上限8。
- [finalize_agent.py](../backend/src/research_agent/agents/finalize_agent.py) — worker完了後に最終回答を `astream()` する。

**速度への含意:** 直接回答であってもSupervisorの判断後に最終化へ進むため、最初の意味のある回答トークンが遅れ得る。検索タスクが選ばれる場合は、Supervisor、1件以上のworker（worker内の複数LLMラウンドもあり得る）、finalizeの順に推論が追加される。workerの進捗文はLLMの回答ではなく、workerの最終出力も完了までグラフ外へストリームされない。

### 3.2 会話履歴・ツール定義を含むrequestをプロンプトに再投入する

`ResearchGraphService.execute()` はグラフの `request` に `completion.model_dump(...)`、別途の `messages`、`tools` を格納する。`completion` 自体にもmessagesやtoolsが含まれる。Supervisorは `request` 全体をJSON文字列化し、ResearchAgent/ WebAgentも `request` 全体をプロンプトへ埋め込む。

- [research_graph_service.py](../backend/src/research_agent/services/research_graph_service.py) — request初期化。
- [supervisor.py](../backend/src/research_agent/agents/supervisor.py) — `json.dumps(request, ensure_ascii=False)`。
- [research_agent.py](../backend/src/research_agent/agents/research_agent.py) — request、instruction、調査履歴をプロンプト化。
- [web_agent.py](../backend/src/research_agent/agents/web_agent.py) — request、instruction、調査履歴をプロンプト化。

**速度への含意:** 長い会話履歴や大きいツールスキーマがあると、Supervisorおよびworkerの入力トークン数が増える。さらに同じ会話情報が別フィールドにも存在するため、入力内容が重複する可能性がある。入力が長いほどprefill時間・メモリ帯域・KVキャッシュ消費が増える可能性があるが、実際のトークン数と寄与度は未測定。

### 3.3 worker並列実行とStrata側の同時処理数

グラフはSupervisorが選んだ複数タスクをworkerとして並列dispatchし、それらは同じLLMモデルを使う。Strata側の同時推論数、要求キュー、各要求へのリソース割当てはコードから確認できない。

- [graph.py](../backend/src/research_agent/agents/graph.py) — 複数タスクを `Send` でdispatch。

**速度への含意:** 一つのリクエスト内でも複数の生成要求が競合し、Strata側で待ち行列になる可能性がある。複数ユーザーの同時リクエストがある場合は競合がさらに増える。Strataの同時処理設定を確認し、CPU/GPU使用率、メモリ、キュー待ちとともに実測する必要がある。

### 3.4 入力と出力上限が大きい

グラフの `create_llm()` は生成要求に `max_tokens=4096` を設定し、ResearchAgentは検索結果を最大6,000文字、本文を最大14,000文字まで保持する。FinalizeAgentは合計24,000文字までの調査結果を最終回答プロンプトに含める。Strata側のコンテキスト長、実効出力上限は未確認。

- [llm_factory.py](../backend/src/research_agent/agents/llm_factory.py) — グラフ用ChatOpenAI設定、最大出力トークン数。
- [research_agent.py](../backend/src/research_agent/agents/research_agent.py) — ツール出力の文字数制限。
- [finalize_agent.py](../backend/src/research_agent/agents/finalize_agent.py) — 最終プロンプトの入力上限。

**速度への含意:** 長い会話・検索結果・複数worker出力で入力が大きくなれば、Strataでのprefillに時間がかかる可能性がある。また、4096は上限値であり、毎回その長さを生成するわけではないが、必要以上に大きい設定なら生成時間を延ばす余地がある。要求ごとの実トークン数とStrataの実効上限を確認する。

### 3.5 Strataの実効接続設定を確定する

Composeは `LLM_HOST` と `LLM_MODEL` を環境変数からAPIコンテナへ渡す。Strataの接続先およびモデル設定は `container_arm/.env` に記載されているが、起動時にどのenvファイルが選択され、最終的にどの値がコンテナへ渡ったかは実行時に確認する必要がある。

- [container_arm/docker-compose.yml](../container_arm/docker-compose.yml) — APIへLLM_HOST/LLM_MODELを環境変数から渡す。
- [container_arm/.env](../container_arm/.env) — Strataの接続設定。

**速度への含意:** Strataを測定対象とする前提は明確になったが、設定上の値だけでは実行中の接続先やモデルを保証しない。実効endpoint、model、API互換モード、タイムアウト、Strata側の推論設定を最初に記録する。

### 3.6 計測可能性が不足している

LLM呼び出し周辺では開始/終了時刻、TTFT、入力/出力トークン毎秒、各グラフノード所要時間を記録する実装を確認できなかった。LLMServiceの応答変換はusage情報を取得し得るが、現在の問題を切り分ける定常的な所要時間計測とは別である。API応答はストリーミングだが、グラフのSupervisor/worker推論時間は個別に外へ見えない。

**速度への含意:** 「リクエスト開始から最初のイベントまで」「最初の本文トークンまで」「完了まで」のどこが遅いかをログだけで区別しにくい。LLM推論、ツール/MCP待ち、グラフ処理を分けて計測する必要がある。

## 4. 次回セッションで実施する検証

以下の順で進めると、モデル単体の速度とアプリ全体の遅延を分離しやすい。

### A. 実効設定の記録

- コンテナが実際に受け取った `LLM_HOST`、`LLM_MODEL`、`LLM_TIMEOUT_SECONDS` と、APIが使うグラフ有効状態を確認する（キーやトークン値は記録しない）。
- Strataの実効endpoint、model、API互換モード、推論パラメータ、コンテキスト長、同時処理数、要求キュー、モデル常駐・ロード状態を確認する。
- Compose起動時にどのenvファイルが使われたかを確認し、設定値と実効値を照合する。

### B. 同一プロンプトで経路を比較

- 同一モデル・同一プロンプト・同一出力上限でモデルAPIを直接呼び、冷起動1回とwarm状態の複数回を測る。
- 同じ内容を通常のcompletion経路、マルチエージェント経路でそれぞれ実行する。
- TTFT、総時間、入力/出力トークン数、出力tokens/secを記録する。
- graph経路では Supervisor、各worker、Finalize の開始/終了、LLM呼び出し回数、MCP待ち時間を別々に記録する。

### C. 入力長と並列度の切り分け

- 空に近い新規会話と、長い履歴・大きいtool schemaを含む会話を比較する。実際のprompt token数も記録する。
- モデル・入力・出力を固定し、1件のworker、複数worker、複数クライアント同時実行を比較する。
- Strataの同時処理数を変えた場合に待ち時間がどう変化するか、CPU/GPU使用率・メモリ・キュー待ちと同時に観測する。

### D. 設定仮説の検証

- Strataのコンテキスト長設定を変え、同一の短い入力・長い入力で比較する。要求のprompt token数と実効コンテキスト上限も確認する。
- 出力上限を段階的に変え、生成時間が出力長に比例しているか測る。
- thinking等のモデル固有推論オプションがStrata経由でどう渡るか確認し、設定の有無による速度差を測る。
- Strataが公開するハードウェア利用率、キャッシュ、同時処理に関する設定・メトリクスがあれば、一度に一要素だけ変更して個別比較する。

### E. 体感速度の測定条件

- 「最初のレスポンスイベント」と「最初の意味のある本文トークン」を別々に記録する。現状、空のassistantチャンクや進捗文は実回答の開始を意味しない。
- cold startとwarm requestを分ける。Strataのモデルロード/常駐挙動と、ロード後の生成速度は別指標として扱う。
- 試行ごとに同一条件を保ち、複数回測定して中央値とばらつきを比較する。

## 5. 優先順位

| 優先度 | 確認事項 | 理由 |
|---|---|---|
| 1 | Strataの実効接続先・モデル・有効設定 | 意図したStrata環境を測定対象にできているか確定する |
| 2 | LLM単体のcold/warm TTFT・tokens/sec | モデル/ハードウェア起因とアプリ起因を分離できる |
| 3 | graphノード別LLM回数と所要時間 | Supervisor/worker/finalizeの多段推論を定量化できる |
| 4 | prompt token数と入力長による差 | request・履歴・ツールschemaの再投入によるprefill増を確認できる |
| 5 | 複数worker時のキュー・GPU/CPU負荷 | Strataの同時処理とグラフ並列dispatchの影響を評価できる |

## 6. 今回確認していない事項

- 実機上のトークン毎秒、TTFT、GPU/CPU使用率、メモリ/VRAM、モデルロード時間。
- 実際に選択されたCompose/envファイル、およびプロセスに反映された環境変数。
- 実行中のStrataの内部実装、モデル配備状態、ハードウェア構成。
- MCP検索、PDF取得、ネットワーク、DB/checkpointer等の待ち時間。
- 既知のモデル・量子化・ハードウェアの組み合わせに対する最適なcontext/cache/parallel設定。

従って、現時点で原因をStrataモデルの性能だけに帰属させることはできない。まずStrataの実効接続設定とLLM単体計測を確定し、その後にグラフの複数推論、入力肥大化、並列要求を比較するのが妥当である。

## 7. 追加観測スクリプトによる実測

2026-12-09、稼働中APIコンテナ内で [observe_strata_graph.py](../scripts/observe_strata_graph.py) を実行した。スクリプトはアプリ本体を変更せず、実際のStrataモデル、LangGraph、MCPツール一覧を使ってプロファイルする。安全のためチェックポイントにはインメモリ実装を用いており、PostgreSQL checkpointerの遅延は測っていない。prompt本文・ツール引数・APIキーは計測出力に含めない。

### 7.1 直接回答（workerなし）

短い一般知識の質問でSupervisorがタスクを生成しないケース。

| 指標 | 実測 |
|---|---:|
| MCPツール準備 | 0.09秒 |
| Supervisor / Finalize LLM呼び出し | 1回 / 1回 |
| Supervisor | 53.10秒、入力2,561 tokens、出力44 tokens |
| Finalize | 47.50秒、入力2,054 tokens、出力53 tokens |
| グラフ総時間 | 100.61秒 |
| 最初の実回答本文まで | 85.22秒 |
| worker / ツール呼び出し | なし / なし |

外部調査が不要な質問でもSupervisorとFinalizeを通り、約100秒を要した。最初の本文はグラフ開始から約85秒後で、実回答のTTFT改善にはStrata単体の速度だけでなくSupervisorを通る構造も関係する。

### 7.2 Web workerあり（1テーマ）

公式ドキュメントを1テーマだけ検索するケース。Supervisorが1 workerを起動し、worker完了後に再度Supervisorが終了判断を行った。

| 区間 | LLM呼び出し | 入力tokens | 出力tokens | LLM所要時間 |
|---|---:|---:|---:|---:|
| Supervisor（初回・終了判断） | 2 | 5,284 | 185 | 133.22秒 |
| ReAct worker内部（metadata上のnode名 `agent`） | 3 | 9,116 | 873 | 286.72秒 |
| Finalize | 1 | 2,688 | 216 | 89.82秒 |
| 合計 | 6 | 17,088 | 1,274 | 509.76秒 |

| その他の指標 | 実測 |
|---|---:|
| 準備時間 / グラフ総時間 | 0.06秒 / 512.00秒 |
| worker起動数 | 1 |
| ReAct内 `websearch` tool call | 2回 |
| 最初の進捗イベント | 63.81秒 |
| 最初の実回答本文 | 464.16秒 |
| Finalizeの初回token到達 / 呼び出し総時間 | 41.97秒 / 89.82秒 |
| LangChain callbackで観測したretry / LLM error | 0回 / 0回 |

ReActの各LLM要求では、入力が**2,590 → 3,081 → 3,445 tokens**、prompt文字数が**5,715 → 7,597 → 8,793文字**と増加した。2回のツール実行後も会話履歴が後続要求に含まれるため、コンテキスト膨張が実測された。最終worker応答は745 tokens、約199.84秒だった。tool引数自体は保存・出力していないため、2回の検索クエリが重複していたかは未確認。

重複検出したmessage/tool payloadは各nodeのprompt文字数の約**1.45〜1.52%**だった。今回の短い入力では重複削減だけで大幅短縮できるという根拠は得られていない。一方、worker入力が3ラウンドで約33%増えたため、各ラウンドに再投入されるtool結果の要約・保持量の最適化は検討価値がある。重複率は同一message/tool定義の再出現を元データ文字数で数えた近似値であり、token比率ではない。

### 7.3 同時要求の小規模比較

同一の短い「OK」応答要求を、Strataへ2回逐次送信した場合と2件並列送信した場合を各1回比較した。

| 実行方法 | 総時間 | 1要求あたりの時間 |
|---|---:|---:|
| 逐次2要求 | 6.03秒 | 4.21秒、1.82秒 |
| 並列2要求 | 3.83秒 | 3.83秒、1.90秒 |

この小規模なモデル単体テストでは並列要求が速かった。ただし、単一試行・短文の結果であり、Graphの複数workerや実ユーザー負荷にそのまま一般化できない。上記の実グラフworker試験は起動数が1件のため、`Send` の複数worker損益分岐点とGraph全体の並列/直列比較は未測定。

### 7.4 チェックポイントと計測上の限界

インメモリcheckpointerでは読み書きが合計数ミリ秒程度だったが、これはPostgreSQLのネットワーク・永続化遅延を含まない。実アプリのcheckpointerがボトルネックかどうかは判断できていない。DBへのテスト状態の書き込みを避けるため、PostgreSQL checkpointerを使った計測は行わなかった。

retry数はLangChainの `on_retry` callbackで観測した値であり、Strata/APIクライアント内部のHTTP retryを網羅するものではない。また、worker処理時間のうちLLM callbackに含まれないMCP待ち時間は、本試行では全体との差から数秒程度と見積もられるが、MCP処理単体のタイマーは未追加である。

## 8. 追加実測からの優先判断

1. **最優先は推論経路の短縮。** 直接回答でも2回、検索回答では6回のLLM要求が発生した。質問種別による軽量ルーティングや、Supervisor/Finalizeを省略できる経路を、正確性と合わせて評価する。
2. **ReAct履歴の成長を抑える。** worker内で入力が約33%増加した。tool結果を次回要求へ全文で持ち越す必要性、要約・切り詰めの位置と上限を計測しながら見直す。
3. **出力と初回トークンを別に最適化する。** Finalizeは初回tokenまで約42秒、総生成約90秒だった。Finalizeへ渡す結果量と、本文生成前のprefillを分けて検証する。
4. **並列化は実グラフで再試験する。** Strataの短文モデル単体では2件並列が逐次より短かったが、今回workerは1件だけ。2〜3 workerで同一入力条件のGraph計測を行い、実運用の `Send` とMCP負荷を含めて比較する。
5. **DB checkpointerは別計測にする。** 今回のインメモリ計測ではDB遅延を評価できない。実環境に専用thread IDで書き込みを行う許可を得たうえで、PostgreSQL saverのread/write時間を測る。
