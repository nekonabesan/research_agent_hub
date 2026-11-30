"""
make mcp-test-file tests/unit/service/test_openalex_service.py
"""
import asyncio
import httpx
import json
import os
import unittest

from collections.abc import (
    Awaitable, 
    Callable, 
    Sequence
)
from unittest.mock import AsyncMock, patch

from research_agent_mcp.models.openalex import (
    OpenAlexSearchMode,
    OpenAlexError,
    OpenAlexTimeoutError,
    OpenAlexWork,
)
from research_agent_mcp.services.openalex_service import (
    OpenAlexSearchService,
    OpenAlexSemanticSearchService,
    OpenAlexHybridSearchService,
    OpenAlexMapper,
)


class TestOpenAlexSearchService(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.api_key = os.getenv("OPENALEX_API_KEY")
        # 1. モックレスポンスを返すハンドラ関数を定義
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status_code=200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org",
                            "title": "Test Paper Title",
                            # OpenAlexMapper.to_work() が必要とする他のフィールドがあればここに追加
                        }
                    ]
                },
            )

        # 2. AsyncClient ではなく httpx.MockTransport を作成して渡す
        transport = httpx.MockTransport(handler)
        self.service: OpenAlexSearchService = OpenAlexSearchService(
            timeout_seconds=30,
            api_key=self.api_key,
            transport=transport
        )

    # 1. 論文検索テスト
    async def test_search(self):
        works = await self.service.search(query="test")
        # 検索結果が少なくとも1件存在することを確認する
        self.assertGreaterEqual(len(works), 1)
        self.assertIsInstance(works, list)
        for work in works:
            self.assertIsInstance(work, OpenAlexWork)

    # 1. abstract復元テスト
    async def test_restore_abstract(self):
        # OpenAlexMapper.to_work() を使用して OpenAlexWork オブジェクトを生成する
        work = OpenAlexMapper.to_work(
            {
                "id": "https://openalex.org/W1",
                "title": "Test",
                "abstract_inverted_index": {
                    "Model": [0],
                    "Predictive": [1],
                    "Control": [2],
                },
            }
        )
        # abstractが正しく復元されていることを確認する
        self.assertEqual(
            work.abstract,
            "Model Predictive Control",
        )

    # 2. relevance_score取得
    async def test_relevance_score(self):
        # OpenAlexMapper.to_work() を使用して OpenAlexWork オブジェクトを生成する
        work = OpenAlexMapper.to_work(
            {
                "id": "https://openalex.org/W1",
                "title": "Test",
                "relevance_score": 123.45,
            }
        )
        # relevance_scoreが正しく取得できていることを確認する
        self.assertEqual(
            work.relevance_score,
            123.45,
        )

    # 3. OA属性取得
    async def test_open_access(self):
        # OpenAlexMapper.to_work() を使用して OpenAlexWork オブジェクトを生成する
        work = OpenAlexMapper.to_work(
            {
                "id": "https://openalex.org/W1",
                "title": "Test",
                "open_access": {
                    "is_oa": True,
                },
                "has_fulltext": True,
            }
        )
        # OA属性が正しく取得できていることを確認する
        self.assertTrue(work.is_oa)
        self.assertTrue(work.has_fulltext)

    # 4. Search Mode確認
    async def test_keyword_search_mode(self):
        captured = {}

        def handler(
            request: httpx.Request,
        ) -> httpx.Response:
            """
            ハンドラ関数。リクエストを受け取り、URLをキャプチャしてモックレスポンスを返す。
            """
            captured["url"] = str(request.url)
            # URLをキャプチャして後で検証する
            return httpx.Response(
                200,
                json={"results": []},
            )
        # OpenAlexSearchService をモックトランスポートで初期化する
        service = OpenAlexSearchService(
            transport=httpx.MockTransport(handler),
        )
        # 検索を実行してURLをキャプチャする
        await service.search(
            query="llm",
            mode=OpenAlexSearchMode.KEYWORD,
        )
        # キャプチャしたURLに検索クエリが含まれていることを確認する
        self.assertIn("search=llm", captured["url"])

    # 5. Semantic Search確認
    async def test_semantic_search_mode(self):
        captured = {}
        # ハンドラ関数を定義してリクエストURLをキャプチャする
        def handler(
            request: httpx.Request,
        ) -> httpx.Response:
            """
            ハンドラ関数。リクエストを受け取り、URLをキャプチャしてモックレスポンスを返す。
            """
            captured["url"] = str(request.url)
            # URLをキャプチャして後で検証する
            return httpx.Response(
                200,
                json={"results": []},
            )
        # OpenAlexSearchService をモックトランスポートで初期化する
        service = OpenAlexSearchService(
            transport=httpx.MockTransport(handler),
        )
        # 検索を実行してURLをキャプチャする
        await service.search(
            query="llm robotics",
            mode=OpenAlexSearchMode.SEMANTIC,
        )
        # キャプチャしたURLにsemantic検索モードが含まれていることを確認する
        self.assertIn("search.semantic", captured["url"], "URLにsemantic検索モードが含まれていません")

    # 6. rerankパラメータ
    async def test_rerank(self):
        captured = {}
        # ハンドラ関数を定義してリクエストURLをキャプチャする
        def handler(
            request: httpx.Request,
        ) -> httpx.Response:
            """
            ハンドラ関数。リクエストを受け取り、URLをキャプチャしてモックレスポンスを返す。
            """
            captured["url"] = str(request.url)
            # URLをキャプチャして後で検証する
            return httpx.Response(
                200,
                json={"results": []},
            )
        # OpenAlexSearchService をモックトランスポートで初期化する
        service = OpenAlexSearchService(
            transport=httpx.MockTransport(handler),
        )
        # rerankパラメータを指定して検索を実行する
        await service.search(query="llm", rerank=True)
        # キャプチャしたURLにrerankパラメータが含まれていることを確認する
        self.assertIn("rerank=true", captured["url"])

    # 7. Timeout例外
    async def test_timeout(self):
        # タイムアウトを発生させるモックハンドラを定義する
        async def failing(request: httpx.Request):
            raise httpx.TimeoutException("Request timed out", request=request)
        # OpenAlexSearchService をモックトランスポートで初期化する
        service = OpenAlexSearchService(
            transport=httpx.MockTransport(failing),
        )
        # タイムアウト例外が発生することを確認する
        with self.assertRaises(OpenAlexTimeoutError):
            # タイムアウトが発生することを確認するための検索実行
            await service.search(query="test")

    # 8. 不正レスポンス
    async def test_invalid_response(self):
        # ハンドラ関数を定義して不正レスポンスを返す
        def handler(request: httpx.Request,) -> httpx.Response:
            return httpx.Response(200, json={})
        # OpenAlexSearchService をモックトランスポートで初期化する
        service = OpenAlexSearchService(
            transport=httpx.MockTransport(handler),
        )
        # 不正レスポンスが発生することを確認する
        with self.assertRaises(OpenAlexError):
            # 不正レスポンスを返すハンドラを使用して検索を実行
            await service.search(query="test")
        

class TestOpenAlexSemanticSearchService(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.api_key = os.getenv("OPENALEX_API_KEY")
        # 1. モックレスポンスを返すハンドラ関数を定義
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status_code=200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org",
                            "title": "Test Paper Title",
                            # OpenAlexMapper.to_work() が必要とする他のフィールドがあればここに追加
                        }
                    ]
                },
            )
        # モックトランスポートを作成
        transport = httpx.MockTransport(handler)
        self.openalex_search_service: OpenAlexSearchService = OpenAlexSearchService(
            timeout_seconds=30,
            api_key=self.api_key,
            transport=transport
        )
        # OpenAlexSemanticSearchService を初期化
        self.service: OpenAlexSemanticSearchService = OpenAlexSemanticSearchService(
            search_service=self.openalex_search_service
        )

    # 1. 検索テスト
    async def test_search(self):
        # 1. 検索を実行して結果を取得
        response = await self.service.search(query="test")
        self.assertIsInstance(response, Sequence)
        for page in response:
            self.assertIsInstance(page, OpenAlexWork)

class TestOpenAlexHybridSearchService(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.api_key = os.getenv("OPENALEX_API_KEY")
        # 1. モックレスポンスを返すハンドラ関数を定義
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                status_code=200,
                json={
                    "results": [
                        {
                            "id": "https://openalex.org",
                            "title": "Test Paper Title",
                            # OpenAlexMapper.to_work() が必要とする他のフィールドがあればここに追加
                        }
                    ]
                },
            )
        # モックトランスポートを作成
        transport = httpx.MockTransport(handler)
        self.openalex_search_service: OpenAlexSearchService = OpenAlexSearchService(
            timeout_seconds=30,
            api_key=self.api_key,
            transport=transport
        )
        # OpenAlexHybridSearchService を初期化
        self.service: OpenAlexHybridSearchService = OpenAlexHybridSearchService(
            search_service=self.openalex_search_service
        )

    # 1. 検索テスト
    async def test_search(self):
        # 1. 検索を実行して結果を取得
        response = await self.service.search(query="test")
        self.assertIsInstance(response, Sequence)
        for page in response:
            self.assertIsInstance(page, OpenAlexWork)

