"""Platform times are China local time; documents store UTC (DESIGN 6)."""

from __future__ import annotations

from datetime import UTC, datetime
from zoneinfo import ZoneInfo

# The IANA zone, not a fixed +08:00: China observed summer time in 1986-1991.
# On Windows the zone data comes from the tzdata package (a dependency).
SHANGHAI = ZoneInfo("Asia/Shanghai")


def shanghai_to_utc(text: str, fmt: str) -> datetime:
    """Parse a time shown in China local time, e.g. "2007-03-16 20:50:25", into UTC."""
    return datetime.strptime(text, fmt).replace(tzinfo=SHANGHAI).astimezone(UTC)
