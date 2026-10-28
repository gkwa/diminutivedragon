#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "boto3",
# ]
# ///
"""Time-weighted average probe temperature over the same clock window on consecutive days."""

import argparse
import datetime
import logging
import zoneinfo

import telemetry_cache

LOCAL = zoneinfo.ZoneInfo("America/Los_Angeles")
GAP = 300


def f(c: float) -> float:
    return c * 9 / 5 + 32


def clock(text: str) -> datetime.time:
    return datetime.datetime.strptime(text, "%H:%M").time()


def hm(seconds: int) -> str:
    h, m = divmod(round(seconds / 60), 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


def window_row(device: str, start: datetime.datetime, end: datetime.datetime) -> str:
    lo, hi = int(start.timestamp()), int(end.timestamp())
    label = f"{start:%a %m-%d}"
    rows = telemetry_cache.readings(device, lo, hi)
    if len(rows) < 2:
        return f"| {label} | | | | {hm(hi - lo)} |"
    pairs = list(zip(rows, rows[1:]))
    area = sum((t2 - t1) * (v1 + v2) / 2 for (t1, v1), (t2, v2) in pairs)
    avg = area / (rows[-1][0] - rows[0][0])
    edges = [rows[0][0] - lo, hi - rows[-1][0]]
    missing = sum(t2 - t1 for (t1, _), (t2, _) in pairs if t2 - t1 > GAP) + sum(e for e in edges if e > GAP)
    temps = [v for _, v in rows]
    return (
        f"| {label} | {f(avg):.1f}°F | {f(min(temps)):.1f}°F | {f(max(temps)):.1f}°F"
        f" | {hm(missing) if missing else ''} |"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=clock, required=True, help="window start HH:MM, on the day before --end")
    parser.add_argument("--end", type=clock, required=True, help="window end HH:MM, local time")
    parser.add_argument("--end-date", type=datetime.date.fromisoformat, default=datetime.date.today())
    parser.add_argument("--days", type=int, default=1, help="number of consecutive windows, newest first")
    parser.add_argument("--probe", type=int, default=2, help="probe index; 2 is the starter")
    parser.add_argument("--verbose", "-v", action="count", default=0)
    args = parser.parse_args()
    logging.basicConfig(level=max(logging.WARNING - 10 * args.verbose, logging.DEBUG))

    device = f"temp1_kitchen_probe{args.probe}"
    print("| start | avg | min | max | missing |")
    print("|---|---|---|---|---|")
    for back in range(args.days):
        end_day = args.end_date - datetime.timedelta(days=back)
        end = datetime.datetime.combine(end_day, args.end, LOCAL)
        start_day = end_day if args.start < args.end else end_day - datetime.timedelta(days=1)
        start = datetime.datetime.combine(start_day, args.start, LOCAL)
        print(window_row(device, start, end))


if __name__ == "__main__":
    main()
