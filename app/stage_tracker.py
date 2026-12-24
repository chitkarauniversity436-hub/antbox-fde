"""Deterministic event-time candidate stage tracker.

Tie-breaking rule (documented in ASSUMPTIONS.md):
When comparing two events for the same candidate, the newer state wins by the tuple:
    (occurred_at_ms, STAGE_TIE_RANK[stage], event_id)

- `occurred_at_ms` guarantees arrival order never overwrites a newer event.
- `STAGE_TIE_RANK[stage]` ensures forward lifecycle progress wins if two events share the exact millisecond.
- `event_id` provides a total, deterministic order independent of arrival/replay sequence.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import CandidateCurrentStage
from app.schemas import CanonicalEvent
from app.validation import STAGE_TIE_RANK


def event_order_key(occurred_at_ms: int, stage: str, event_id: str) -> tuple[int, int, str]:
    """Return the deterministic comparison key for candidate stage ordering."""
    return (occurred_at_ms, STAGE_TIE_RANK.get(stage, 0), event_id)


def update_candidate_stage(db: Session, event: CanonicalEvent) -> bool:
    """Update `candidate_current_stage` only if `event` is strictly newer under event-time rules.

    Also preserves `latest_sprint_score` even when the score event arrives out of order.
    Returns True if the current stage pointer moved to `event`, False otherwise.
    """
    existing = db.get(CandidateCurrentStage, event.candidate_id)
    new_key = event_order_key(event.occurred_at_ms, event.stage, event.event_id)

    if existing is None:
        db.add(
            CandidateCurrentStage(
                candidate_id=event.candidate_id,
                current_stage=event.stage,
                last_event_id=event.event_id,
                last_event_type=event.event_type,
                last_occurred_at=event.occurred_at,
                last_occurred_at_ms=event.occurred_at_ms,
                last_account=event.account,
                last_requirement_id=event.requirement_id,
                latest_sprint_score=event.sprint_score,
            )
        )
        return True

    # Always backfill sprint score if an out-of-order sprint_submitted arrives
    if event.sprint_score is not None and existing.latest_sprint_score is None:
        existing.latest_sprint_score = event.sprint_score

    existing_key = event_order_key(
        existing.last_occurred_at_ms, existing.current_stage, existing.last_event_id
    )
    if new_key > existing_key:
        existing.current_stage = event.stage
        existing.last_event_id = event.event_id
        existing.last_event_type = event.event_type
        existing.last_occurred_at = event.occurred_at
        existing.last_occurred_at_ms = event.occurred_at_ms
        existing.last_account = event.account
        existing.last_requirement_id = event.requirement_id
        if event.sprint_score is not None:
            existing.latest_sprint_score = event.sprint_score
        return True

    return False
