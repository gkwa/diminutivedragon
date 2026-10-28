"""Day-granular disk cache in front of the temp1_telemetry DynamoDB table.

Each probe's readings are stored per UTC day under CACHE_ROOT.
A day is cached only once it has fully elapsed plus a settle margin,
so a cached file never goes stale and is never refetched.
The current day is always queried live.
"""

import datetime
import json
import logging
import pathlib

import boto3

TABLE = "temp1_telemetry"
CACHE_ROOT = pathlib.Path("/Users/mtm/.cache/diminutivedragon")
SETTLE = datetime.timedelta(minutes=10)
UTC = datetime.timezone.utc

log = logging.getLogger(__name__)

Reading = tuple[int, float]


def _query(device: str, lo: int, hi: int) -> list[Reading]:
    table = boto3.resource("dynamodb").Table(TABLE)
    kwargs: dict = {
        "KeyConditionExpression": "device_id = :dev AND #ts BETWEEN :lo AND :hi",
        "ExpressionAttributeNames": {"#ts": "timestamp"},
        "ExpressionAttributeValues": {":dev": device, ":lo": lo, ":hi": hi},
    }
    rows: list[Reading] = []
    while True:
        page = table.query(**kwargs)
        rows += [(int(i["timestamp"]), float(i["temperature"])) for i in page["Items"]]
        if "LastEvaluatedKey" not in page:
            return sorted(rows)
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def _day_bounds(day: datetime.date) -> tuple[int, int]:
    start = datetime.datetime.combine(day, datetime.time(), UTC)
    return int(start.timestamp()), int(start.timestamp()) + 86_399


def _day(device: str, day: datetime.date) -> list[Reading]:
    lo, hi = _day_bounds(day)
    complete = datetime.datetime.fromtimestamp(hi + 1, UTC) + SETTLE <= datetime.datetime.now(UTC)
    path = CACHE_ROOT / device / f"{day.isoformat()}.json"
    if complete and path.exists():
        log.debug("cache hit %s", path)
        return [tuple(r) for r in json.loads(path.read_text())]
    log.info("dynamodb query %s %s", device, day)
    rows = _query(device, lo, hi)
    if not complete:
        return rows
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows) + "\n")
    tmp.replace(path)
    return rows


def readings(device: str, lo: int, hi: int) -> list[Reading]:
    """Return (epoch, celsius) readings for device with lo <= epoch <= hi, oldest first."""
    first = datetime.datetime.fromtimestamp(lo, UTC).date()
    last = datetime.datetime.fromtimestamp(hi, UTC).date()
    rows: list[Reading] = []
    day = first
    while day <= last:
        rows += [r for r in _day(device, day) if lo <= r[0] <= hi]
        day += datetime.timedelta(days=1)
    return rows
