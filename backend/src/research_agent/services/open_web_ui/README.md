# Open WebUI API Integration

## 概要

Research Agent Backend から Open WebUI API を利用するための接続実装。

構成:

```text
Host
 ├─ Frontend
 ├─ Open WebUI      localhost:3000
 └─ Backend         localhost:8001

Docker Network

research_agent_api
    ↓
http://open_webui:8080
    ↓
research_agent_open_webui
```

---

## 認証方式

### Open WebUI の API は Bearer Token 認証を設定
- 設定>認証で"APIキー"を有効化
- 設定>接続で"OpenAI API接続の管理"にコンテナ間通信で有効なURL`http://research_agent_api:8000/v1`を登録


### Open WebUI の管理画面から API Key を生成
設定>アカウント>APIキーで"表示"を押下

例:

```text
sk-xxxxxxxxxxx
```

API 呼び出し時は以下の Header を付与する。

```http
Authorization: Bearer <API_KEY>
```

例:

```bash
curl \
-H "Authorization: Bearer sk-xxxxxxxxxxxxxxxx" \
http://localhost:3000/api/models
```

認証に成功すると以下が返る。

```json
{
  "data": []
}
```

---

## Environment Variables

backend/.env

```env
OPENWEBUI_URL=http://open_webui:8080
OPENWEBUI_API_BEARER_TOKEN=sk-xxxxxxxxxxxxxxxx
```

---

## Docker Compose

api コンテナへ環境変数を渡す。

```yaml
api:
  environment:
    OPENWEBUI_URL: ${OPENWEBUI_URL}
    OPENWEBUI_API_BEARER_TOKEN: ${OPENWEBUI_API_BEARER_TOKEN}
```

確認:

```bash
docker exec -it research_agent_api env | grep OPENWEBUI
```

期待値:

```text
OPENWEBUI_URL=http://open_webui:8080
OPENWEBUI_API_BEARER_TOKEN=sk-xxxxxxxx
```

---

## Open WebUI Service

```python
import httpx

from research_agent.config.settings import settings


class OpenWebUIService:

    def __init__(self) -> None:
        self._base_url = settings.openwebui_url

    async def list_models(self) -> dict:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{self._base_url}/api/models",
                headers={
                    "Authorization": (
                        f"Bearer {settings.openwebui_api_key}"
                    )
                },
            )

            response.raise_for_status()

            return response.json()
```

---

## 実装済み API

### Models

Backend

```http
GET /v1/models
```

Open WebUI

```http
GET /api/models
```

---

### Chat History

Backend

```http
GET /v1/chats/{chat_id}
```

Open WebUI

```http
GET /api/v1/chats/{chat_id}
```

---

## 疎通確認

### Open WebUI

```bash
curl \
-H "Authorization: Bearer sk-xxxxxxxx" \
http://localhost:3000/api/models
```

期待値

```json
{
  "data": []
}
```

---

### Backend Models

```bash
curl \
http://localhost:8001/v1/models
```

期待値

```json
{
  "data": []
}
```

---

### Backend Chat History

```bash
curl \
http://localhost:8001/v1/chats/<CHAT_ID>
```

期待値

```json
{
  "id": "...",
  "title": "...",
  "chat": {
    ...
  }
}
```

---

## 注意事項

### localhost を利用しない

Docker コンテナ間通信では localhost は利用できない。

誤:

```env
OPENWEBUI_URL=http://localhost:3000
```

正:

```env
OPENWEBUI_URL=http://open_webui:8080
```

---

### Open WebUI の接続設定

Open WebUI の OpenAI Compatible Endpoint 設定では以下を使用する。

誤:

```text
http://localhost:8001
```

正:

```text
http://research_agent_api:8000
```

理由:

```text
localhost
```

は Open WebUI コンテナ自身を指すため。

---

## 確認済み事項

- Open WebUI API Key 認証成功
- Backend → Open WebUI 通信成功
- Open WebUI → Backend 通信成功
- `/v1/models` 動作確認済み
- `/v1/chats/{chat_id}` 動作確認済み

---

## 次の実装候補

- `POST /v1/chat/completions`
- Open WebUI Chat Completion API 連携
- Streaming Response 連携
- Chat 作成 API
- Chat 一覧 API