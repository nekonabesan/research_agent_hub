from abc import ABC
from abc import abstractmethod

from research_agent_mcp.models.request_models import RequestResponse


class RequestClientError(Exception):
    """
    すべてのRequestClient実装で共通して送出する基底例外
    """

class RequestClient(ABC):

    @abstractmethod
    async def _request(
        self,
        method: str,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        raise NotImplementedError

    @abstractmethod
    async def get(
        self,
        url: str,
    ) -> RequestResponse:
        raise NotImplementedError

    @abstractmethod
    async def post(
        self,
        url: str,
        data: dict | None = None,
    ) -> RequestResponse:
        raise NotImplementedError

    @abstractmethod
    async def download(
        self,
        url: str,
    ) -> RequestResponse:
        raise NotImplementedError