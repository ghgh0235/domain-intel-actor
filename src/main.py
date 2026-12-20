"""Apify Actor entrypoint with Pay-Per-Event (PPE) charging + local CLI fallback.

Apify Cloud mode:
  - Reads input from Apify Console / API / MCP caller
  - Analyzes domains concurrently using lightweight HTTP + DoH
  - Charges `domain-analyzed` event per processed domain and respects maxTotalChargeUsd

Local CLI mode (zero dependencies):
  python -m src.main stripe.com linear.app shopify.com
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

# Support running both as `python -m src.main` and `python src/main.py`
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.analyzer import AnalysisOptions, analyze_domain, analyze_domains_batch, normalize_domain

PPE_EVENT_NAME = "domain-analyzed"


async def run_apify_actor() -> None:
    from apify import Actor  # Imported lazily so local CLI works with zero dependencies

    async with Actor:
        actor_input: dict[str, Any] = await Actor.get_input() or {}
        raw_domains = actor_input.get("domains") or []
        if isinstance(raw_domains, str):
            raw_domains = [line.strip() for line in raw_domains.splitlines() if line.strip()]

        if not raw_domains:
            Actor.log.warning("No domains provided in input; exiting with empty dataset.")
            return

        opts = AnalysisOptions(
            include_dns=bool(actor_input.get("includeDns", True)),
            include_ai_readiness=bool(actor_input.get("includeAiReadiness", True)),
            include_tls=bool(actor_input.get("includeTls", True)),
            include_rdap=bool(actor_input.get("includeRdap", True)),
            flatten_output=bool(actor_input.get("flattenOutput", True)),
            timeout_seconds=float(actor_input.get("timeoutSeconds", 8)),
        )
        max_concurrency = max(1, min(25, int(actor_input.get("maxConcurrency", 10))))

        # Deduplicate while preserving order
        seen: set[str] = set()
        unique_domains: list[str] = []
        for raw in raw_domains:
            norm = normalize_domain(str(raw))
            if norm and norm not in seen:
                seen.add(norm)
                unique_domains.append(norm)

        Actor.log.info(
            f"Analyzing {len(unique_domains)} unique domain(s) with concurrency={max_concurrency}."
        )

        sem = asyncio.Semaphore(max_concurrency)
        stop_due_to_budget = asyncio.Event()
        processed = 0

        async def process_one(domain: str) -> None:
            nonlocal processed
            if stop_due_to_budget.is_set():
                return
            async with sem:
                if stop_due_to_budget.is_set():
                    return
                item = await asyncio.to_thread(analyze_domain, domain, opts)
                await Actor.push_data(item)
                processed += 1

                # Fair billing: charge ONLY when domain enrichment actually succeeded (2xx/3xx HTTP or DNS signal captured)
                http_st = item.get("http_status")
                has_useful_data = (
                    (isinstance(http_st, int) and 200 <= http_st < 400)
                    or item.get("email_provider") not in (None, "", "No MX Record", "Skipped", "Unknown / Custom")
                    or bool(item.get("hidden_saas"))
                ) and not str(item.get("error") or "").startswith("Blocked unsafe target")

                if has_useful_data:
                    try:
                        charge_res = await Actor.charge(event_name=PPE_EVENT_NAME, count=1)
                        if getattr(charge_res, "event_charge_limit_reached", False):
                            Actor.log.info("User maxTotalChargeUsd budget reached; stopping cleanly.")
                            stop_due_to_budget.set()
                    except Exception as exc:
                        Actor.log.debug(f"PPE charge skipped/not active: {exc}")

        await asyncio.gather(*(process_one(d) for d in unique_domains))
        Actor.log.info(f"Finished analyzing {processed}/{len(unique_domains)} domains.")


def run_local_cli(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Run Domain Tech Stack, Email, Hidden SaaS, Security & AI-Readiness Intel locally."
    )
    parser.add_argument("domains", nargs="*", help="One or more domains or URLs to inspect")
    parser.add_argument("--no-dns", action="store_true", help="Skip DNS-over-HTTPS queries")
    parser.add_argument("--no-ai", action="store_true", help="Skip llms.txt & robots.txt AI audit")
    parser.add_argument("--no-tls", action="store_true", help="Skip TLS certificate check")
    parser.add_argument("--no-rdap", action="store_true", help="Skip RDAP domain age & registrar check")
    parser.add_argument("--concurrency", type=int, default=8, help="Concurrent domains (1-25)")
    parser.add_argument("--timeout", type=float, default=8.0, help="Per-request timeout seconds")
    parser.add_argument("--output", type=str, default=None, help="Optional JSON file path to save output")
    args = parser.parse_args(argv)

    domains = args.domains or ["stripe.com", "linear.app"]
    opts = AnalysisOptions(
        include_dns=not args.no_dns,
        include_ai_readiness=not args.no_ai,
        include_tls=not args.no_tls,
        include_rdap=not args.no_rdap,
        flatten_output=True,
        timeout_seconds=args.timeout,
    )
    results = analyze_domains_batch(domains, options=opts, max_concurrency=args.concurrency)
    rendered = json.dumps(results, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
        print(f"Saved {len(results)} domain audit(s) to {args.output}")
    else:
        print(rendered)


def main() -> None:
    # Use Apify runtime when running inside Apify Cloud (APIFY_IS_AT_HOME=1) or when no CLI args and apify is installed
    import os

    if os.environ.get("APIFY_IS_AT_HOME") == "1" or (len(sys.argv) == 1 and _has_apify_sdk()):
        asyncio.run(run_apify_actor())
    else:
        run_local_cli()


def _has_apify_sdk() -> bool:
    try:
        import apify  # noqa: F401
        return True
    except ImportError:
        return False


if __name__ == "__main__":
    main()
