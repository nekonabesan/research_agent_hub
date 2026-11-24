"""
make mcp-test-file tests/test_server.py
"""
import asyncio
from pathlib import Path

from fastmcp import Client

from research_agent_mcp.config.settings import Settings
from research_agent_mcp.main import create_server


def test_server_registers_read_tools_and_health(tmp_path: Path) -> None:
    server = create_server(Settings(filesystem_root=tmp_path))

    async def verify_tools() -> None:
        async with Client(server) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools}

            assert names == {
                "health", 
                "list_files", 
                "read_file", 
                "websearch", 
                "openalex_search",
                "openalex_hybrid_search",
            }
            result = await client.call_tool("health", {})
            assert result.data == "ok"

    asyncio.run(verify_tools())


def test_write_tool_is_registered_only_when_enabled(tmp_path: Path) -> None:
    server = create_server(
        Settings(
            filesystem_root=tmp_path,
            filesystem_write_enabled=True,
        )
    )

    async def verify_write_tool() -> None:
        async with Client(server) as client:
            tools = await client.list_tools()
            names = {tool.name for tool in tools}

            assert "write_file" in names
            result = await client.call_tool(
                "write_file",
                {"filepath": "output.txt", "content": "hello"},
            )
            assert result.data == "output.txt"

    asyncio.run(verify_write_tool())
