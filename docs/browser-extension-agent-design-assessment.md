# Browser Extension Link AI Agent Design Assessment

調査対象は現行リポジトリです。結論として、提示された設計は「要件の一部を追加実装することで実現可能」です。ただし、現行の処理経路をそのまま流用する形では不完全であり、バックエンド内ツールとブラウザ実行ツールを明確に分離し、さらに非同期アップロード待ちではなくバックエンドがクライアントからのTool Resultを受け取って再推論する方式への変更が必要です。

## 結論

| 評価項目 | 結論 |
|---|---|
| 全体としての実現可否 | 条件付きで可能 |
| 現行コードだけでの実現可否 | 不可能 |
| `chrome.downloads.download()` による取得 | 一般に可能。ただし許可、Cookie制約、リダイレクト、保存先制限を考慮する必要あり |
| Frontendから拡張機能へ指示 | window.postMessageで可能。ただし現行コードには連携実装がない |
| Backendのツール呼び出し停止と再開 | 未実装。現行コードではTool Callをクライアントへ返した後に終了する |
| BackendからMCPへブラウザ取得ファイルを渡す | アップロードAPIとtask_id待受けがなく、現行実装では不可能 |
| MCPでの構造化処理 | 既存のPDF/Docling処理を再利用可能 |
| 1ターンでの完全完結 | 再開フロー、タイムアウト、再送、認証を追加しないと不可能 |

## 現行システムとの対応

### 実装済み

- BackendはOpenAI互換の `/v1/chat/completions` を提供し、SSEストリーミングも実装しています。[chat.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/api/chat.py:53)
- MCPをStreamable HTTPで呼び出し、許可ツールをLLMへ公開できます。[mcp_service.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/services/mcp_service.py:51)
- MCPには `get_pdf` があり、サーバー側でPDFをダウンロードし、Doclingで構造化します。[get_pdf.py](/Users/sheepdog/research_agent_hub/mcp/src/research_agent_mcp/tools/get_pdf.py:15)
- サーバー側PDFダウンロードはUUID名で保存し、[download_pdf_service.py](/Users/sheepdog/research_agent_hub/mcp/src/research_agent_mcp/services/download_pdf_service.py:16)共有ワークスペース配下に格納します。
- ファイル読み取りはワークスペースルート外を拒否します。[filesystem_service.py](/Users/sheepdog/research_agent_hub/mcp/src/research_agent_mcp/services/filesystem_service.py:20)
- クライアント管理ツールを検出すると、BackendはTool Callをクライアントへ返してストリームを終了します。[completion_service.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/services/completion_service.py:233)
- RedisベースのTool Context保存クラスは存在します。[tool_context.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/services/tool_context.py:23)

### 未実装または不足

1. Chrome拡張機能のソース一式（manifest、background、content script）はリポジトリ内に存在しません。
2. Reactから拡張機能へ指示する `window.postMessage` と、拡張機能からFrontendへ完了通知する経路がありません。
3. `POST /api/upload?task_id=xxx` 相当のアップロードAPIがありません。
4. Backendの `pending_tasks[task_id]` と `asyncio.Event` 待受けがありません。
5. MCPへアップロード済みファイルを渡す処理と、ブラウザ取得ファイル専用のツール実装がありません。
6. Tool Context保存クラスは定義されていますが、Tool Call分岐では `save()` を呼んでおらず、次回リクエストでは `load()` を呼んでいません。[completion_service.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/services/completion_service.py:232)
7. 現行Frontendはチャット履歴の取得のみであり、`/v1/chat/completions`への送信、SSE処理、Tool Result再送の実装が見当たりません。[chatApi.ts](/Users/sheepdog/research_agent_hub/frontend/src/features/chat/api/chatApi.ts:1)

## 技術的課題

### 1. ブラウザ取得とサーバー取得の責務分離

現行の `get_pdf` はBackend/MCPコンテナ内の `httpx` がサーバー側ネットワークから取得します。[download_pdf_service.py](/Users/sheepdog/research_agent_hub/mcp/src/research_agent_mcp/services/download_pdf_service.py:28)

ブラウザのCookie・ログイン状態を利用する要件では、同じ `get_pdf` をブラウザへ委譲するか、別名ツールとしてブラウザ用ツールを定義する必要があります。既存名を混在させると、サーバー実行の可否とブラウザ実行の可否を区別できず、失敗時の再試行や権限説明も複雑になります。

推奨:

- サーバー処理: `get_pdf` は後方互換ツールとして維持
- ブラウザ処理: `download_external_file` 等の別ツールを追加
- MCP `get_pdf` はブラウザアップロード済みファイルを処理する別入口に変更、または既存の構造化処理を共通化

### 2. 長時間HTTP接続を長時間保持する設計は不適切

提示された `asyncio.Event.wait()` は単一プロセス内メモリに依存し、以下の問題があります。

- FastAPIワーカーをまたぐと待受けとアップロード処理が分断される
- プロセス再起動で状態が消える
- 複数レプリカではtask_idをRedisへ保存しても待機HTTP接続のピン留めが必要になる
- SSE/WebSocket接続のタイムアウト、プロキシのアイドルタイムアウト、ブラウザ切断により不安定になる
- HTTPリクエストを最大60秒以上保持するとスレッド・ワーカー・プロキシ資源を消費する

また、Open WebUIのFunctions内部で任意の接続待機を行う方式は、現行の `/v1/chat/completions` 非同期ジェネレーターとの責務境界から外れます。

### 3. 推奨方式: クライアントTool Result再送方式

提示された「1ターン完結」は、Backend内でHTTP接続を保持せず、標準的なチャットTool Callingプロトコルで実現できます。

推奨フロー:

1. Backendがブラウザ管理ツールのTool Callを返す。
2. BackendがRedisに内部メッセージ履歴とtool_call_idを保存する。
3. React/拡張機能がファイルを取得する。
4. ReactがファイルをBackendへアップロードし、成功時にTool Resultを含む `/v1/chat/completions` リクエストを再送する。
5. Backendが保存済みの内部メッセージ履歴を復元し、アップロードファイルをMCPへ渡す。
6. MCP結果をTool MessageとしてLLMへ渡し、再推論して最終回答を返す。

この方式は、既存のRedis Tool ContextストアとクライアントTool Resultのモデル設計を活用できます。現行の[pending tasks待受けコード](/Users/sheepdog/research_agent_hub/backend/src/research_agent/services/tool_context.py:23)はありませんが、`save/load`を実装に接続する必要があります。

### 4. `chrome.downloads`の制約

- `chrome.downloads.download()` はブラウザのダウンロード履歴を生成し、ファイル名衝突や保存先設定の影響を受けます。
- 既定では「ダウンロード完了通知」だけでなく、ダウンロード中断・キャンセル・エラーを処理する必要があります。
- `onChanged`だけではファイル内容や完全な保存パスを安全に扱えないため、`onDeterminingFilename`やダウンロードアイテム情報を併用し、許可された保存先に限定する設計が必要です。
- ブラウザ拡張機能はディスク上の任意パスを直接読み取る権限を持たないため、完了後に対象URLを再度`fetch`してBlob化する設計は不確実です。ダウンロード保存先からの読み取りには`nativeMessaging`やFile System Access等の別設計が必要です。
- 重要な実装点として、完了後のBlob取得は元URLへ対する認証が必要で、単純な`fetch(taskInfo.url)`でCookieや認証ヘッダーを保証できません。`credentials: "include"`などを検討しつつ、Cookieのサードパーティ制限・SameSite・拡張機能オリジンと対象サイトオリジンの関係を確認する必要があります。
- ダウンロードが対象ドメインのリダイレクト・署名付きURL・ワンタイムURLで失敗する場合があります。

結論: 取得方法は、ダウンロード完了後の再fetchではなく、拡張機能のバックグラウンドで元リクエストを直接Blob化・アップロードする方式を優先するか、より適切なブラウザAPI経由で保存データを取得する設計にします。

### 5. 拡張機能のセキュリティ

- `window.postMessage`は任意の同一オリジンページからも送信可能です。Content Scriptは`event.source === window`と送信元オリジンを検証し、nonce/HMACではなく拡張機能のみが理解できるランタイムメッセージへ変換する必要があります。
- 現行BackendのCORSは `allow_origins=["*"]`かつ`allow_credentials=True`です。[main.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/main.py:14)本番では許可オリジンを明示し、拡張機能オリジンとFrontendオリジンを分離してください。
- 拡張機能へ`<all_urls>`を付与すると影響範囲が大きくなります。対象ドメインを明示し、BackendアップロードAPIは署名付きtask_idと認証トークンで保護する必要があります。
- task_idは推測困難にし、短TTL・1回限り・ユーザーセッション紐付け・アップロードサイズ上限・MIME検証を実装する必要があります。
- URLを任意に受け付けると、拡張機能をSSRF/ファイル取得の中継に悪用される可能性があります。許可ドメイン、スキーマ、リダイレクト先、最大サイズをBackend側で検証します。
- ダウンロードしたファイルを共有ワークスペースに保存する場合、ファイル名・パス・所有者・テナントを分離し、ファイル種別とマルウェアを検査します。

### 6. 分離されたTool Resultの整合性

現行のChatMessage検証ではtool結果は`tool_call_id`と文字列コンテンツを要求します。[openai_chat.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/models/openai_chat.py:40)

ブラウザへのTool Callとtool結果の再送時は、以下を厳密に検証する必要があります。

- assistant tool_callsとtool roleの並び順
- tool_call_idの重複・不正
- 複数Tool Callに対する結果の件数・ID一致
- 初回リクエスト履歴のフィンガープリント
- Redis Tool ContextのTTLと失敗時エラー

Tool Context実装とテストは存在しますが、完了サービスに組み込まれていません。[test_openai_chat.py](/Users/sheepdog/research_agent_hub/backend/tests/unit/api/test_openai_chat.py:124)

### 7. タイムアウトと障害時の挙動

- Tool Call応答後にクライアントが結果を返さない場合、ユーザーはリクエストを再実行するか、明示的にキャンセルする必要があります。
- RedisのTTLは最大セッション保持時間より短く設計し、期限切れ時に再検索を促すべきです。
- 拡張機能のダウンロード失敗、アップロード失敗、MCPタイムアウト、DoclingタイムアウトをそれぞれTool Resultとして返し、LLMが代替回答できるようにします。
- 現行のTool Call上限は内部ツールだけのカウントです。[chat_service.py](/Users/sheepdog/research_agent_hub/backend/src/research_agent/services/chat_service.py:120)ブラウザTool Call、再試行、再推論を含むターン上限を別途定義する必要があります。

## 実現不可能または変更必須の要件

### 明示的に実現不可能な要件

- 「`window.postMessage`だけでダウンロード完了済みファイルのローカルパスへ直接アクセスする」は実現できません。拡張機能からBlobまたはアップロード可能なバイト列に変換する必要があります。
- 「任意の外部URLを拡張機能から追加操作なく取得する」はブラウザのダウンロード許可、対象サイトの認証・CORS・リダイレクト・保存ポリシーの制約により保証できません。
- 「Backend内の `asyncio.Event`を複数ワーカー・複数レプリカで安全に共有する」は現行構成では不可能です。Redisイベントではなく、Tool Result再送を推奨します。
- 「Chrome拡張機能なしでユーザーのブラウザセッションCookieを利用する」は実現できません。

### 設計変更が必要な要件

- MCPへファイルを直接渡す方式を、ブラウザアップロード後のツール再開方式に変更する。
- Backendの待機接続を維持する方式を、短時間の通常のチャットリクエストに分割する。
- 現行のサーバー側 `get_pdf` をブラウザ取得専用ツールへ置換せず、用途別ツールとして併存させる。
- Reactの現行チャット実装に、Tool Call認識・拡張機能指示・アップロード・Tool Result再送を追加する。
- 既存の `MCP_FILESYSTEM_ROOT=/workspace` を利用するが、アップロードファイルごとのディレクトリをtask_idから生成し、ユーザー・セッション境界を分離する。

## 推奨アーキテクチャ

```text
[React]
  | POST /v1/chat/completions
  v
[Backend]
  | LLM tool call (download_external_file)
  v
[React]
  | chrome.runtime.sendMessage
  v
[Chrome Content/Background Script]
  | chrome.downloads.download / direct fetch
  v
[Backend POST /api/browser-upload]
  | task_id, tool_call_id, auth, file
  v
[Backend]
  | MCP call_tool (structured document)
  v
[MCP + Docling]
  | structured output
  v
[Backend]
  | POST /v1/chat/completions (tool message)
  v
[LLM]
  | final answer
  v
[React/SSE]
```

推奨するエンドポイントと責務:

- `POST /v1/chat/completions`: Tool Callの開始と再推論
- `POST /api/browser-files`: 認証済みアップロード、task_id検証、サイズ/MIME検証
- `GET /api/browser-tasks/{task_id}`: 任意。拡張機能がアップロード状態を確認する場合のみ
- MCPツール: アップロード済みファイルの構造化

## 実装優先順位

### P0: まず接続フローを成立させる

1. Chrome拡張機能プロジェクトを追加し、manifest、background、content scriptを実装する。
2. クライアント管理ツール名をBackendとReactで統一する。
3. BackendのTool Context `save/load`をCompletionServiceへ接続する。
4. Tool Callを受けた後のクライアント再送リクエストで内部履歴を復元する。
5. アップロードAPIを追加し、task_id・tool_call_id・認証・サイズ・MIMEを検証する。

### P1: MCP構造化を接続する

1. アップロード済みファイルをワークスペース配下へtask_id別に保存する。
2. MCPにアップロード済みファイルを構造化する専用ツールまたは既存処理の注入口を追加する。
3. 構造化失敗時はTool Messageに失敗結果を入れ、LLMへ代替回答を指示する。

### P2: セキュリティと運用を強化する

1. `<all_urls>`を対象ドメインへ縮小する。
2. CORS許可オリジンを明示する。
3. task_idにTTL、単一利用、セッション紐付け、アップロード上限を設定する。
4. ダウンロードキャンセル、ネットワークエラー、リダイレクト、タイムアウトを可視化する。
5. プロセス再起動・複数Backendレプリカ・Redis障害のテストを追加する。

## 最小限の検証項目

- ログイン済みサイトからの取得がブラウザセッション経由で成功すること
- ブラウザ拡張機能以外のオリジンからアップロードできないこと
- task_idの再利用、改変、期限切れが拒否されること
- Tool Callに対して複数ファイルを返した場合の順序と結果IDが一致すること
- PDF以外のファイル、巨大ファイル、壊れたファイル、リダイレクト先エラーを適切に処理すること
- Backend再起動後もTool Contextを復元できること
- MCP・Docling・アップロード・LLMのタイムアウトをターン別に確認できること
- SSE接続を切断した後に再接続しても二重処理や二重回答が起きないこと
