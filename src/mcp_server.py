"""Zero-dependency Model Context Protocol (MCP) Server for Domain Intelligence.

Implements JSON-RPC 2.0 MCP (`2024-11-05`) over both:
- `stdio` (default, for Claude Desktop, Cursor, Antigravity, MCPize CLI)
- `--http --port 8080` (for remote HTTP/Apify Standby/MCPize cloud hosting)

Exposed MCP tools:
1. `analyze_domain`: Full B2B intel on a single domain (email provider, hidden DNS SaaS, web stack, security score, llms.txt & AI bot policy).
2. `analyze_domains_batch`: Concurrent B2B enrichment for up to 50 domains at once.
"""

from __future__ import annotations

import argparse
import http.server
import json
import socketserver
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.analyzer import AnalysisOptions, analyze_domain, analyze_domains_batch

SERVER_INFO = {
    "name": "domain-intel-mcp",
    "version": "1.0.0",
}
PROTOCOL_VERSION = "2024-11-05"

TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "name": "analyze_domain",
        "description": (
            "Audit a company domain for email provider (Google Workspace/Microsoft 365), "
            "hidden internal SaaS from DNS TXT records (HubSpot, Stripe, Salesforce, Slack, etc.), "
            "web tech stack, SPF/DMARC/TLS security score (0-100), and AI-readiness (llms.txt & GPTBot/ClaudeBot policy)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "domain": {
                    "type": "string",
                    "description": "Target company domain or URL (e.g. 'stripe.com').",
                },
                "include_dns": {"type": "boolean", "default": True},
                "include_ai_readiness": {"type": "boolean", "default": True},
                "include_tls": {"type": "boolean", "default": True},
            },
            "required": ["domain"],
        },
    },
    {
        "name": "analyze_domains_batch",
        "description": (
            "Enrich up to 50 B2B company domains in parallel with email provider, hidden SaaS, "
            "web tech stack, security score, and AI-readiness signals."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "domains": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "List of company domains or URLs (max 50 per batch).",
                },
                "include_dns": {"type": "boolean", "default": True},
                "include_ai_readiness": {"type": "boolean", "default": True},
                "include_tls": {"type": "boolean", "default": True},
            },
            "required": ["domains"],
        },
    },
]


def handle_mcp_request(msg: dict[str, Any]) -> dict[str, Any] | None:
    """Process a single JSON-RPC 2.0 MCP message and return response dict (or None for notifications)."""
    req_id = msg.get("id")
    method = msg.get("method", "")
    params = msg.get("params") or {}

    if method == "notifications/initialized":
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }

    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SPEC}}

    if method == "tools/call":
        tool_name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if tool_name == "analyze_domain":
                domain = str(args.get("domain", "")).strip()
                if not domain:
                    raise ValueError("Missing required argument: domain")
                opts = AnalysisOptions(
                    include_dns=bool(args.get("include_dns", True)),
                    include_ai_readiness=bool(args.get("include_ai_readiness", True)),
                    include_tls=bool(args.get("include_tls", True)),
                )
                data = analyze_domain(domain, opts)
            elif tool_name == "analyze_domains_batch":
                domains = args.get("domains") or []
                if not isinstance(domains, list) or not domains:
                    raise ValueError("Missing required non-empty list argument: domains")
                domains = [str(d) for d in domains[:50]]
                opts = AnalysisOptions(
                    include_dns=bool(args.get("include_dns", True)),
                    include_ai_readiness=bool(args.get("include_ai_readiness", True)),
                    include_tls=bool(args.get("include_tls", True)),
                )
                data = analyze_domains_batch(domains, opts, max_concurrency=10)
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
                }

            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, indent=2, ensure_ascii=False)}],
                    "structuredContent": data if isinstance(data, dict) else {"results": data},
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def serve_stdio() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_mcp_request(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


class _McpHttpHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", **SERVER_INFO}).encode())
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            msg = json.loads(raw)
        except json.JSONDecodeError as exc:
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}).encode())
            return

        resp = handle_mcp_request(msg)
        if resp is None:
            self.send_response(204)
            self.end_headers()
            return

        body = json.dumps(resp, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def serve_http(host: str, port: int) -> None:
    with socketserver.ThreadingTCPServer((host, port), _McpHttpHandler) as httpd:
        print(f"[domain-intel-mcp] Listening on http://{host}:{port} (POST / for JSON-RPC, GET /health)")
        httpd.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Domain Intel MCP Server (stdio or HTTP JSON-RPC).")
    parser.add_argument("--http", action="store_true", help="Run as HTTP MCP server instead of stdio")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host for HTTP mode")
    parser.add_argument("--port", type=int, default=8080, help="Bind port for HTTP mode")
    args = parser.parse_args()

    if args.http:
        serve_http(args.host, args.port)
    else:
        serve_stdio()


if __name__ == "__main__":
    main()
