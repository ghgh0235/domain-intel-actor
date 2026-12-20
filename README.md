# Domain Tech Stack, Hidden SaaS, Security, AI-Readiness & Change Monitor (v4.0)

A fast, verifiable **BuiltWith & Wappalyzer alternative** with **built-in Change Tracking (Diff alerts)** and **raw evidence snippets**. Give it any list of company domains or URLs and get back **150+ web technologies, 85+ hidden internal SaaS from DNS TXT records (with exact TXT proof), RDAP domain age, email provider, SPF/DMARC/SSL security score, AI-readiness (`/llms.txt` & AI bot policy), parked-domain detection, and weekly SaaS/GTM change diffs** in flat **Clay, n8n, Make, CRM, and MCP-ready JSON**.

> **Lightweight & high-margin architecture:** Runs purely on concurrent HTTP + DNS-over-HTTPS—no headless browser and no residential proxies required. Verified on Apify Cloud at **~3 seconds per batch with near-zero platform compute cost**.

---

## Why teams use this instead of traditional tech lookup tools

| Capability | Typical Tech Lookup Tools | This Actor (`domain-intel-actor`) |
| :--- | :--- | :--- |
| **Web Tech Stack (150+ signatures)** | 110–300 | **Yes (150+)** — Next.js, Shopify, Webflow, Framer, Stripe, PostHog, Clerk, Auth0, GA4, Meta/TikTok/Reddit Pixels, OneTrust, Algolia, etc. |
| **Hidden Internal SaaS via DNS TXT** | Usually missing | **Yes (85+ tools) + Raw TXT Proof** — HubSpot, Salesforce, Slack, Notion, OpenAI, Anthropic, Postmark, Klaviyo, Okta, Vanta, DocuSign (`hidden_saas_evidence`) |
| **Persistent Change Tracking (Diff)** | Expensive enterprise add-on | **Built-in (`trackChanges: true`)** — detects newly added/removed SaaS (with 2-run hysteresis), ad spend starts, `/pricing` launches, email migrations & security drops |
| **Actionable Outbound Pitch Triggers** | Never included | **Included (`outreach_triggers`, `outreach_hook`)** — auto-flags `MISSING_DMARC`, `MISSING_LLMS_TXT`, `SHOPIFY_WITHOUT_KLAVIYO`, `SSL_EXPIRING_SOON`, `PARKED_OR_FOR_SALE` |
| **AI Agent Compact Mode (`outputProfile`)** | Bloated JSON | **`compact` profile (~60% fewer tokens)** built specifically for Apify MCP / LLM agents |
| **Fair Billing (Failed / Blocked URLs)** | Varies | **Atomic PPE — Free on failure** (`$1.50 / 1,000` domains; unreachable/WAF-blocked domains are never billed) |
| **Domain Age & Registrar (RDAP)** | Separate WHOIS API | **Included** — registration date, `domain_age_years` (startup vs. enterprise filter), registrar |
| **Official Social Links** | Separate scraper | **Included** — LinkedIn company page, X/Twitter, GitHub, YouTube auto-extracted |
| **Email & DNS Infrastructure** | Separate tool needed | **Included** — Google Workspace, Microsoft 365, Proofpoint, Mimecast, Cloudflare, Route 53 |
| **Security & Deliverability Score** | Separate tool needed | **Included (0–100)** — SPF strictness, DMARC policy (`reject`/`quarantine`/`none`/`missing`), TLS version, SSL expiry days, 5 HTTP headers |
| **AI-Readiness / GEO Audit** | Not supported | **Included (0–100)** — `/llms.txt` check, JSON-LD check, `GPTBot` / `ClaudeBot` / `PerplexityBot` / `Google-Extended` rules |
| **Pricing Model** | $250–$495/month fixed | **Pay-Per-Event** (only pay per unique domain analyzed, automatic deduplication) |

---

## High-value B2B use cases

1. **Outbound Sales & Clay / CRM Enrichment:** Segment accounts by real stack signals (e.g., *Microsoft 365 + Shopify stores not using Klaviyo*, or *companies running HubSpot with missing DMARC*).
2. **SEO / GEO & AI Search Agency Pitching:** Bulk-audit 500 prospect domains to find who is missing `/llms.txt`, blocking `GPTBot`/`ClaudeBot`, or lacking JSON-LD structured data.
3. **Security & Email Deliverability Outreach:** Spot prospects with `dmarc_policy: "missing"`, weak SPF, or SSL certificates expiring within 30 days (`tls_expiring_soon: true`).
4. **AI Agents (MCP / n8n / Make):** Give Claude, ChatGPT, or automated workflows instant company intelligence via Apify MCP Server or API.

---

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
  "maxConcurrency": 10,
  "timeoutSeconds": 8
}
```

*Tip: You can pass raw domains (`linear.app`), full URLs (`https://www.stripe.com/pricing`), or work emails (`founder@shopify.com`). Domains are automatically normalized and deduplicated before billing.*

---

## Real Output Example (Live Apify Cloud Run — `linear.app`)

```json
{
  "domain": "linear.app",
  "final_url": "https://linear.app",
  "http_status": 200,
  "ttfb_ms": 508.7,
  "checked_at_utc": "2026-12-20T11:55:51Z",
  "page_title": "Linear – Plan, build, and review software",
  "meta_description": "Linear is the product development system for teams and agents.",
  "email_provider": "Google Workspace",
  "dns_provider": "Cloudflare",
  "cdn_hosting": "Cloudflare",
  "cms_ecommerce": "Custom / None Detected",
  "hidden_saas": [
    "Google Search Console / Workspace",
    "Microsoft 365",
    "Stripe",
    "HubSpot",
    "Slack",
    "Notion",
    "OpenAI",
    "Zoom",
    "DocuSign",
    "Postmark",
    "Amazon SES",
    "Apple Business",
    "Linear"
  ],
  "hidden_saas_summary": "Google Search Console / Workspace, Microsoft 365, Stripe, HubSpot, Slack, Notion, OpenAI, Zoom, DocuSign, Postmark, Amazon SES, Apple Business, Linear",
  "web_technologies": ["Next.js", "Stripe", "PostHog", "Sentry"],
  "web_tech_summary": "Next.js, Stripe, PostHog, Sentry",
  "analytics_ads": ["PostHog"],
  "security_score": 90,
  "spf_status": "softfail (~all)",
  "dmarc_policy": "reject",
  "tls_protocol": "TLSv1.3",
  "tls_issuer": "Google Trust Services",
  "tls_days_left": 55,
  "tls_expiring_soon": false,
  "security_headers": {
    "hsts": true,
    "csp": true,
    "x_frame_options": false,
    "x_content_type_options": true,
    "referrer_policy": true
  },
  "has_llms_txt": true,
  "llms_txt_bytes": 18253,
  "has_json_ld": false,
  "ai_readiness_score": 74,
  "gptbot_policy": "partial",
  "claudebot_policy": "partial",
  "has_careers_page": true,
  "has_pricing_page": true,
  "has_docs_page": true,
  "public_emails": [],
  "error": null
}
```

---

## Key Output Fields Reference

| Field | Type | Description |
| :--- | :--- | :--- |
| `domain` | string | Normalized root hostname (e.g. `linear.app`) |
| `email_provider` | string | Detected corporate email host (`Google Workspace`, `Microsoft 365`, `Proofpoint`, `Zoho Mail`, etc.) |
| `dns_provider` / `cdn_hosting` | string | Authoritative DNS host and edge/CDN provider |
| `hidden_saas` / `hidden_saas_summary` | array / string | Internal SaaS platforms verified in DNS TXT/SPF records |
| `web_technologies` / `web_tech_summary` | array / string | Frontend frameworks, CMS, e-commerce, payment, analytics, and ad pixels |
| `security_score` | integer (0–100) | Composite score from TLS, SPF, DMARC policy, and 5 HTTP security headers |
| `spf_status` / `dmarc_policy` | string | Email authentication strictness (`strict (-all)`, `reject`, `quarantine`, `none`, `missing`) |
| `tls_protocol` / `tls_days_left` | string / int | Active TLS version and days remaining before SSL certificate expiry |
| `has_llms_txt` / `ai_readiness_score` | bool / int | Whether `/llms.txt` is published and composite 0–100 AI search readiness score |
| `gptbot_policy` / `claudebot_policy` | string | `allowed`, `partial`, or `blocked` parsed directly from `robots.txt` |
| `domain_age_years` / `domain_registrar` | number / string | Official RDAP registration age in years (`domain_created_date`) and registrar |
| `linkedin_url` / `x_twitter_url` / `github_url` | string | Official company social & developer links extracted from homepage |
| `outreach_triggers` / `outreach_hook` | array / string | Ready-to-use sales/agency pitch flags (`MISSING_DMARC`, `MISSING_LLMS_TXT`, `SHOPIFY_WITHOUT_KLAVIYO`, `PARKED_OR_FOR_SALE`) |
| `evidence_snippets` / `evidence_summary` | array / string | Exact raw DNS TXT / HTML script proof for detected tools so SDRs can verify in 1 second |
| `change_status` / `has_changes` / `diff_summary` | string / bool / string | When `trackChanges: true`: `baseline_initialized`, `changed`, `unchanged`, or `degraded_skipped` plus exact added/removed SaaS & GTM changes |
| `has_careers_page` / `has_pricing_page` / `has_docs_page` | boolean | High-intent B2B company maturity signals from homepage links |

---

## Transparent Monthly Monitoring Cost Guide (`$1.50 / 1,000` domains)

| Workflow | Frequency | Domains / Run | Est. Event Cost / Month |
| :--- | :--- | :--- | :--- |
| **One-off Clay / CSV enrichment** | 1× | 1,000 domains | **\$1.50** |
| **Weekly target-account Diff monitor** (`trackChanges: true`) | 4× / month | 500 accounts | **\$3.00 / mo** |
| **Weekly change-only webhook alerts** (`onlyOutputChanges: true`, ~10% change/wk) | 4× / month | 1,000 accounts | **\$1.50 baseline + ~\$0.60 / mo** |

*Unreachable, timed-out, or WAF-blocked domains are always **\$0** and never overwrite healthy Diff baselines.*

---

## Integrations (Clay, n8n, Make, API & MCP)

### Call via Apify API (`cURL`)

```bash
curl -X POST "https://api.apify.com/v2/acts/ghgh0235~domain-intel-actor/run-sync-get-dataset-items?token=YOUR_APIFY_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"domains": ["stripe.com", "linear.app"], "flattenOutput": true}'
```

### Use in Clay, n8n, or Make

* Add the official **Apify** module/integration, select `ghgh0235/domain-intel-actor`, and pass your domain column into `domains`.
* Keep `flattenOutput: true` to map `email_provider`, `hidden_saas_summary`, `web_tech_summary`, `security_score`, `dmarc_policy`, and `ai_readiness_score` straight into spreadsheet or CRM columns without writing JSON parsing expressions.

### Use with AI Agents (MCP)

Connect this Actor directly through **Apify MCP Server** inside ChatGPT, Claude, or Cursor to let your AI agent audit prospect domains on demand.

---

## FAQ

**How does pricing work?**
This Actor uses **Pay-Per-Event (`domain-analyzed`)** billing. You are charged strictly per unique normalized domain processed. Duplicate entries in your input list are removed automatically before execution and billing.

**How does it detect SaaS tools that aren't visible on the website?**
When companies verify domain ownership for tools like HubSpot, Salesforce, Slack, Notion, OpenAI, Atlassian, or DocuSign—or authorize email senders like SendGrid, Postmark, or Klaviyo—they publish public DNS `TXT` and `SPF` records. This Actor queries public DNS-over-HTTPS records to surface that stack cleanly.

**Does it need proxies or headless browsers?**
No. Because it inspects public DNS, TLS handshakes, HTTP headers, and raw HTML directly, it runs in seconds at minimal platform compute cost—making large 1,000+ domain enrichment runs fast and affordable.
