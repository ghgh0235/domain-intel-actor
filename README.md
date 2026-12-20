# Domain Tech Stack, Email, Hidden SaaS, Security & AI-Readiness Intel

Enrich any list of B2B company domains in seconds with their **email provider, hidden internal SaaS tools (via DNS TXT records), web tech stack, SPF/DMARC/SSL security score, and AI-readiness (`llms.txt` & AI crawler rules)**—ready to pipe straight into **Clay, n8n, Make, CRMs, or AI agents (MCP)**.

## What data you get per domain

* **Hidden Internal SaaS & Email Stack (DNS Intelligence):** Detects Google Workspace vs. Microsoft 365, DNS provider, and 30+ internal SaaS verification records invisible on the homepage (HubSpot, Salesforce, Stripe, Atlassian, Slack, Notion, OpenAI, Anthropic, Postmark, SendGrid, Klaviyo, and more).
* **Security & Deliverability Audit (Outreach Triggers):** Checks SPF strictness, DMARC enforcement (`reject` / `quarantine` / `none` / `missing`), TLS version, SSL certificate days remaining, and 5 core HTTP security headers—rolled into a 0–100 `security_score`.
* **Web Tech Stack & AI-Readiness (`llms.txt` / GEO Audit):** Fingerprints 40+ frameworks, CMS, e-commerce platforms, analytics/ad pixels, plus checks `/llms.txt`, JSON-LD structured data, and `robots.txt` policies for `GPTBot`, `ClaudeBot`, `PerplexityBot`, and `Google-Extended`.

## Why this Actor is fast & cheap to run

No heavy headless browsers or residential proxies required. The engine uses lightweight concurrent HTTP and DNS-over-HTTPS queries, so compute costs stay near zero while returning flat, Clay/n8n-friendly JSON.

## Example Input

```json
{
  "domains": [
    "stripe.com",
    "shopify.com",
    "linear.app"
  ],
  "includeDns": true,
  "includeAiReadiness": true,
  "includeTls": true,
  "flattenOutput": true,
  "maxConcurrency": 10
}
```

## Example Output (1 Domain)

```json
{
  "domain": "stripe.com",
  "http_status": 200,
  "ttfb_ms": 214.6,
  "email_provider": "Google Workspace",
  "dns_provider": "AWS Route 53",
  "cdn_hosting": "Fastly",
  "cms_ecommerce": "Custom / None Detected",
  "hidden_saas": [
    "Google Search Console / Workspace",
    "Atlassian (Jira/Confluence)",
    "Slack",
    "Salesforce"
  ],
  "hidden_saas_summary": "Google Search Console / Workspace, Atlassian (Jira/Confluence), Slack, Salesforce",
  "web_technologies": ["React", "Stripe"],
  "security_score": 95,
  "spf_status": "strict (-all)",
  "dmarc_policy": "reject",
  "tls_protocol": "TLSv1.3",
  "tls_days_left": 74,
  "has_llms_txt": true,
  "has_json_ld": true,
  "ai_readiness_score": 100,
  "gptbot_policy": "allowed",
  "claudebot_policy": "allowed",
  "has_careers_page": true,
  "has_pricing_page": true,
  "has_docs_page": true
}
```

## Common B2B Workflows

1. **Outbound Sales & Clay Enrichment:** Find prospects running Microsoft 365 + Shopify without Klaviyo, or companies missing DMARC protection.
2. **SEO / GEO Agency Pitching:** Bulk-audit 500 prospects for missing `/llms.txt`, blocked `GPTBot`/`ClaudeBot`, or missing JSON-LD schema.
3. **AI Agent Tooling (MCP):** Connect directly via Apify MCP Server or run `python -m src.mcp_server` over `stdio` / `--http` for Claude, Cursor, and custom agents.

## Pricing (Pay-Per-Event)

You only pay per unique domain analyzed (`domain-analyzed` event). Duplicate inputs are deduplicated automatically before billing.
