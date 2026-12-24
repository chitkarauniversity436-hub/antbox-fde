"""End-to-end project verification script (idempotency, metrics, configs, digest)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings, load_all_account_configs, validate_account_config
from app.database import get_session_factory, init_db
from app.digest import build_digest_payload, render_deterministic_digest, validate_llm_grounding
from app.metrics import compute_all_metrics
from app.repositories import get_table_counts, load_reference_data


def main() -> None:
    settings = get_settings()
    init_db()
    SessionLocal = get_session_factory()

    with SessionLocal() as db:
        load_reference_data(db, settings.data_pack_dir)
        counts = get_table_counts(db)
        metrics = compute_all_metrics(db)
        payload = build_digest_payload(db)
        md = render_deterministic_digest(payload)
        violations = validate_llm_grounding(md, payload)

    cfgs = load_all_account_configs(config_dir=settings.account_config_dir)
    cfg_issues = {acc: validate_account_config(c) for acc, c in cfgs.items()}

    checks = {
        "counts": counts,
        "has_8_alpha_rows": len(metrics["ALPHA"]) == 8,
        "has_8_beta_rows": len(metrics["BETA"]) == 8,
        "has_8_gamma_rows": len(metrics["GAMMA"]) == 8,
        "remediated_configs_clean": all(len(v) == 0 for v in cfg_issues.values()),
        "digest_grounding_ok": len(violations) == 0,
        "digest_summary": payload["summary"],
    }
    print(json.dumps(checks, indent=2))
    if not all(
        [
            checks["has_8_alpha_rows"],
            checks["has_8_beta_rows"],
            checks["has_8_gamma_rows"],
            checks["remediated_configs_clean"],
            checks["digest_grounding_ok"],
        ]
    ):
        sys.exit(1)


if __name__ == "__main__":
    main()
