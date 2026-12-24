"""Phase 1 dataset inspection & data quality report generator."""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings
from app.normalization import normalize_event
from app.validation import EventValidationError


def generate_data_quality_report(data_pack_dir: Path, out_path: Path) -> dict:
    events_dir = data_pack_dir / "events"
    files = sorted(events_dir.glob("*.jsonl"))

    total_lines = 0
    schema_counts: Counter[int] = Counter()
    raw_event_types: Counter[str] = Counter()
    canonical_types: Counter[str] = Counter()
    ts_formats: Counter[str] = Counter()
    dead_reasons: Counter[str] = Counter()
    seen_ids: set[str] = set()
    duplicate_count = 0
    conflicting_dups = 0
    id_fingerprints: dict[str, str] = {}
    out_of_order_global = 0
    out_of_order_file = 0
    delayed_ist_days = 0
    prev_global_ms: int | None = None
    min_dt: datetime | None = None
    max_dt: datetime | None = None
    dead_samples: dict[str, list[str]] = {}

    for path in files:
        file_date = path.stem
        prev_file_ms: int | None = None
        with path.open("r", encoding="utf-8") as fh:
            for line_no, raw_line in enumerate(fh, 1):
                s = raw_line.strip()
                if not s:
                    continue
                total_lines += 1
                try:
                    obj = json.loads(s)
                except json.JSONDecodeError as exc:
                    dead_reasons["invalid_json"] += 1
                    dead_samples.setdefault("invalid_json", []).append(f"{path.name}:{line_no} ({exc.msg})")
                    continue
                try:
                    canon = normalize_event(obj)
                except EventValidationError as exc:
                    dead_reasons[exc.code] += 1
                    if len(dead_samples.get(exc.code, [])) < 3:
                        dead_samples.setdefault(exc.code, []).append(f"{path.name}:{line_no} — {exc.reason}")
                    continue

                fp = json.dumps(canon.model_dump(mode="json"), sort_keys=True)
                if canon.event_id in seen_ids:
                    duplicate_count += 1
                    if id_fingerprints.get(canon.event_id) != fp:
                        conflicting_dups += 1
                    continue

                seen_ids.add(canon.event_id)
                id_fingerprints[canon.event_id] = fp
                schema_counts[canon.schema_version] += 1
                raw_event_types[canon.raw_event_type] += 1
                canonical_types[canon.event_type] += 1
                ts_formats["epoch_ms" if canon.schema_version == 2 else "iso_8601_offset"] += 1

                if min_dt is None or canon.occurred_at < min_dt:
                    min_dt = canon.occurred_at
                if max_dt is None or canon.occurred_at > max_dt:
                    max_dt = canon.occurred_at

                if prev_global_ms is not None and canon.occurred_at_ms < prev_global_ms:
                    out_of_order_global += 1
                prev_global_ms = canon.occurred_at_ms
                if prev_file_ms is not None and canon.occurred_at_ms < prev_file_ms:
                    out_of_order_file += 1
                prev_file_ms = canon.occurred_at_ms

                ist_date = (canon.occurred_at + timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")
                if ist_date != file_date:
                    delayed_ist_days += 1

    # Inspect auxiliary files
    with (data_pack_dir / "requirements.csv").open("r", encoding="utf-8") as fh:
        reqs = list(csv.DictReader(fh))
    with (data_pack_dir / "deployments.csv").open("r", encoding="utf-8") as fh:
        deps = list(csv.DictReader(fh))
    msgs = [json.loads(l) for l in (data_pack_dir / "messages.jsonl").open("r", encoding="utf-8") if l.strip()]
    traces = [json.loads(l) for l in (data_pack_dir / "agent_traces.jsonl").open("r", encoding="utf-8") if l.strip()]

    msg_failures = Counter((m["account"], m["template"], m["error"]) for m in msgs if m["delivery_status"] != "delivered")

    lines = [
        "# Data Dictionary & Data Quality Report",
        "",
        f"Generated from `{data_pack_dir.as_posix()}` (original pack untouched).",
        "",
        "## 1. File Inventory",
        "",
        "| File | Records | Notes |",
        "| --- | ---: | --- |",
        f"| `events/*.jsonl` ({len(files)} files: `{files[0].name}`..`{files[-1].name}`) | {total_lines} | Arrival order in IST; mixes schema v1 and v2 |",
        f"| `requirements.csv` | {len(reqs)} | {dict(Counter(r['account'] for r in reqs))} |",
        f"| `deployments.csv` | {len(deps)} | Snapshot taken 2026-10-04: {dict(Counter(d['account'] for d in deps))} |",
        f"| `messages.jsonl` | {len(msgs)} | Outbound email & WhatsApp logs |",
        f"| `agent_traces.jsonl` | {len(traces)} | Matching agent runs (1 per requirement) |",
        "",
        "## 2. Event Ingestion Quality Breakdown",
        "",
        "| Category | Count | Share |",
        "| --- | ---: | ---: |",
        f"| Valid unique events | {len(seen_ids)} | {100*len(seen_ids)/total_lines:.2f}% |",
        f"| Duplicate `event_id` rows (exact payload match; {conflicting_dups} conflicts) | {duplicate_count} | {100*duplicate_count/total_lines:.2f}% |",
        f"| Dead-lettered / malformed records | {sum(dead_reasons.values())} | {100*sum(dead_reasons.values())/total_lines:.2f}% |",
        f"| **Total raw lines** | **{total_lines}** | **100.00%** |",
        "",
        "### Dead-Letter Error Breakdown",
        "",
        "| Error Code | Count | Sample |",
        "| --- | ---: | --- |",
    ]
    for code, cnt in dead_reasons.most_common():
        sample = "; ".join(dead_samples.get(code, [])[:2]).replace("|", "\\|")
        lines.append(f"| `{code}` | {cnt} | {sample} |")

    lines.extend(
        [
            "",
            "## 3. Schema Versions Discovered",
            "",
            "| Schema Version | Unique Valid Events | Timestamp Format | Top-Level Keys |",
            "| --- | ---: | --- | --- |",
            f"| v1 | {schema_counts[1]} | ISO 8601 with offset (`ts`) | `event_id`, `type`, `candidate_id`, `account`, `requirement_id`, `ts`, `payload` |",
            f"| v2 | {schema_counts[2]} | Epoch milliseconds (`occurred_at`) | `schema_version`, `id`, `event_type`, `occurred_at`, `data` (nested `candidate.id`, lowercase `account_code`, `req_id`) |",
            "",
            "### Event Type Mapping (16 Valid Raw Types → 8 Canonical Types)",
            "",
            "| Canonical Type | Resulting Stage | v1 Name | v2 Name | Unique Valid Count |",
            "| --- | --- | --- | --- | ---: |",
            f"| `application_received` | `applied` | `application_received` | `application.received` | {canonical_types['application_received']} |",
            f"| `sprint_submitted` | `sprint_submitted` | `sprint_submitted` | `sprint.submitted` | {canonical_types['sprint_submitted']} |",
            f"| `shortlisted` | `shortlisted` | `shortlisted` | `candidate.shortlisted` | {canonical_types['shortlisted']} |",
            f"| `interview_scheduled` | `interview_scheduled` | `interview_scheduled` | `interview.scheduled` | {canonical_types['interview_scheduled']} |",
            f"| `interview_attended` | `interview_attended` | `interview_attended` | `interview.completed` | {canonical_types['interview_attended']} |",
            f"| `offer_sent` | `offer_sent` | `offer_sent` | `offer.sent` | {canonical_types['offer_sent']} |",
            f"| `deployed` | `deployed` | `deployed` | `placement.confirmed` | {canonical_types['deployed']} |",
            f"| `offboarded` | `offboarded` | `offboarded` | `placement.ended` | {canonical_types['offboarded']} |",
            "",
            "Note: 10 v2 records carried unknown event type `interview.feedback_added` with mismatched payloads (duplicate/mutated copies of application/sprint/shortlist events) and are dead-lettered.",
            "",
            "## 4. Ordering & Timing Summary",
            "",
            f"- **Event occurrence range (UTC):** `{min_dt.isoformat() if min_dt else ''}` to `{max_dt.isoformat() if max_dt else ''}`",
            f"- **Unique valid events out-of-order vs previous global record:** {out_of_order_global}",
            f"- **Unique valid events out-of-order within same arrival file:** {out_of_order_file}",
            f"- **Unique valid events arriving on a different IST day than occurrence:** {delayed_ist_days}",
            "",
            "## 5. Outbound Message Delivery Failures",
            "",
            "| Account | Template | Error | Failed Count |",
            "| --- | --- | --- | ---: |",
        ]
    )
    for (acc, tpl, err), cnt in sorted(msg_failures.items()):
        lines.append(f"| {acc} | `{tpl}` | `{err}` | {cnt} |")
    lines.append("")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    summary = {
        "total_lines": total_lines,
        "valid_unique": len(seen_ids),
        "duplicates": duplicate_count,
        "dead_lettered": sum(dead_reasons.values()),
        "dead_reasons": dict(dead_reasons),
        "schema_counts": dict(schema_counts),
    }
    print(json.dumps(summary, indent=2))
    return summary


def main() -> None:
    settings = get_settings()
    out = PROJECT_ROOT / "reports" / "data_quality_report.md"
    generate_data_quality_report(settings.data_pack_dir, out)
    print(f"Wrote {out}")


if __name__ == "__main__":
    main()
