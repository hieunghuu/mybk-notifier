import asyncio
from collections.abc import Callable
from typing import Any

from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from hcmut_whisperer.api.jobs import Jobs
from hcmut_whisperer.core.store import Store


class McpEndpoint:
    """Answers MCP requests. The MCP library is loaded by the first one, to keep idle memory low."""

    def __init__(self, store: Store, jobs: Jobs, on_change: Callable[[], None]) -> None:
        self._store = store
        self._jobs = jobs
        self._on_change = on_change
        self._loading = asyncio.Lock()
        self._create_manager: Callable[[], Any] | None = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async with self._loading:
            if self._create_manager is None:
                self._create_manager = await run_in_threadpool(self._load)
        # Each request stands alone, so there is no session to keep open between them.
        manager = self._create_manager()
        async with manager.run():
            await manager.handle_request(scope, receive, send)

    def _load(self) -> Callable[[], Any]:
        from mcp.server.streamable_http_manager import StreamableHTTPSessionManager

        from hcmut_whisperer.mcp_server.tools import create_server

        server = create_server(self._store, self._jobs, self._on_change)
        return lambda: StreamableHTTPSessionManager(
            server._mcp_server, json_response=True, stateless=True
        )
