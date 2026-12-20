"""Comprehensive unit & integration tests for domain-intel-actor and MCP server."""

from __future__ import annotations

import http.server
import json
import socketserver
import sys
import threading
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from src import analyzer, mcp_server  # noqa: E402


class TestDomainParsers(unittest.TestCase):
    def test_normalize_domain_variants(self) -> None:
        self.assertEqual(analyzer.normalize_domain("https://www.Stripe.com/pricing?x=1"), "stripe.com")
        self.assertEqual(analyzer.normalize_domain("founder@linear.app"), "linear.app")
        self.assertEqual(analyzer.normalize_domain("  SHOPIFY.COM/  "), "shopify.com")
        self.assertEqual(analyzer.normalize_domain(""), "")

    def test_dns_intelligence_extracts_email_and_hidden_saas(self) -> None:
        info = analyzer.inspect_dns_records(
            mx_records=["1 aspmx.l.google.com.", "5 alt1.aspmx.l.google.com."],
            txt_records=[
                "v=spf1 include:_spf.google.com include:sendgrid.net -all",
                "hubspot-developer-verification=abc123",
                "stripe-verification=xyz987",
                "atlassian-domain-verification=jira001",
                "openai-domain-verification=oai999",
            ],
            ns_records=["ns1.cloudflare.com.", "ns2.cloudflare.com."],
            dmarc_records=["v=DMARC1; p=reject; rua=mailto:dmarc@example.com"],
        )
        self.assertEqual(info["email_provider"], "Google Workspace")
        self.assertEqual(info["dns_provider"], "Cloudflare")
        self.assertEqual(info["spf_status"], "strict (-all)")
        self.assertEqual(info["dmarc_policy"], "reject")
        for expected in ("HubSpot", "Stripe", "Atlassian (Jira/Confluence)", "OpenAI", "SendGrid"):
            self.assertIn(expected, info["hidden_saas"])

    def test_robots_ai_bot_policy_parsing(self) -> None:
        robots = """
        User-agent: *
        Allow: /

        User-agent: GPTBot
        Disallow: /

        User-agent: ClaudeBot
        Disallow: /private/
        """
        policy = analyzer.parse_robots_ai_policy(robots)
        self.assertEqual(policy["GPTBot"], "blocked")
        self.assertEqual(policy["ClaudeBot"], "partial")
        self.assertEqual(policy["PerplexityBot"], "allowed")


class _MockTargetSite(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/":
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Server", "cloudflare")
            self.send_header("CF-Ray", "mock-12345")
            self.send_header("Strict-Transport-Security", "max-age=31536000")
            self.send_header("Content-Security-Policy", "default-src 'self'")
            self.end_headers()
            body = """
            <html>
              <head>
                <title>Acme SaaS — Automated Data</title>
                <meta name="description" content="Enterprise B2B platform" />
                <script type="application/ld+json">{"@context":"https://schema.org"}</script>
                <script src="https://js.stripe.com/v3/"></script>
                <script src="https://us.i.posthog.com/static/array.js"></script>
              </head>
              <body>
                <div id="__NEXT_DATA__"></div>
                <a href="/pricing">Pricing</a>
                <a href="/careers">Jobs</a>
                <a href="/docs">Docs</a>
                <a href="mailto:sales@acme.test">sales@acme.test</a>
              </body>
            </html>
            """
            self.wfile.write(body.encode("utf-8"))
        elif self.path == "/robots.txt":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"User-agent: *\nAllow: /\nUser-agent: GPTBot\nDisallow: /\n")
        elif self.path == "/llms.txt":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"# Acme SaaS\n> Official machine-readable documentation index for LLMs.\n")
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


class TestEndToEndAndMcp(unittest.TestCase):
    def test_analyze_domain_against_local_mock_server(self) -> None:
        with socketserver.TCPServer(("127.0.0.1", 0), _MockTargetSite) as httpd:
            port = httpd.server_address[1]
            t = threading.Thread(target=httpd.serve_forever, daemon=True)
            t.start()
            try:
                opts = analyzer.AnalysisOptions(
                    include_dns=False,
                    include_tls=False,
                    include_ai_readiness=True,
                    flatten_output=True,
                    timeout_seconds=4.0,
                    base_url_override=f"http://127.0.0.1:{port}",
                )
                res = analyzer.analyze_domain("acme.test", opts)
                self.assertEqual(res["http_status"], 200)
                self.assertEqual(res["cdn_hosting"], "Cloudflare")
                self.assertIn("Next.js", res["web_technologies"])
                self.assertIn("Stripe", res["web_technologies"])
                self.assertIn("PostHog", res["web_technologies"])
                self.assertTrue(res["has_llms_txt"])
                self.assertTrue(res["has_json_ld"])
                self.assertEqual(res["gptbot_policy"], "blocked")
                self.assertEqual(res["claudebot_policy"], "allowed")
                self.assertTrue(res["has_careers_page"])
                self.assertTrue(res["has_pricing_page"])
                self.assertIn("sales@acme.test", res["public_emails"])
            finally:
                httpd.shutdown()

    def test_mcp_protocol_initialize_and_tools_list(self) -> None:
        init_resp = mcp_server.handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertIsNotNone(init_resp)
        assert init_resp is not None
        self.assertEqual(init_resp["result"]["serverInfo"]["name"], "domain-intel-mcp")

        tools_resp = mcp_server.handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        assert tools_resp is not None
        names = [t["name"] for t in tools_resp["result"]["tools"]]
        self.assertEqual(names, ["analyze_domain", "analyze_domains_batch"])


if __name__ == "__main__":
    unittest.main()
