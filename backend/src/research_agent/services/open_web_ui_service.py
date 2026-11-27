import logging
from typing import Any
import httpx
from research_agent.config.settings import settings

logger = logging.getLogger(__name__)


class OpenWebUIService:

    def __init__(
        self, 
        timeout: float = 30.0
    ) -> None:
        self._base_url = settings.openwebui_url
        self._timeout = timeout
        self._api_key = settings.openwebui_api_key
        # クライアントをインスタンスで保持し、コネクションプールを有効化
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
            headers={
                "Authorization": f"Bearer {self._api_key}",
            },
        )

    async def close(self) -> None:
        """アプリケーション終了時などにコネクションを明示的に閉じる"""
        await self._client.aclose()

    async def __aenter__(self) -> "OpenWebUIService":
        return self

    async def __aexit__(
        self, 
        exc_type: Any, 
        exc_val: Any, 
        exc_tb: Any
    ) -> None:
        await self.close()

    async def _request(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            response = await self._client.request(
                method=method,
                url=url,
                params=params,
                json=json,
            )
            # ステータスコードが 2xx 以外の場合は例外を発生させる前にログを出力するなどの処理を追加可能
            response.raise_for_status()
            # 204 No Content や空レスポンスへの対策
            if response.status_code == 204 or not response.content:
                logger.warning("Empty response for %s %s", method, url)
                return {}
            return response.json()

        except httpx.HTTPStatusError as e:
            logger.error(
                "Open WebUI API error: %s %s -> %d %s",
                method,
                url,
                e.response.status_code,
                e.response.text,
            )
            raise
        except httpx.RequestError as e:
            logger.error(
                "Open WebUI connection error: %s %s -> %s", method, url, e
            )
            raise

    async def get_request(
        self, 
        url: str, 
        params: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return await self._request("GET", url, params=params)

    async def post_request(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        # params と json (data) を明確に分離
        return await self._request("POST", url, params=params, json=data)

    async def put_request(
        self,
        url: str,
        data: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        return await self._request("PUT", url, params=params, json=data)

    async def delete_request(
        self, url: str, params: dict[str, Any] | None = None
    ) -> Any:
        return await self._request("DELETE", url, params=params)

