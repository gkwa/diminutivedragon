import concurrent.futures
import datetime
import decimal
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


def query_probe(table: object, probe: str, cutoff: int) -> list[dict]:
    kwargs: dict = {
        "KeyConditionExpression": "device_id = :dev AND #ts > :cut",
        "ExpressionAttributeNames": {"#ts": "timestamp"},
        "ExpressionAttributeValues": {":dev": probe, ":cut": cutoff},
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
    hours = float(params.get("hours", "96"))
    nocache = params.get("nocache", "0") not in ("0", "")

    cached = _cache.get(hours)
    if not nocache and cached and time.time() - cached["ts"] < CACHE_TTL:
        print(f"cache hit hours={hours}", file=sys.stderr)
        return cached["response"]

    print(f"cache miss hours={hours} nocache={nocache}", file=sys.stderr)

    cutoff = int(time.time() - hours * 3600)
    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(TABLE_NAME)

    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(query_probe, table, probe, cutoff) for probe in PROBES]
        rows: list[dict] = []
        for future in concurrent.futures.as_completed(futures):
            rows.extend(future.result())

    rows.sort(key=lambda r: (r["device_id"], r["time"]))

    response = {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,OPTIONS",
        },
        "body": json.dumps(rows, cls=DecimalEncoder),
    }
    _cache[hours] = {"ts": time.time(), "response": response}
    return response
