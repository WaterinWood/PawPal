"""One idea of "now" and "today" for the whole app.

Set APP_TIMEZONE (e.g. Asia/Singapore) when the server runs in another timezone — Docker
images and most cloud hosts run in UTC, which would otherwise flip the owner's "today"
at 08:00 Singapore time. Without it, the server's local time is used.
Stored timestamps (created_at, done_at…) stay naive UTC, as before.
"""
import os
from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def _utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def app_tz():
    name = os.environ.get('APP_TIMEZONE')
    if not name:
        return None
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def local_now():
    """Naive datetime in the app's timezone."""
    tz = app_tz()
    if tz is None:
        return datetime.now()
    return _utcnow().replace(tzinfo=timezone.utc).astimezone(tz).replace(tzinfo=None)


def local_today():
    return local_now().date()


def utc_start_of_local_day():
    """Naive-UTC timestamp of local midnight today — for comparing with utcnow-based created_at."""
    tz = app_tz() or datetime.now().astimezone().tzinfo
    midnight = datetime.combine(local_today(), time.min).replace(tzinfo=tz)
    return midnight.astimezone(timezone.utc).replace(tzinfo=None)


def utc_to_local_date(dt):
    """Local calendar date of a naive-UTC timestamp."""
    tz = app_tz() or datetime.now().astimezone().tzinfo
    return dt.replace(tzinfo=timezone.utc).astimezone(tz).date()


def local_to_utc(dt):
    """Naive local datetime (app timezone) → naive UTC."""
    tz = app_tz() or datetime.now().astimezone().tzinfo
    return dt.replace(tzinfo=tz).astimezone(timezone.utc).replace(tzinfo=None)
