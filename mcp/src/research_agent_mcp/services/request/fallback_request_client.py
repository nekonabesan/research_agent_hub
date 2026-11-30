import logging
from collections.abc import Awaitable, Callable

from research_agent_mcp.models.request_models import RequestResponse
from research_agent_mcp.services.request.request_client import (
    RequestClient,
    RequestClientError,
)

logger = logging.getLogger(__name__)


class FallbackRequestClient(RequestClient):

    def __init__(
        self,
        clients: list[RequestClient],
    ) -> None:
        if not clients:
            # クライアントが空の場合は ValueError を投げる
            raise ValueError("clients must not be empty")
        self._clients = clients

    async def _execute_with_fallback(
        self,
        action: Callable[[RequestClient], Awaitable[RequestResponse]],
        *,
        allow_not_implemented: bool = False,
    ) -> RequestResponse:
        """
        Execute the given action using the available clients, falling back to the next client if an error occurs.

        Args:
            action: A callable that takes a RequestClient and returns an Awaitable of RequestResponse.
            allow_not_implemented: If True, NotImplementedError will be treated as a catchable error and trigger fallback.

        Returns:
            The RequestResponse from the first successful client.

        Raises:
            RequestClientError: If all clients fail.
        """
        errors: list[tuple[str, Exception]] = []
        catchable: tuple[type[Exception], ...] = (
            (RequestClientError, NotImplementedError)
            if allow_not_implemented
            else (RequestClientError,)
        )
        # 各クライアントに対して順次処理を試み、エラーが発生した場合は代替の対応を行う
        for client in self._clients:
            # クライアントの名前を取得してログに使用する
            client_name = type(client).__name__
            try:
                # 該当クライアントでアクションを実行し、成功すれば結果を返す
                return await action(client)
            except catchable as e:
                logger.warning(
                    "Client %s failed (%s: %s). Falling back to next client.",
                    client_name,
                    type(e).__name__,
                    e,
                )
                errors.append((client_name, e))
        # すべてのクライアントで失敗した場合は最後のエラーを元に RequestClientError を投げる
        error_summary = "; ".join(f"{name}: {err}" for name, err in errors)
        # エラーの概要を作成する
        last_error = errors[-1][1]
        # 最後のエラーを取得して、raise 時に使用する
        raise RequestClientError(
            f"All request clients failed ({error_summary})"
        ) from last_error

    async def _request(
        self,
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        """
        Execute an HTTP request using the available clients with fallback.

        Args:
            method: The HTTP method (e.g., "GET", "POST").
            url: The URL to request.
            data: Optional dictionary of data to send with the request.

        Returns:
            The RequestResponse from the first successful client.

        Raises:
            RequestClientError: If all clients fail.
        """
        # HTTP リクエストを実行し、失敗した場合は代替クライアントにフォールバックする
        return await self._execute_with_fallback(
            lambda client: client._request(method=method, url=url, data=data),
        )

    async def get(
        self,
        url: str,
    ) -> RequestResponse:
        """
        Execute a GET request using the available clients with fallback.

        Args:
            url: The URL to request.

        Returns:
            The RequestResponse from the first successful client.

        Raises:
            RequestClientError: If all clients fail.
        """
        # GET リクエストを実行し、失敗した場合は代替クライアントにフォールバックする
        return await self._execute_with_fallback(
            lambda client: client.get(url=url),
        )

    async def post(
        self,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        """
        Execute a POST request using the available clients with fallback.

        Args:
            url: The URL to request.
            data: Optional dictionary of data to send with the request.

        Returns:
            The RequestResponse from the first successful client.

        Raises:
            RequestClientError: If all clients fail.
        """
        # POST リクエストを実行し、失敗した場合は代替クライアントにフォールバックする
        return await self._execute_with_fallback(
            lambda client: client.post(url=url, data=data),
        )

    async def download(
        self,
        url: str,
    ) -> RequestResponse:
        """
        Execute a download request using the available clients with fallback.

        Args:
            url: The URL to request.

        Returns:
            The RequestResponse from the first successful client.

        Raises:
            RequestClientError: If all clients fail.
        """
        # ダウンロードリクエストを実行し、失敗した場合は代替クライアントにフォールバックする
        return await self._execute_with_fallback(
            lambda client: client.download(url=url),
            allow_not_implemented=True,
        )
