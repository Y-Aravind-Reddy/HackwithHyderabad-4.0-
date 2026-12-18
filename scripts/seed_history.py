"""Load the synthetic account history into Hindsight.

Usage (from the repository root, with HINDSIGHT_BASE_URL set):
    python -m scripts.seed_history            # add history
    python -m scripts.seed_history --reset    # clear each account's memory bank first
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timezone

from backend.app.accounts import ACCOUNTS
from backend.app.config import get_settings
from backend.app.memory import HindsightMemory, MemoryUnavailableError

from scripts.seed_data import SEED_NOTES


def _name_for(account_id: str) -> str:
    return next(a.name for a in ACCOUNTS if a.id == account_id)


async def seed(reset: bool) -> int:
    settings = get_settings()
    memory = HindsightMemory(
        base_url=settings.hindsight_base_url,
        api_key=settings.hindsight_api_key,
        timeout=settings.hindsight_timeout,
    )
    try:
        if reset:
            for account in ACCOUNTS:
                await memory.reset(account.id)
                print(f"Reset memory for {account.name}")
        loaded = 0
        for note in SEED_NOTES:
            when = datetime.fromisoformat(note.date).replace(tzinfo=timezone.utc)
            metadata = {
                "account_id": note.account_id,
                "account_name": _name_for(note.account_id),
                "topic": note.topic,
                "date": note.date,
                "source": "seed",
            }
            await memory.retain(note.account_id, f"Call note ({note.date}): {note.text}", metadata, timestamp=when)
            loaded += 1
            print(f"[{loaded:02d}/{len(SEED_NOTES)}] {note.account_id} {note.date} {note.topic}")
    except MemoryUnavailableError as exc:
        print(f"Seeding stopped: {exc}", file=sys.stderr)
        print("Check HINDSIGHT_BASE_URL and HINDSIGHT_API_KEY, then rerun.", file=sys.stderr)
        return 1
    print(f"Done. Retained {loaded} call notes across {len(ACCOUNTS)} accounts.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="clear each account's memory bank before seeding")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(seed(args.reset)))


if __name__ == "__main__":
    main()
