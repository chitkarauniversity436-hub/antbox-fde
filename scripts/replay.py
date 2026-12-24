"""Replay JSONL webhook event files strictly through POST /webhooks/events.

Usage:
    python scripts/replay.py --url http://127.0.0.1:8000 --order asc
    python scripts/replay.py --url http://127.0.0.1:8000 --order reverse
    python scripts/replay.py --url http://127.0.0.1:8000 --order shuffle --seed 42
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.config import get_settings


def replay_events(
    *,
    base_url: str,
    events_dir: Path,
    order: str = "asc",
    seed: int = 42,
    timeout: float = 30.0,
    api_key: str = "",
) -> dict[str, int]:
    files = sorted(events_dir.glob("*.jsonl"))
    if not files:
        raise FileNotFoundError(f"No JSONL event files found in {events_dir}")

    if order == "reverse":
        files = list(reversed(files))
    elif order == "shuffle":
        rng = random.Random(seed)
        files = list(files)
        rng.shuffle(files)

    stats = {
        "files": len(files),
        "total": 0,
        "accepted": 0,
        "duplicate": 0,
        "dead_lettered": 0,
        "http_errors": 0,
    }
    endpoint = f"{base_url.rstrip('/')}/webhooks/events"
    base_headers = {"Content-Type": "application/json"}
    if api_key:
        base_headers["X-API-Key"] = api_key

    with httpx.Client(timeout=timeout) as client:
        for path in files:
            headers = {**base_headers, "X-Source-File": path.name}
            with path.open("r", encoding="utf-8") as fh:
                for line_no, raw_line in enumerate(fh, 1):
                    body = raw_line.rstrip("\r\n")
                    if not body.strip():
                        continue
                    stats["total"] += 1
                    try:
                        resp = client.post(endpoint, content=body.encode("utf-8"), headers=headers)
                    except httpx.HTTPError as exc:
                        stats["http_errors"] += 1
                        print(f"[HTTP_ERROR] {path.name}:{line_no} -> {exc}", file=sys.stderr)
                        continue

                    if resp.status_code != 200:
                        stats["http_errors"] += 1
                        print(
                            f"[HTTP_{resp.status_code}] {path.name}:{line_no} -> {resp.text[:200]}",
                            file=sys.stderr,
                        )
                        continue

                    data = resp.json()
                    status = data.get("status")
                    if status in ("accepted", "duplicate", "dead_lettered"):
                        stats[status] += 1
                    else:
                        stats["http_errors"] += 1

    print(
        f"Replay complete (order={order}, files={stats['files']}): "
        f"total={stats['total']} accepted={stats['accepted']} "
        f"duplicate={stats['duplicate']} dead_lettered={stats['dead_lettered']} "
        f"http_errors={stats['http_errors']}"
    )
    return stats


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Replay JSONL event pack via POST /webhooks/events")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of FastAPI service")
    parser.add_argument(
        "--events-dir",
        type=Path,
        default=settings.data_pack_dir / "events",
        help="Directory containing *.jsonl event files",
    )
    parser.add_argument(
        "--order",
        choices=("asc", "reverse", "shuffle"),
        default="asc",
        help="File replay order (asc, reverse, shuffle)",
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed when --order=shuffle")
    parser.add_argument("--api-key", default=settings.webhook_api_key, help="Optional X-API-Key header")
    args = parser.parse_args()

    stats = replay_events(
        base_url=args.url,
        events_dir=args.events_dir,
        order=args.order,
        seed=args.seed,
        api_key=args.api_key,
    )
    print(json.dumps(stats))
    if stats["http_errors"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
