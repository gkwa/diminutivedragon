import base64
import concurrent.futures
import datetime
import decimal
import gzip
import json
import os
import sys
import time

import boto3

TABLE_NAME = os.environ.get("TABLE_NAME", "temp1_telemetry")
API_KEY = os.environ.get("API_KEY", "")
CACHE_TTL = int(os.environ.get("CACHE_TTL", "300"))

_cache: dict = {}

print("cold start", file=sys.stderr)

PROBES = [
    "temp1_kitchen_probe0",
    "temp1_kitchen_probe1",
    "temp1_kitchen_probe2",
    "temp1_kitchen_probe3",
]


class DecimalEncoder(json.JSONEncoder):
    def default(self, obj: object) -> object:
        if isinstance(obj, decimal.Decimal):
            return float(obj)
        return super().default(obj)


def query_probe(table: object, probe: str, from_ts: int, to_ts: int) -> list[dict]:
    kwargs: dict = {
        "KeyConditionExpression": "device_id = :dev AND #ts BETWEEN :from_ts AND :to_ts",
        "ExpressionAttributeNames": {"#ts": "timestamp"},
        "ExpressionAttributeValues": {":dev": probe, ":from_ts": from_ts, ":to_ts": to_ts},
    }
    rows: list[dict] = []
    while True:
        response = table.query(**kwargs)
        for item in response.get("Items", []):
            ts = int(item["timestamp"])
            rows.append(
                {
                    "device_id": str(item["device_id"]),
                    "time": datetime.datetime.fromtimestamp(
                        ts, tz=datetime.timezone.utc
                    ).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "temperature_f": float(item["temperature"]) * 9 / 5 + 32,
                }
            )
        last = response.get("LastEvaluatedKey")
        if not last:
            break
        kwargs["ExclusiveStartKey"] = last
    return rows


def build_response(rows: list[dict], accept_encoding: str) -> dict:
    body_str = json.dumps(rows, cls=DecimalEncoder)
    headers = {
        "Content-Type": "application/json",
        "Access-Control-Allow-Origin": "*",
        "Access-Control-Allow-Methods": "GET,OPTIONS",
    }
    if "gzip" in accept_encoding:
        compressed = gzip.compress(body_str.encode("utf-8"), compresslevel=6)
        headers["Content-Encoding"] = "gzip"
        return {
            "statusCode": 200,
            "headers": headers,
            "body": base64.b64encode(compressed).decode("ascii"),
            "isBase64Encoded": True,
        }
    return {
        "statusCode": 200,
        "headers": headers,
        "body": body_str,
    }


def handler(event: dict, context: object) -> dict:
    if API_KEY:
        provided = (event.get("headers") or {}).get("x-api-key", "")
        if provided != API_KEY:
            return {
                "statusCode": 403,
                "headers": {"Content-Type": "application/json"},
                "body": '{"message":"Forbidden"}',
            }

    params = event.get("queryStringParameters") or {}
    nocache = params.get("nocache", "0") not in ("0", "")
    accept_encoding = (event.get("headers") or {}).get("accept-encoding", "")

    from_ms = params.get("from")
    to_ms = params.get("to")
    if from_ms and to_ms:
        from_ts = int(from_ms) // 1000
        to_ts = int(to_ms) // 1000
    else:
        hours = float(params.get("hours", "96"))
        to_ts = int(time.time())
        from_ts = to_ts - int(hours * 3600)

    from_bucket = (from_ts // CACHE_TTL) * CACHE_TTL
    to_bucket = (to_ts // CACHE_TTL) * CACHE_TTL
    cache_key = (from_bucket, to_bucket)
    cached = _cache.get(cache_key)
    if not nocache and cached and time.time() - cached["ts"] < CACHE_TTL:
        print(f"cache hit from={from_ts} to={to_ts}", file=sys.stderr)
        return build_response(cached["rows"], accept_encoding)

    print(f"cache miss from={from_ts} to={to_ts} nocache={nocache}", file=sys.stderr)

    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(TABLE_NAME)

    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(query_probe, table, probe, from_bucket, to_bucket) for probe in PROBES]
        rows: list[dict] = []
        for future in concurrent.futures.as_completed(futures):
            rows.extend(future.result())

    rows.sort(key=lambda r: (r["device_id"], r["time"]))

    _cache[cache_key] = {"ts": time.time(), "rows": rows}
    return build_response(rows, accept_encoding)
