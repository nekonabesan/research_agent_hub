import logging

import httpx

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)


class HttpxRequestClient(RequestClient):

    async def _request(
        self,
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        try:
            async with httpx.AsyncClient(
                timeout=30,
                headers={
                    "User-Agent": "research-agent-mcp/1.0",
                },
                follow_redirects=True,
            ) as client:
                response = await client.request(
                    method=method,
                    url=url,
                    json=data,
                )

                return RequestResponse(
                    url=str(response.url),
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    content=response.content,
                )
        except httpx.TimeoutException as e:
            logger.warning("Httpx request timed out for %s: %s", url, e)
            raise RequestClientError(f"Request timed out: {url}") from e
        except httpx.RequestError as e:
            logger.error("Httpx request error during %s %s: %s", method, url, e)
            raise RequestClientError(f"HTTP request failed: {e}") from e

    async def get(
        self,
        url: str,
    ) -> RequestResponse:
        return await self._request(
            method="GET",
            url=url,
        )

    async def post(
        self,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        return await self._request(
            method="POST",
            url=url,
            data=data,
        )

    async def download(
        self,
        url: str,
    ) -> RequestResponse:
        return await self._request(
            method="GET",
            url=url,
        )
