"""Persistent Per-Entity Change Tracking (Diff) Engine for Domain Intelligence (v4.0).

Designed for Apify Named Key-Value Stores (and local JSON state files in CLI mode):
- Strict store name ([a-z0-9-], <=63 chars) & record key (v1_<sha256[:24]>) sanitization
- Per-entity storage prevents lost updates under concurrent workers
- Degraded-run protection: transient 403/timeout/unreachable runs NEVER overwrite a healthy baseline
- 2-consecutive-run hysteresis on removals (`removed_hidden_saas`, `removed_web_technologies`) eliminates flicker noise
- Cold-start UX: first run emits `change_status="baseline_initialized"` and `has_changes=False` (no webhook spam)
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

STATE_SCHEMA_VERSION = 1
DEFAULT_STATE_STORE = "domain-intel-state"


def sanitize_store_name(raw: str | None, default: str = DEFAULT_STATE_STORE) -> str:
    cleaned = re.sub(r"[^a-z0-9-]+", "-", (raw or "").strip().lower()).strip("-")[:63]
    return cleaned or default


def make_entity_key(canonical_id: str) -> str:
    digest = hashlib.sha256(canonical_id.strip().lower().encode("utf-8")).hexdigest()[:24]
    return f"v1_{digest}"


def _norm_sorted(items: list[str] | None) -> list[str]:
    return sorted({str(x).strip() for x in (items or []) if str(x).strip()})


def build_domain_snapshot(
    record: dict[str, Any],
    *,
    missing_saas_streaks: dict[str, int] | None = None,
    missing_web_streaks: dict[str, int] | None = None,
    consecutive_failures: int = 0,
) -> dict[str, Any]:
    """Create a slim (<4 KB) persistent snapshot for one domain."""
    return {
        "schema_version": STATE_SCHEMA_VERSION,
        "domain": record.get("domain", ""),
        "checked_at_utc": record.get("checked_at_utc"),
        "http_status": record.get("http_status"),
        "http_blocked": bool(record.get("http_blocked", False)),
        "is_parked_domain": bool(record.get("is_parked_domain", False)),
        "email_provider": record.get("email_provider") or "",
        "cms_ecommerce": record.get("cms_ecommerce") or "",
        "hidden_saas": _norm_sorted(record.get("hidden_saas")),
        "web_technologies": _norm_sorted(record.get("web_technologies")),
        "analytics_ads": _norm_sorted(record.get("analytics_ads")),
        "dmarc_policy": record.get("dmarc_policy") or "",
        "security_score": int(record.get("security_score") or 0),
        "has_llms_txt": bool(record.get("has_llms_txt", False)),
        "ai_readiness_score": int(record.get("ai_readiness_score") or 0),
        "has_pricing_page": bool(record.get("has_pricing_page", False)),
        "has_careers_page": bool(record.get("has_careers_page", False)),
        "has_docs_page": bool(record.get("has_docs_page", False)),
        "ai_bot_policy": dict(record.get("ai_bot_policy") or {}),
        "missing_saas_streaks": dict(missing_saas_streaks or {}),
        "missing_web_streaks": dict(missing_web_streaks or {}),
        "consecutive_failures": consecutive_failures,
    }


def _is_degraded(record: dict[str, Any]) -> bool:
    http_st = record.get("http_status")
    http_ok = isinstance(http_st, int) and 200 <= http_st < 400
    has_dns = (
        record.get("email_provider") not in (None, "", "No MX Record", "Skipped", "Unknown / Custom")
        or bool(record.get("hidden_saas"))
    )
    if str(record.get("error") or "").startswith("Blocked unsafe target"):
        return True
    return (not http_ok) and (not has_dns)


def _hysteresis_diff(
    prev_items: list[str],
    curr_items: list[str],
    prev_streaks: dict[str, int],
) -> tuple[list[str], list[str], list[str], dict[str, int]]:
    """Require 2 consecutive missing observations before reporting an item as removed.

    Returns: (added, confirmed_removed, retained_effective_items, next_streaks)
    """
    prev_set = set(prev_items)
    curr_set = set(curr_items)
    added = sorted(curr_set - prev_set)

    confirmed_removed: list[str] = []
    next_streaks: dict[str, int] = {}
    retained_effective = set(curr_set)

    for item in sorted(prev_set - curr_set):
        streak = int(prev_streaks.get(item, 0)) + 1
        if streak >= 2:
            confirmed_removed.append(item)
        else:
            # Keep in effective baseline until 2nd consecutive absence confirms removal
            retained_effective.add(item)
            next_streaks[item] = streak

    return added, confirmed_removed, sorted(retained_effective), next_streaks


def apply_domain_diff(
    record: dict[str, Any],
    previous: dict[str, Any] | None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Compare current domain audit against previous KV snapshot.

    Returns (diff_fields_dict, snapshot_to_persist_or_None).
    """
    empty_diff: dict[str, Any] = {
        "change_status": "baseline_initialized",
        "has_changes": False,
        "change_reasons": [],
        "added_hidden_saas": [],
        "removed_hidden_saas": [],
        "added_web_technologies": [],
        "removed_web_technologies": [],
        "added_analytics_ads": [],
        "email_provider_changed": False,
        "previous_email_provider": None,
        "gtm_pages_added": [],
        "security_score_delta": 0,
        "ai_readiness_score_delta": 0,
        "diff_summary": "",
    }

    degraded = _is_degraded(record)

    # Case 1: No prior valid baseline
    if not previous or previous.get("schema_version") != STATE_SCHEMA_VERSION:
        if degraded:
            empty_diff["change_status"] = "degraded_skipped"
            empty_diff["diff_summary"] = "Skipped baseline save due to unreachable/blocked response."
            return empty_diff, None
        empty_diff["change_status"] = "baseline_initialized"
        empty_diff["diff_summary"] = "Baseline snapshot saved; future runs will track changes."
        return empty_diff, build_domain_snapshot(record)

    # Case 2: Current run degraded while prior baseline was healthy -> protect baseline!
    if degraded:
        fail_count = int(previous.get("consecutive_failures") or 0) + 1
        preserved = dict(previous)
        preserved["consecutive_failures"] = fail_count
        if fail_count >= 2:
            empty_diff["change_status"] = "changed"
            empty_diff["has_changes"] = True
            empty_diff["change_reasons"] = ["SITE_DOWN"]
            empty_diff["diff_summary"] = f"Domain unreachable/blocked for {fail_count} consecutive checks."
        else:
            empty_diff["change_status"] = "degraded_skipped"
            empty_diff["diff_summary"] = "Transient failure skipped to protect baseline against false alerts."
        return empty_diff, preserved

    # Case 3: Healthy comparison
    reasons: list[str] = []
    notes: list[str] = []

    http_ok = isinstance(record.get("http_status"), int) and 200 <= int(record["http_status"]) < 400
    prev_http_ok = isinstance(previous.get("http_status"), int) and 200 <= int(previous["http_status"]) < 400

    # DNS Hidden SaaS diff (2-run hysteresis on removals)
    added_saas, removed_saas, effective_saas, next_saas_streaks = _hysteresis_diff(
        previous.get("hidden_saas") or [],
        _norm_sorted(record.get("hidden_saas")),
        previous.get("missing_saas_streaks") or {},
    )
    if added_saas:
        reasons.append("SAAS_ADDED")
        notes.append(f"+SaaS: {', '.join(added_saas[:4])}")
    if removed_saas:
        reasons.append("SAAS_REMOVED")
        notes.append(f"-SaaS: {', '.join(removed_saas[:4])}")

    # Web tech & Ad spend diff (only when both HTTP responses were healthy)
    added_web: list[str] = []
    removed_web: list[str] = []
    added_ads: list[str] = []
    effective_web = previous.get("web_technologies") or []
    next_web_streaks = dict(previous.get("missing_web_streaks") or {})
    if http_ok and prev_http_ok:
        added_web, removed_web, effective_web, next_web_streaks = _hysteresis_diff(
            previous.get("web_technologies") or [],
            _norm_sorted(record.get("web_technologies")),
            previous.get("missing_web_streaks") or {},
        )
        prev_ads = set(previous.get("analytics_ads") or [])
        curr_ads = set(_norm_sorted(record.get("analytics_ads")))
        added_ads = sorted(curr_ads - prev_ads)
        if added_ads:
            reasons.append("AD_SPEND_STARTED")
            notes.append(f"+Analytics/Ads: {', '.join(added_ads[:3])}")
        elif added_web:
            reasons.append("WEB_TECH_ADDED")
            notes.append(f"+WebTech: {', '.join(added_web[:3])}")
        if removed_web:
            reasons.append("WEB_TECH_REMOVED")
            notes.append(f"-WebTech: {', '.join(removed_web[:3])}")

    # Email provider migration
    prev_email = str(previous.get("email_provider") or "")
    curr_email = str(record.get("email_provider") or "")
    email_changed = (
        bool(prev_email)
        and bool(curr_email)
        and prev_email != curr_email
        and prev_email not in ("Skipped", "No MX Record")
        and curr_email not in ("Skipped", "No MX Record")
    )
    if email_changed:
        reasons.append("EMAIL_MIGRATED")
        notes.append(f"Email migrated: {prev_email} -> {curr_email}")

    # GTM milestone pages launched
    gtm_added: list[str] = []
    if http_ok and prev_http_ok:
        if record.get("has_pricing_page") and not previous.get("has_pricing_page"):
            gtm_added.append("pricing")
            reasons.append("PRICING_LAUNCHED")
            notes.append("launched /pricing page")
        if record.get("has_careers_page") and not previous.get("has_careers_page"):
            gtm_added.append("careers")
            notes.append("launched /careers page")
        if record.get("has_docs_page") and not previous.get("has_docs_page"):
            gtm_added.append("docs")
            notes.append("launched /docs page")

    # Security regression / DMARC change
    prev_sec = int(previous.get("security_score") or 0)
    curr_sec = int(record.get("security_score") or 0)
    sec_delta = curr_sec - prev_sec
    prev_dmarc = str(previous.get("dmarc_policy") or "")
    curr_dmarc = str(record.get("dmarc_policy") or "")
    if sec_delta <= -15 or (prev_dmarc in ("reject", "quarantine") and curr_dmarc in ("none", "missing")):
        reasons.append("SECURITY_REGRESSION")
        notes.append(f"Security dropped ({prev_sec} -> {curr_sec}, DMARC: {curr_dmarc})")

    # AI readiness / llms.txt change
    prev_ai = int(previous.get("ai_readiness_score") or 0)
    curr_ai = int(record.get("ai_readiness_score") or 0)
    ai_delta = curr_ai - prev_ai
    if http_ok and prev_http_ok:
        if bool(record.get("has_llms_txt")) != bool(previous.get("has_llms_txt")):
            reasons.append("AI_POLICY_CHANGED")
            notes.append("added /llms.txt" if record.get("has_llms_txt") else "removed /llms.txt")

    has_changes = bool(reasons or gtm_added)
    diff_out = {
        "change_status": "changed" if has_changes else "unchanged",
        "has_changes": has_changes,
        "change_reasons": reasons,
        "added_hidden_saas": added_saas,
        "removed_hidden_saas": removed_saas,
        "added_web_technologies": added_web,
        "removed_web_technologies": removed_web,
        "added_analytics_ads": added_ads,
        "email_provider_changed": email_changed,
        "previous_email_provider": prev_email if email_changed else None,
        "gtm_pages_added": gtm_added,
        "security_score_delta": sec_delta,
        "ai_readiness_score_delta": ai_delta,
        "diff_summary": "; ".join(notes) if notes else "No material changes since last check.",
    }

    next_snapshot = build_domain_snapshot(
        record,
        missing_saas_streaks=next_saas_streaks,
        missing_web_streaks=next_web_streaks,
        consecutive_failures=0,
    )
    # Persist hysteresis-retained sets so 1-run flickers don't disappear prematurely
    next_snapshot["hidden_saas"] = effective_saas
    next_snapshot["web_technologies"] = effective_web
    return diff_out, next_snapshot
