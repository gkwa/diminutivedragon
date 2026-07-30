#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "boto3",
# ]
# ///
"""One-shot: harvest bake logs, pull probe2 temps, fit ln(hours) on temp + inoculation."""

import datetime
import math
import pathlib
import re
import statistics
import typing
import zoneinfo

import boto3

VAULT = pathlib.Path("/Users/mtm/Documents/Obsidian Vault")
LOCAL = zoneinfo.ZoneInfo("America/Los_Angeles")
TABLE = "temp1_telemetry"
DEVICE = "temp1_kitchen_probe2"
CENTER_T = 73.0
CENTER_I = math.log(5.0)

PEAK = re.compile(r"##\s*Starter peak duration.*?```yaml(.*?)```", re.DOTALL | re.I)
FED = re.compile(r'fed:\s*"?([0-9T:\-]+)"?')
PEAKED = re.compile(r'peaked:\s*"?([0-9T:\-]+)"?')
BUILD = re.compile(r"Build amounts:(.*?)(?:\n##|\nRatio|\Z)", re.DOTALL | re.I)
STARTER = re.compile(r"[-*]\s*starter:\s*([\d.]+)\s*g", re.I)
WATER = re.compile(r"[-*]\s*water:\s*([\d.]+)\s*g", re.I)


def epoch(stamp: str) -> int:
    if len(stamp) == 16:
        stamp += ":00"
    naive = datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%S")
    return int(naive.replace(tzinfo=LOCAL).timestamp())


def harvest() -> typing.List[typing.Dict[str, typing.Any]]:
    rows = []
    for path in sorted(VAULT.glob("bake log *.md")):
        text = path.read_text(encoding="utf-8")
        block = PEAK.search(text)
        if not block:
            continue
        fed, peaked = FED.search(block.group(1)), PEAKED.search(block.group(1))
        build = BUILD.search(text)
        if not (fed and peaked and build):
            continue
        s, w = STARTER.search(build.group(1)), WATER.search(build.group(1))
        if not (s and w):
            continue
        rows.append({
            "log": path.stem,
            "fed": fed.group(1),
            "peaked": peaked.group(1),
            "inoc_pct": 100.0 * float(s.group(1)) / float(w.group(1)),
        })
    rows.sort(key=lambda r: r["fed"])
    return rows


def temps_f(client: typing.Any, start: int, end: int) -> typing.List[float]:
    pages = client.get_paginator("query").paginate(
        TableName=TABLE,
        KeyConditionExpression="device_id = :d AND #ts BETWEEN :s AND :e",
        ExpressionAttributeNames={"#ts": "timestamp"},
        ExpressionAttributeValues={
            ":d": {"S": DEVICE}, ":s": {"N": str(start)}, ":e": {"N": str(end)},
        },
    )
    return [
        float(i["temperature"]["N"]) * 9 / 5 + 32
        for page in pages for i in page.get("Items", [])
    ]


def ols2(
    x1: typing.List[float], x2: typing.List[float], y: typing.List[float]
) -> typing.Tuple[float, float, float, float, float]:
    """Two-predictor least squares by normal equations. Returns (a, b1, b2, r2, sd)."""
    m1, m2, my = statistics.fmean(x1), statistics.fmean(x2), statistics.fmean(y)
    d1 = [v - m1 for v in x1]
    d2 = [v - m2 for v in x2]
    dy = [v - my for v in y]
    s11 = sum(v * v for v in d1)
    s22 = sum(v * v for v in d2)
    s12 = sum(a * b for a, b in zip(d1, d2))
    s1y = sum(a * b for a, b in zip(d1, dy))
    s2y = sum(a * b for a, b in zip(d2, dy))
    det = s11 * s22 - s12 * s12
    b1 = (s22 * s1y - s12 * s2y) / det
    b2 = (s11 * s2y - s12 * s1y) / det
    a = my - b1 * m1 - b2 * m2
    resid = [yy - (a + b1 * v1 + b2 * v2) for v1, v2, yy in zip(x1, x2, y)]
    ss_res = sum(r * r for r in resid)
    r2 = 1 - ss_res / sum(v * v for v in dy)
    sd = math.sqrt(ss_res / (len(y) - 3))
    return a, b1, b2, r2, sd


def main() -> None:
    client = boto3.client("dynamodb", region_name="us-west-2")
    rows = harvest()

    for r in rows:
        series = temps_f(client, epoch(r["fed"]), epoch(r["peaked"]))
        r["hours"] = (epoch(r["peaked"]) - epoch(r["fed"])) / 3600.0
        r["mean_f"] = statistics.fmean(series)
        r["n"] = len(series)
        print(f"  {r['log']:24s} {r['hours']:6.2f}h {r['mean_f']:6.2f}F "
              f"{r['inoc_pct']:6.2f}%  n={r['n']}")

    x1 = [r["mean_f"] - CENTER_T for r in rows]
    x2 = [math.log(r["inoc_pct"]) - CENTER_I for r in rows]
    y = [math.log(r["hours"]) for r in rows]
    a, b_t, b_i, r2, sd = ols2(x1, x2, y)

    print(f"\n  n                       = {len(rows)}")
    print(f"  hours at 73F, 5% inoc   = {math.exp(a):.2f}")
    print(f"  b_temp (per F)          = {b_t:+.5f}  ({(1 - math.exp(b_t)) * 100:+.2f}% per F)")
    print(f"  implied Q10             = {math.exp(-18 * b_t):.3f}")
    print(f"  b_inoc (per ln unit)    = {b_i:+.5f}")
    print(f"  r squared               = {r2:.3f}")
    print(f"  residual sd (log)       = {sd:.4f}  -> ±{(math.exp(sd) - 1) * 100:.1f}%")
    print(f"\n  predict: hours = {math.exp(a):.2f} * exp({b_t:+.5f}*(T-73)) "
          f"* (inoc/5)**{b_i:+.5f}")


if __name__ == "__main__":
    main()
