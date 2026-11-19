"""Date boundary helpers for inclusive date filters."""

from datetime import UTC, date, datetime, time, timedelta


def start_of_day(value: date) -> datetime:
    return datetime.combine(value, time.min, tzinfo=UTC)


def start_of_next_day(value: date) -> datetime:
    return datetime.combine(value + timedelta(days=1), time.min, tzinfo=UTC)
