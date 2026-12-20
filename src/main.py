"""Apify Actor entrypoint with atomic Pay-Per-Event charging, Persistent Change Tracking, and CLI fallback (v4.0).

Apify Cloud mode:
  - Runs domain intelligence concurrently on a dedicated ThreadPoolExecutor(max_concurrency)
  - Optional persistent Change Tracking via Apify Named Key-Value Store (per-entity keys,
    2-run hysteresis on removals, degraded-run protection)
  - Atomic `Actor.push_data(item, charged_event_name=...)` for billable records; free on failed/blocked domains
  - Supports `outputProfile="compact"` for token-efficient AI agent (MCP) usage

Local CLI mode (zero dependencies):
  python -m src.main stripe.com linear.app --track-changes --state-file state.json
"""

from __future__ import annotations

import argparse
import asyncio
import concurrent.futures
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.analyzer import (
    AnalysisOptions,
    analyze_domain,
    analyze_domains_batch,
    compact_domain_record,
    normalize_domain,
)
from src.kv_diff import (
    DEFAULT_STATE_STORE,
    apply_domain_diff,
    make_entity_key,
    sanitize_store_name,
)

PPE_EVENT_NAME = "domain-analyzed"


def _is_billable_domain_result(item: dict[str, Any]) -> bool:
    http_st = item.get("http_status")
    http_ok = isinstance(http_st, int) and 200 <= http_st < 400 and not item.get("http_blocked")
    has_dns = (
        item.get("email_provider") not in (None, "", "No MX Record", "Skipped", "Unknown / Custom")
        or bool(item.get("hidden_saas"))
    )
    not_ssrf_blocked = not str(item.get("error") or "").startswith("Blocked unsafe target")
    return bool((http_ok or has_dns) and not_ssrf_blocked)


async def _atomic_push(Actor: Any, payload: dict[str, Any], *, should_charge: bool) -> bool:
    """Push dataset item atomically with PPE charging when billable. Returns True if budget limit reached."""
    if not should_charge:
        await Actor.push_data(payload)
        return False

    try:
        charge_res = await Actor.push_data(payload, charged_event_name=PPE_EVENT_NAME)
        return bool(getattr(charge_res, "event_charge_limit_reached", False))
    except TypeError:
        # Backward fallback if running on an older Apify SDK without charged_event_name
        await Actor.push_data(payload)
        try:
            charge_res = await Actor.charge(event_name=PPE_EVENT_NAME, count=1)
            return bool(getattr(charge_res, "event_charge_limit_reached", False))
        except Exception as exc:
            Actor.log.debug(f"PPE charge skipped/not active: {exc}")
            return False
    except Exception as exc:
        Actor.log.debug(f"PPE atomic push fallback ({exc}); pushing uncharged.")
        await Actor.push_data(payload)
        return False


async def run_apify_actor() -> None:
    from apify import Actor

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
        output_profile = str(actor_input.get("outputProfile") or "standard").lower()
        track_changes = bool(actor_input.get("trackChanges", False))
        only_output_changes = bool(actor_input.get("onlyOutputChanges", False))
        emit_baseline = bool(actor_input.get("emitBaselineOnFirstRun", True))
        state_store_name = sanitize_store_name(actor_input.get("stateStoreName"), DEFAULT_STATE_STORE)

        state_store = None
        if track_changes:
            state_store = await Actor.open_key_value_store(name=state_store_name)
            Actor.log.info(f"Persistent Change Tracking enabled (Named KV Store: '{state_store_name}').")

        seen: set[str] = set()
        unique_domains: list[str] = []
        for raw in raw_domains:
            norm = normalize_domain(str(raw))
            if norm and norm not in seen:
                seen.add(norm)
                unique_domains.append(norm)

        Actor.log.info(
            f"Analyzing {len(unique_domains)} unique domain(s) (concurrency={max_concurrency}, "
            f"trackChanges={track_changes}, profile={output_profile})."
        )

        loop = asyncio.get_running_loop()
        executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_concurrency)
        sem = asyncio.Semaphore(max_concurrency)
        stop_due_to_budget = asyncio.Event()
        counters = {
            "checked": 0,
            "pushed": 0,
            "changed": 0,
            "baseline_initialized": 0,
            "unchanged": 0,
            "degraded_skipped": 0,
        }

        async def process_one(domain: str) -> None:
            if stop_due_to_budget.is_set():
                return
            async with sem:
                if stop_due_to_budget.is_set():
                    return
                item = await loop.run_in_executor(executor, analyze_domain, domain, opts)
                counters["checked"] += 1

                next_snapshot: dict[str, Any] | None = None
                ent_key = make_entity_key(domain)
                emit_item = True

                if track_changes and state_store is not None:
                    prev_state = await state_store.get_value(ent_key)
                    diff_fields, next_snapshot = apply_domain_diff(item, prev_state if isinstance(prev_state, dict) else None)
                    item.update(diff_fields)
                    status = diff_fields["change_status"]
                    if status in counters:
                        counters[status] += 1

                    if only_output_changes:
                        if status == "changed":
                            emit_item = True
                        elif status == "baseline_initialized" and emit_baseline:
                            emit_item = True
                        else:
                            emit_item = False

                should_charge = _is_billable_domain_result(item)
                if emit_item:
                    out_payload = compact_domain_record(item) if output_profile == "compact" else item
                    budget_reached = await _atomic_push(Actor, out_payload, should_charge=should_charge)
                    counters["pushed"] += 1
                    if budget_reached:
                        Actor.log.info("User maxTotalChargeUsd budget reached; stopping cleanly.")
                        stop_due_to_budget.set()
                        return

                # Only persist KV snapshot AFTER push/charge completed cleanly
                if track_changes and state_store is not None and next_snapshot is not None:
                    await state_store.set_value(ent_key, next_snapshot)

        try:
            await asyncio.gather(*(process_one(d) for d in unique_domains))
        finally:
            executor.shutdown(wait=False)

        if track_changes:
            await Actor.set_value("MONITORING_SUMMARY", {"state_store_name": state_store_name, **counters})

        Actor.log.info(
            f"Finished: checked={counters['checked']}/{len(unique_domains)}, pushed={counters['pushed']}, "
            f"changed={counters['changed']}, baseline={counters['baseline_initialized']}."
        )


def run_local_cli(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Run Domain Tech Stack, Email, Hidden SaaS, Security, AI-Readiness & Diff Intel locally."
    )
    parser.add_argument("domains", nargs="*", help="One or more domains or URLs to inspect")
    parser.add_argument("--no-dns", action="store_true", help="Skip DNS-over-HTTPS queries")
    parser.add_argument("--no-ai", action="store_true", help="Skip llms.txt & robots.txt AI audit")
    parser.add_argument("--no-tls", action="store_true", help="Skip TLS certificate check")
    parser.add_argument("--no-rdap", action="store_true", help="Skip RDAP domain age & registrar check")
    parser.add_argument("--track-changes", action="store_true", help="Enable persistent Diff tracking via --state-file")
    parser.add_argument("--state-file", type=str, default=None, help="Local JSON state file for Diff tracking")
    parser.add_argument("--only-changes", action="store_true", help="Only print domains with changes (or baseline)")
    parser.add_argument("--profile", choices=["standard", "compact"], default="standard")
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

    if args.track_changes or args.state_file:
        state_path = Path(args.state_file or "domain_intel_state.json")
        state_map: dict[str, Any] = {}
        if state_path.exists():
            try:
                state_map = json.loads(state_path.read_text(encoding="utf-8"))
            except Exception:
                state_map = {}

        filtered_results: list[dict[str, Any]] = []
        for item in results:
            key = make_entity_key(item.get("domain", ""))
            diff_fields, next_snap = apply_domain_diff(item, state_map.get(key))
            item.update(diff_fields)
            if next_snap is not None:
                state_map[key] = next_snap
            if not args.only_changes or diff_fields["change_status"] in ("changed", "baseline_initialized"):
                filtered_results.append(item)

        state_path.write_text(json.dumps(state_map, indent=2, ensure_ascii=False), encoding="utf-8")
        results = filtered_results

    if args.profile == "compact":
        results = [compact_domain_record(r) for r in results]

    rendered = json.dumps(results, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
        print(f"Saved {len(results)} domain audit(s) to {args.output}")
    else:
        print(rendered)


def main() -> None:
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
