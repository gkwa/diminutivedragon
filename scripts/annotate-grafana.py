#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "boto3",
# ]
# ///
"""Add timestamped annotations to a Grafana dashboard via the HTTP API."""

import argparse
import boto3
import datetime
import json
import os
import sys
import time
import urllib.request


GRAFANA_URL = os.environ.get("GRAFANA_URL", "https://taylormonacelli1.grafana.net")
DASHBOARD_UID = os.environ.get("DASHBOARD_UID", "tatmmtv")

_GRAFANA_TOKEN: str = ""


def _resolve_token() -> str:
    global _GRAFANA_TOKEN
    if _GRAFANA_TOKEN:
        return _GRAFANA_TOKEN
    _GRAFANA_TOKEN = os.environ.get("GRAFANA_TOKEN", "")
    if _GRAFANA_TOKEN:
        return _GRAFANA_TOKEN
    ssm = boto3.client("ssm", region_name="us-west-2")
    _GRAFANA_TOKEN = ssm.get_parameter(Name="/diminutivedragon/grafana_token", WithDecryption=True)["Parameter"]["Value"]
    return _GRAFANA_TOKEN


def auth_header() -> str:
    return f"Bearer {_resolve_token()}"


def api_get(path: str) -> dict:
    req = urllib.request.Request(
        f"{GRAFANA_URL}{path}",
        headers={"Authorization": auth_header()},
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def api_post(path: str, payload: dict) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{GRAFANA_URL}{path}",
        data=data,
        headers={"Authorization": auth_header(), "Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            delay = 2 ** attempt * 2
            print(f"429 rate limited — retrying in {delay}s", file=sys.stderr)
            time.sleep(delay)
    raise RuntimeError("unreachable")


def to_epoch_ms(timestamp: str) -> int:
    t = datetime.datetime.fromisoformat(timestamp)
    return int(t.timestamp() * 1000)


def fetch_dashboard() -> dict:
    return api_get(f"/api/dashboards/uid/{DASHBOARD_UID}")


def enable_annotations_layer(data: dict) -> None:
    dashboard = data["dashboard"]
    for ann in dashboard["annotations"]["list"]:
        if ann.get("builtIn") == 1:
            ann["hide"] = False
    api_post("/api/dashboards/db", {
        "dashboard": dashboard,
        "folderId": data.get("meta", {}).get("folderId", 0),
        "overwrite": True,
    })


def post_annotation(
    dashboard_id: int,
    epoch_ms: int,
    label: str,
    color: str | None = None,
    end_epoch_ms: int | None = None,
) -> int:
    payload: dict = {
        "dashboardId": dashboard_id,
        "dashboardUID": DASHBOARD_UID,
        "time": epoch_ms,
        "text": label if label else " ",
        "tags": ["annotation"],
    }
    if color:
        payload["color"] = color
    if end_epoch_ms is not None:
        payload["timeEnd"] = end_epoch_ms
    result = api_post("/api/annotations", payload)
    return result["id"]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Add annotations to a Grafana dashboard",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n\n"
            "  # multiple vertical lines\n"
            "  %(prog)s --time 2026-05-09T23:30:00 --label feed_time"
            " --time 2026-05-10T09:46:00 --label peak_time\n\n"
            "  # per-annotation colors (nth --color pairs with nth --time)\n"
            "  %(prog)s --time 2026-05-09T23:30:00 --label feed_time --color '#44AA44'"
            " --time 2026-05-10T09:46:00 --label peak_time --color '#FF5733'\n\n"
            "  # shaded region between two timestamps\n"
            "  %(prog)s --time 2026-05-09T23:30:00 --end-time 2026-05-10T09:46:00"
            " --label active --color '#3380FF'\n\n"
            "environment variables:\n\n"
            "  GRAFANA_URL       Grafana instance URL (default: https://taylormonacelli1.grafana.net)\n"
            "  GRAFANA_TOKEN     Service account token (required)\n"
            "  DASHBOARD_UID     Dashboard UID (default: tatmmtv)\n"
        ),
    )
    parser.add_argument("--time", dest="times", action="append", metavar="TIMESTAMP", help="annotation start time (repeatable)")
    parser.add_argument("--label", dest="labels", action="append", metavar="TEXT", help="annotation label (repeatable, paired with --time by position)")
    parser.add_argument("--color", dest="colors", action="append", metavar="HEX", help="line/region color (repeatable)")
    parser.add_argument("--end-time", dest="end_times", action="append", metavar="TIMESTAMP", help="end time for shaded region (repeatable)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if not args.times:
        print("error: at least one --time is required", file=sys.stderr)
        sys.exit(1)

    data = fetch_dashboard()
    dashboard_id: int = data["dashboard"]["id"]
    enable_annotations_layer(data)

    times = args.times
    labels = (args.labels or []) + [""] * (len(times) - len(args.labels or []))
    colors = (args.colors or []) + [None] * (len(times) - len(args.colors or []))
    end_times = (args.end_times or []) + [None] * (len(times) - len(args.end_times or []))

    for timestamp, label, color, end_time in zip(times, labels, colors, end_times):
        epoch_ms = to_epoch_ms(timestamp)
        end_epoch_ms = to_epoch_ms(end_time) if end_time else None
        annotation_id = post_annotation(dashboard_id, epoch_ms, label, color, end_epoch_ms)
        print(f"Added annotation id={annotation_id} time={timestamp} label={label}", file=sys.stderr)
        time.sleep(1)


if __name__ == "__main__":
    main()
