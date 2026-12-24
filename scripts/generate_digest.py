"""Generate the deterministic daily operations digest from the database.

Usage:
    python scripts/generate_digest.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings
from app.database import get_session_factory, init_db
from app.digest import build_digest_payload, render_deterministic_digest, validate_llm_grounding
from app.repositories import load_reference_data


def main() -> None:
    settings = get_settings()
    init_db()
    SessionLocal = get_session_factory()
    reports_dir = PROJECT_ROOT / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as db:
        load_reference_data(db, settings.data_pack_dir)
        payload = build_digest_payload(db)

    md = render_deterministic_digest(payload)
    violations = validate_llm_grounding(md, payload)
    if violations:
        raise RuntimeError(f"Grounding check failed on deterministic digest: {violations}")

    md_path = reports_dir / "daily_digest_sample.md"
    json_path = reports_dir / "daily_digest_payload.json"
    md_path.write_text(md, encoding="utf-8")
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {md_path} and {json_path} (grounding check PASSED)")
    print(json.dumps(payload["summary"], indent=2))


if __name__ == "__main__":
    main()
