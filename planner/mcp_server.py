"""MCP server on /mcp (Streamable HTTP, stateless) for external clients (Claude Code, Claude Desktop...).

Same tools as the assistant chat. Write tools never change the planner: they create a proposal that the user
approves or rejects in the app (Assistant > Proposals). Bearer MCP_TOKEN (default: the app token).
"""
import json
import secrets
from contextlib import asynccontextmanager

import anyio
from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings

from . import config, tools

MAX_RESULT_CHARS = 60_000
INSTRUCTIONS = (
    "Goal planner dell'utente (tema System, stile RPG): obiettivi dell'anno con priorità P1-P3, roadmap, piano "
    "della settimana, attività con XP, livello, statistiche e classe. Date locali (Europe/Rome), formato YYYY-MM-DD. "
    "I tool di scrittura non modificano i dati: creano una proposta che l'utente approva o rifiuta nell'app "
    "(Assistant > Proposals). Dopo averne creata una, digli che la trova nell'app; non dire che la modifica è fatta."
)
PROPOSAL_NOTE = "\n\nVia MCP this only creates a PENDING proposal: the user approves or rejects it in the app."


async def _list_tools(_ctx, _params) -> types.ListToolsResult:
    out = []
    for t in tools.TOOLS:
        out.append(types.Tool(
            name=t["name"], description=t["description"] + (PROPOSAL_NOTE if t["write"] else ""),
            input_schema=tools.schema(t),
            annotations=types.ToolAnnotations(read_only_hint=not t["write"], destructive_hint=False)))
    return types.ListToolsResult(tools=out)


def _call(name: str, arguments: dict) -> tuple[str, bool]:
    if name not in tools.BY_NAME:
        return f"Tool '{name}' does not exist", True
    try:
        res = tools.call(name, arguments, "mcp")
    except Exception as e:  # a bug in a tool must not bring the server down
        print(f"[mcp] error in {name}: {e!r}", flush=True)
        return f"Internal tool error: {e}", True
    text = json.dumps(res, ensure_ascii=False, default=str)
    if len(text) > MAX_RESULT_CHARS:
        text = "Result too long, first part:\n" + text[:MAX_RESULT_CHARS]
    return text, isinstance(res, dict) and "error" in res and len(res) == 1


async def _call_tool(_ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    text, is_error = await anyio.to_thread.run_sync(_call, params.name, params.arguments or {})
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)], is_error=is_error)


async def _reply(send, status: int, detail: str):
    body = json.dumps({"detail": detail}).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]
    if status == 401:
        headers.append((b"www-authenticate", b"Bearer"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class McpEndpoint:
    """ASGI app on /mcp: checks the token and passes the request to the SDK session manager."""

    def __init__(self):
        self.manager: StreamableHTTPSessionManager | None = None

    @asynccontextmanager
    async def lifespan(self):
        server = Server("goal-planner", version="1.0", instructions=INSTRUCTIONS,
                        on_list_tools=_list_tools, on_call_tool=_call_tool)
        # the SDK's DNS rebinding protection would reject LAN hosts: here the token protects
        self.manager = StreamableHTTPSessionManager(
            app=server, json_response=True, stateless=True,
            security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False))
        async with self.manager.run():
            try:
                yield
            finally:
                self.manager = None

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return
        if not config.MCP_TOKEN:
            return await _reply(send, 503, "MCP_TOKEN not configured on the server")
        auth = dict(scope.get("headers") or []).get(b"authorization", b"")
        if not secrets.compare_digest(auth, f"Bearer {config.MCP_TOKEN}".encode()):
            return await _reply(send, 401, "Invalid MCP token")
        if self.manager is None:
            return await _reply(send, 503, "MCP server not started")
        await self.manager.handle_request(scope, receive, send)


endpoint = McpEndpoint()
