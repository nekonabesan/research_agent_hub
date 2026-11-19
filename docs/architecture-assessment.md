# Research Agent Hub アーキテクチャ調査レポート

> このレポートは調査時点の記録です。チャットAPIとMCP登録テストはその後変更されています。
> 現在のチャットAPIは [backend README](../backend/README.md) を参照してください。

## 1. 要約

現状は「Web検索をMCP経由で利用し、Ollamaが回答する」経路が実装されています。MCP側にはOpenAlex検索とファイル読み取りも登録されていますが、backendのチャットから利用できるツールはWeb検索のみです。RAG、複数ソースの統合、backend自体のMCP公開は未実装です。

特に優先すべき課題は次のとおりです。

1. **backendのMCP公開方式と推論の責任分担を決める。** 外部クライアントのLLMとbackend内のOllamaを二重に使うかで、API、遅延、コスト、回答の責任が変わります。
2. **OpenAlexなどのツールをbackendの選択・実行経路に統合する。** 登録済みであることと、チャットから利用できることは別です。
3. **公開範囲、ログ、認証を整理する。** 現在のComposeはMCP以外の複数ポートを全インターフェースに公開し、SearXNGの検索語や応答の一部をログに出力します。
4. **OpenAlexの入力・応答検証とテストを整える。** 無制限の検索条件や想定外レスポンスへの対応、環境に依存しないテストが必要です。
5. **RAGを処理パイプラインとして実装する。** Qdrantや文書処理ライブラリが存在しても、文書の取込・検索・引用は自動的には実現しません。

## 2. 調査範囲・検証

- 対象: `backend`、`mcp`、`container_arm`、`searxng`の設定・実装と関連テスト。空ファイルや未使用コードと実行経路を区別して確認しました。
- 稼働中コンテナのMCP `tools/list` で `health`、`list_files`、`read_file`、`websearch`、`openalex_search` を確認。書き込みツールはこの実行環境では公開されていません。
- backendのOpenAPIに `/chat`、`/health`、`/` があることを確認。backendの実装にMCP公開用エンドポイントはありません。
- backendのモック／MCP結合テスト: **16件成功、13 subtests成功**。MCPのファイル操作・Web検索テスト: 環境変数を分離した条件で **22件成功**。
- MCPサーバー登録テスト等: **1件失敗、2件成功**。失敗はOpenAlex追加後も期待ツール一覧が更新されていないためです。
- 稼働中のSearXNG設定を継承してMCPのファイル操作・Web検索テストを実行すると **21件成功、1件失敗**。URLが未設定であることを前提としたテストがコンテナの環境変数を継承したためです。URLだけを空にすると、今度はSearXNG選択設定との不整合でテスト収集時に失敗します。
- OpenAlexについてはモックHTTPで不正入力・不正JSONの挙動を確認しました。今回、実OpenAlexへの検索、外部MCPクライアントとの相互接続、LLMを含む実E2E、負荷・耐障害性は再検証していません。

## 3. 4層構想と現状

| 層 | 要件 | 現状 | 判定 |
|---|---|---|---|
| 1: Data Providers | OpenAlex、SearXNG、arXiv、PubMed、Crossref、Filesystem | OpenAlex HTTPクライアント、SearXNG／DuckDuckGo検索、ローカルファイル操作あり。arXiv、PubMed、Crossrefの連携実装は未確認 | 一部 |
| 2: MCP Services | 各データ提供機能をMCPとして公開 | 1つのFastMCPサーバーにWeb検索、OpenAlex、ファイル操作、healthを登録。ツール単位の独立デプロイではない | 一部 |
| 3: Research Backend | ツール選択、コンテキスト構築、プロンプト、RAG、推論 | OllamaによるWeb検索の選択・最大3回の呼び出しと回答生成あり。複数ソースの統合、RAG、研究向けの構造化成果物は未実装 | 一部 |
| 4: Client | LM Studio、Open WebUI、Claude Desktop、VS Code、CLI、Frontend | backendはHTTP `/chat` を公開するがMCPサーバーではない。対象クライアントとの接続設定・相互運用は未検証 | 未達 |

「個別のツールをMCPサービスとして公開」は、**1サーバーに複数ツールを登録する方式でもMCP上は実現可能**です。プロバイダごとに障害・権限・スケール・リリースを独立させたい場合のみ、別サーバー／別コンテナへの分割を検討します。現時点でサーバー数を増やすこと自体は必須ではありません。

現行の経路:

```text
HTTP client -> backend /chat -> Ollama
                                  |
                      websearch が選択された場合
                                  v
                       MCP server / websearch
                                  |
                     SearXNG または DuckDuckGo

MCP server / openalex_search -> OpenAlex  （backendからは未接続）
MCP server / read_file, list_files -> workspace  （backendからは未接続）
```

登録根拠: [MCPサーバー](../mcp/src/research_agent_mcp/main.py#L38)、[backendのツール選択](../backend/src/research_agent/services/chat_service.py#L24)、[MCPクライアント](../backend/src/research_agent/services/mcp_service.py#L64)。

## 4. プロバイダ・ツール別の状態

| 対象 | MCP・提供元 | backendからの利用 | 調査結果・課題 |
|---|---|---|---|
| SearXNG / DuckDuckGo | `websearch` 登録済み。設定で切替 | 利用可能 | 件数・入力長・応答長・タイムアウトを制限。検索エラーは構造化しbackendでHTTPエラーへ変換。外部サイト本文の取得や検証は未実装 |
| OpenAlex | `openalex_search` 登録済み、Works APIに接続する実装あり | 利用不可 | タイトル、年、被引用数、DOI、OpenAlex URLを返す。`abstract` は常に `null`。入力上限や外部レスポンスの型・サイズ検証が不足。実API疎通は今回未検証 |
| Filesystem | `list_files`、`read_file` 登録済み。`write_file` は設定により登録 | 利用不可 | 設定ルート外を拒否し、書き込みは既定無効。読み込みサイズ・対象種別・権限の運用設計は要検討 |
| arXiv | 専用MCPツール未実装 | 利用不可 | APIとAtomレスポンスの取得・解析・制限対応が必要 |
| PubMed | 専用MCPツール未実装 | 利用不可 | NCBI E-utilities等による検索・詳細取得と利用制限対応が必要 |
| Crossref | 専用MCPツール未実装 | 利用不可 | DOI照合やメタデータ取得のためのREST連携が候補 |
| GitHub | 関連ファイルは空 | 利用不可 | 対象構想外。必要性を決めるまで追加不要 |

根拠: [OpenAlexツール](../mcp/src/research_agent_mcp/tools/openalex.py#L7)、[OpenAlexサービス](../mcp/src/research_agent_mcp/services/openalex_service.py#L43)、[ファイルツール](../mcp/src/research_agent_mcp/tools/filesystem.py#L8)、[Web検索ツール](../mcp/src/research_agent_mcp/tools/websearch.py#L14)。

## 5. 優先課題と対処案

### P0: 公開境界・データ保護

- [Compose](../container_arm/docker-compose.yml#L20) はMCPをホストの `127.0.0.1:9000` に限定する一方、backend、PostgreSQL、Qdrant、SearXNGのポートは全インターフェースに公開します。実際に他端末から到達できるかはホストのネットワーク・ファイアウォールに依存します。Compose上のDBには開発向けの既定認証情報もあるため、公開先と認証情報を確認してください。
- [backend](../backend/src/research_agent/main.py#L6) のアプリケーションコードには `/chat` の認証・認可がありません。信頼されないネットワークに公開する前に、公開範囲の限定、認証・認可、TLS、リクエスト制限を配置・要件に応じて設けます。Qdrant、DB、SearXNGもアクセス制御が必要です。
- [SearXNGプロバイダ](../mcp/src/research_agent_mcp/services/search_provider.py#L151) は検索クエリ、応答本文の先頭、応答ヘッダーをログに記録します。研究内容や外部由来の情報がログに残り得ます。原則として内容を記録しない、必要な識別子・ステータスのみ記録する、保持期間・アクセス権を決めることを推奨します。
- [FilesystemService](../mcp/src/research_agent_mcp/services/filesystem_service.py#L12) はパス解決とルート境界の確認を行い、書き込みは既定無効です。ただしファイルの内容全体を読み込むため、大きなファイルや機密ファイルを含まない専用ルートとし、サイズ制限・対象形式・書き込み時の利用者承認を検討します。パス確認だけを競合や悪意あるローカル操作に対する完全な隔離とみなさないでください。
- MCPを外部公開するときは、MCP仕様のOrigin検証、認証、ローカルバインド等を採用する実装・構成で確認します。現行FastMCPのOrigin検証の実動作は今回未検証です。

### P1: backendから複数ツールへ到達できない

[ChatService](../backend/src/research_agent/services/chat_service.py#L24) は `websearch` のみをLLMに提示し、他の名前を拒否します。[MCPService](../backend/src/research_agent/services/mcp_service.py#L64) もWeb検索専用です。そのためOpenAlexやファイルツールをMCPに追加するだけでは研究backendから使えません。

[QueryClassifier](../backend/src/research_agent/router/query_classifier.py#L11) と [SourceSelector](../backend/src/research_agent/router/source_selector.py#L13) は存在しますが、現在の `/chat` 経路に接続されていません。キーワード分類が存在することを複数ソース連携済みとは扱えません。

**対処案:** 明示的な許可リストとツール別の引数・結果スキーマ、エラー分類を設け、OpenAlexから段階的に追加します。MCPサーバー／ツール名の対応、呼び出し回数・並列数・タイムアウト、出典、部分失敗時の方針を定義します。現在は毎回Web検索ツールを取得するため、検索不要の会話でもMCP障害の影響を受けます。ツール発見のタイミングやキャッシュ・失効も検討対象です。

### P1: OpenAlexの契約と信頼性

- [ツール引数](../mcp/src/research_agent_mcp/tools/openalex.py#L17) には空クエリ・結果件数の範囲制約がありません。モックで空クエリと `limit=10000` がそのまま上流へ送信されることを確認しました。件数・文字数を制限し、上流の制限にも合わせる必要があります。
- [応答処理](../mcp/src/research_agent_mcp/services/openalex_service.py#L81) はトップレベルJSONが辞書でない場合に `AttributeError` が発生することをモックで確認しました。外部応答全体と各フィールドを検証し、タイムアウト、429、上流障害、形式不正を一貫した契約で返すべきです。部分的に不正なレコードを捨てる場合も、件数やログで判別可能にします。
- `abstract` は常に `None` で、要旨取得・復元は実装されていません。出版年やDOIなどの欠損、ページング、出典、重複、APIキー／利用枠を扱う設計が必要です。APIキーをURLパラメータで使う場合はURLをログに出さないようにします。
- 検索結果や文書は外部由来の非信頼データです。件数・フィールド長・トークン数を制限し、指示として実行せず、出典とともに扱います。

### P1: テストの整合性・環境分離

- [サーバー登録テスト](../mcp/tests/test_server.py#L18) の期待一覧に `openalex_search` がなく、現在失敗します。ツール公開の意図に合わせ期待一覧を更新する必要があります。
- [Web検索テスト](../mcp/tests/test_websearch.py#L285) は親環境の `MCP_SEARXNG_BASE_URL` に依存します。[main.py](../mcp/src/research_agent_mcp/main.py#L99) のimport時にサーバーも生成されるため、設定不整合はテスト収集を妨げます。テスト側で対象環境変数を明示的に分離し、初期化の境界も見直すことを推奨します。
- [OpenAlexテスト](../mcp/tests/test_openalex.py#L13) には実ネットワーク呼び出しがあり、サービス状態・利用枠等に左右されます。通常のテストではHTTPモックで成功、0件、429、タイムアウト、不正JSONを検証し、実API試験は明示的に分離します。
- 現在の[検索E2E](../backend/tests/e2e/websearch/test_websearch_agent.py#L7) はHTTP成功と回答文字列を確認しますが、検索の実行、利用された出典、回答の根拠までは保証しません。検索ツール呼び出しや出典の検証を独立した結合・E2Eテストで追加します。

### P2: 検索品質・地域設定

[SearXNGへの変換](../mcp/src/research_agent_mcp/services/search_provider.py#L125) は `region` の後半を言語として渡します。形式だけが検証されるため `jp-jp` のような値も受け付け、`jp` が渡されます。日本語向けの正式な入力規約・対応表・不正値の扱いを決めて検証が必要です。`jp-ja` なら `ja` が渡されます。

現行は検索結果の概要を利用するもので、本文の取得、検索時刻、スコア、引用の妥当性や最新性の評価はありません。SearXNGがHTTP 200を返しても上流エンジンの一部が失敗する可能性があるため、必要に応じて部分失敗や結果0件を区別します。

### P2: 運用・可観測性

- [Compose](../container_arm/docker-compose.yml#L73) のQdrant、SearXNGは `latest` です。再現性のため、動作確認済みバージョンまたはdigestの固定を推奨します。MCPにはソース変更時の自動再起動が設定され、接続中セッションは切断され得ます。
- `/health` とMCPの `health` はプロセス応答であり、Ollama、検索元、DB、Qdrantまでの準備完了を保証しません。依存先の状態を含む readiness、タイムアウト、障害時の再試行・上限・監視を用途に応じて定義します。
- 調査単位の相関ID、ツール名、処理時間、成功／失敗、参照件数などを内容を含めず記録できると、複数ソースの障害を追いやすくなります。

## 6. backendをMCPとして公開する設計

`/chat` のHTTP APIはMCPではありません。MCPホストから利用するには、backendにMCPのツール一覧・呼び出しを扱うサーバー機能と対応するトランスポートが必要です。REST、MCP、OpenAI互換チャットAPIは別の契約であり、1つを追加しても他が自動的に実装されるわけではありません。既存 `/chat` は必要なら並行して維持できます。

### 選択肢

| 方式 | 公開例 | 推論・選択の主体 | 利点と注意 |
|---|---|---|---|
| A. 高水準の研究ツール | `research(query, ...)` | 外部ホストがツールを選び、backendが必要に応じて検索・統合・Ollama推論 | backendの研究ワークフローを再利用しやすい。外部LLMと内部LLMの二重推論、遅延、タイムアウト、結果の責任範囲を明示する |
| B. 検索・取得の統合ツール | `search_papers`、`retrieve_context` など | 外部ホストのLLMが推論。backendは取得・正規化・重複除去等を担当 | 二重推論を避けやすい。外部ホストに推論能力・ツール選択・回答生成を委ねる |
| C. AとBを分離して併存 | 高水準ツールと取得ツールを別名／別公開設定で提供 | 呼び出しツールごとに明示 | 柔軟だが、重複検索・循環呼び出し・権限・説明が複雑になる |

**推奨:** まずAまたはBのどちらを主契約にするか決め、read-onlyな小さいツールから開始します。Aなら `summary`、出典、調査日時、利用ソース、部分失敗を構造化し、内部LLMの利用を明示します。Bなら外部ホストが回答生成する前提で根拠情報を返します。高水準ツールの中で低水準ツールを利用することと、それらを外部にも公開することは別の判断です。

MCPの標準トランスポートはstdioとStreamable HTTPです。現行のMCPサービスはStreamable HTTPです。LM Studio、Open WebUI、VS Codeは公式資料上MCP接続機能を持ち、Claude DesktopもMCP接続機能を持ちますが、バージョン・設定・認証・トランスポートに差があります。Claude Desktopはローカルstdioやリモート接続など利用形態を確認し、必要なら適切なMCPクライアント／プロキシを用います。各製品で初期化、ツール一覧、成功・失敗、切断・再接続を実機検証してください。Open WebUIは管理者によるMCP接続設定が必要です。

## 7. RAG・研究機能に必要な設計

[rag_service.py](../backend/src/research_agent/services/rag_service.py) と [report_service.py](../backend/src/research_agent/services/report_service.py) は空です。[Compose](../container_arm/docker-compose.yml#L73) のQdrantと [backend依存](../backend/pyproject.toml) のQdrantクライアントは存在しますが、backend実行経路からのRAG利用はありません。

最低限、以下を一連の処理として実装・評価する必要があります。

1. **収集:** 検索メタデータと本文を区別し、対象URL・形式・ライセンス・アクセス権を確認。すべての論文本文がAPIから取得できるとは限りません。
2. **抽出・分割:** PDF／HTML等からテキストを抽出し、本文品質とサイズを確認してチャンク化。文書ID、版、ページ、URL、取得日を保持します。
3. **埋め込み・保存:** ローカルのembeddingモデルを選び、チャンクをベクトル化してQdrantに保存。モデル名・バージョン・次元・文書版を管理します。
4. **検索・統合:** クエリにも同じembeddingモデルを使用し、関連チャンクを検索。必要に応じてキーワード検索、再ランキング、出典単位の重複排除とトークン予算を設けます。
5. **回答・引用:** 根拠と出典をモデルへ渡し、取得できなかった内容や部分失敗を明示。引用の存在・対応を検証します。
6. **更新・削除・評価:** 文書変更時の再索引、削除の伝播、バックアップ、権限の継承、検索精度・引用妥当性・回帰テストを整備します。

Ollamaにはembedding APIがあり、既存のOllama基盤を利用する選択肢があります。ただし適切なモデルの取得・性能確認は別途必要です。Qdrantはベクトルの保存・検索を担いますが、これらの前後処理や正しい引用を自動的に提供するものではありません。

## 8. 導入・実装候補

「必須」は示された機能を実現するための**能力**であり、特定の新規ライブラリや新しいコンテナが必須という意味ではありません。

| 能力・候補 | 現状 | 優先度・採用条件 |
|---|---|---|
| backendのMCPサーバー機能 | 未実装。backendにはMCP Python SDKが依存として存在 | 将来のbackend MCP公開には必須。既存SDKを使うか、MCP側と同じFastMCPを追加するかを選択 |
| arXiv API連携・Atom解析 | 未実装 | arXiv要件に必須。HTTPクライアント＋XML解析、または専用SDKを比較。利用規約・レート制限に従う |
| PubMed / NCBI E-utilities連携 | 未実装 | PubMed要件に必須。HTTP実装またはBiopython等を検討。APIキー・利用制限・取得単位を確認 |
| Crossref REST連携 | 未実装 | Crossref要件に必須。既存HTTPクライアントでも実装可能。DOI正規化、重複排除、利用条件を確認 |
| PDF・HTML・文書抽出 | `pypdf`、`pymupdf`、`python-docx`、BeautifulSoup等は依存に存在。RAG経路は未実装 | 対象文書を取り込む場合に必要。新規ライブラリ追加より既存依存の検証を優先。OCRは画像PDF等が対象の場合のみ追加検討 |
| embeddingモデル | RAG向けのモデル・呼び出し経路は未確認。Ollamaクライアントは存在 | RAGに必要。Ollamaのembedding APIを第一候補とし、必要に応じて `sentence-transformers` 等を比較 |
| ベクトルDB | Qdrantコンテナと `qdrant-client` は導入済み、RAG利用は未実装 | RAGで既存Qdrantを活用する候補。インデックス管理、永続化、権限・バックアップが必要 |
| 文書・メタデータ永続化 | PostgreSQLコンテナ、SQLAlchemy等は存在。研究データ保存経路は未実装 | 文書ID、メタデータ、同期状態、ジョブ履歴が必要になった段階で実装。Qdrantだけに全責務を集約しない |
| 非同期ジョブキュー | Redisクライアント依存はあるが、ComposeにRedisサービスやジョブ基盤はない | 大量取込・長時間調査が必要ならRedis＋ワーカー等を検討。小規模同期処理には必須ではない |
| キャッシュ／レート制御 | Redisクライアント依存は存在、運用経路は未実装 | 取得量・外部API制限に応じて導入。最初は限定的なキャッシュでもよい |
| オーケストレーションフレームワーク | LangChain／LlamaIndex等は本実行経路に未導入 | 分岐・評価・ジョブ管理が複雑になってから比較。既存Python実装で足りる間は必須ではない |
| MCP Inspector・相互運用試験 | 自動化された対象クライアント横断試験は未確認 | MCP公開時に一覧・引数・エラー・トランスポートを検証する候補。製品ごとの実機試験も必要 |
| 監視・トレース | アプリケーションログあり | 複数サービス運用時にOpenTelemetry等を検討。秘密・検索語・文書本文を安易に送信しない |

既存依存・設定の根拠: [backend依存](../backend/pyproject.toml)、[MCP依存](../mcp/pyproject.toml)、[Compose](../container_arm/docker-compose.yml)。

## 9. 推奨ロードマップ

| 段階 | 実施内容 | 完了条件の例 |
|---|---|---|
| 0. 安全性・基盤 | 公開ポート・ログ・認証を整理。既存の失敗テストと環境依存を解消 | 設定を分離したテストが再現可能。公開範囲・ログ方針が明文化される |
| 1. 複数データソース | OpenAlexの契約を整備し、backendから明示的に利用。ソース別の失敗を分類 | モックと必要に応じ実APIで、検索・0件・エラー・出典の結合試験が成功 |
| 2. backend MCP公開 | 6章のA／Bを決定し、限定的なread-onlyツールを公開 | 対象MCPホストで一覧・呼び出し・エラー・再接続を確認。REST互換は別途維持・検証 |
| 3. 研究ソース拡張 | arXiv、PubMed、Crossrefを順次追加し、共通の文献メタデータに正規化 | DOI等による重複処理、元ソース・版・部分失敗を保持 |
| 4. RAG | 文書取込から引用付き回答、更新・削除まで実装 | 固定データセットで検索・引用・削除・アクセス権を評価 |
| 5. 運用拡張 | 長時間処理、認証・認可、監視、バックアップ、負荷・障害対策 | 利用規模に応じたSLO、復旧手順、クライアント互換表を維持 |

順序は依存関係と価値に基づく提案です。backendのMCP公開を先行する場合でも、公開ツールのセキュリティ境界と契約は先に確定します。

## 10. 実装前に決める事項

- 外部MCPホストのLLMとbackend内部Ollamaのどちらが推論・ツール選択・最終回答を担当するか。
- backendから公開するのは高水準の調査か、低水準の取得か、双方か。内部MCPへの直接アクセスも許すか。
- データソースを1サーバー内の複数ツールとして運用するか、権限や障害分離のため独立サービスにするか。
- 調査対象、出典・引用形式、全文取得・保存の範囲、ライセンス、部分失敗や検索0件時の応答。
- ローカル専用か、複数ユーザー／外部ネットワークから利用するか。認証、ファイル権限、機密情報の送信先、ログ保持を含める。
- 対象クライアントのバージョン、接続方式、タイムアウト、同時実行数、レスポンス時間・品質評価基準。

## 11. 参考資料

- [MCPトランスポート仕様](https://modelcontextprotocol.io/specification/2025-11-25/basic/transports)、[MCPツール仕様](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
- [LM Studio MCP](https://lmstudio.ai/docs/app/mcp)、[Open WebUI MCP](https://docs.openwebui.com/features/extensibility/mcp/)、[VS Code MCP](https://code.visualstudio.com/docs/agent-customization/mcp-servers)、[Claude DesktopのローカルMCP](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop)
- [OpenAlex API](https://help.openalex.org/api/)、[arXiv API](https://info.arxiv.org/help/api/user-manual.html)、[NCBI E-utilities](https://www.ncbi.nlm.nih.gov/books/NBK25497/)、[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/)
- [Ollama embeddings](https://docs.ollama.com/capabilities/embeddings)

NCBIの資料は今回の自動取得時にブラウザ確認画面が返されたため、詳細な利用制限や認証条件は実装時に公式資料を別途確認してください。
