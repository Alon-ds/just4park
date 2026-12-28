"""Wipe uploaded ticket files past their 90-day retention. Run daily (systemd timer)."""

import asyncio

from services.appeals_service.services.storage import purge_expired
from services.shared.database import SessionLocal


async def main() -> None:
    """Erase the uploaded ticket files whose 90-day retention has ended and print how many were
    erased.
    """
    async with SessionLocal() as session:
        wiped = await purge_expired(session)
    print(f"purged {wiped} appeal file(s)")


if __name__ == "__main__":
    asyncio.run(main())
