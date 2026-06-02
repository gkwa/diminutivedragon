#!/usr/bin/env -S uv run
# /// script
# requires-python = ">=3.12"
# dependencies = [
#   "boto3",
# ]
# ///
"""Delete Grafana annotations by ID, tag, dashboard, or time range."""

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


def api_get(path: str) -> list | dict:
    req = urllib.request.Request(
        f"{GRAFANA_URL}{path}",
        headers={"Authorization": auth_header()},
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def api_delete(path: str) -> None:
    req = urllib.request.Request(
        f"{GRAFANA_URL}{path}",
        headers={"Authorization": auth_header()},
        method="DELETE",
    )
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req):
                return
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 4:
                raise
            delay = 2 ** attempt * 2
            print(f"429 rate limited — retrying in {delay}s", file=sys.stderr)
            time.sleep(delay)


def to_epoch_ms(timestamp: str) -> int:
    t = datetime.datetime.fromisoformat(timestamp)
    return int(t.timestamp() * 1000)


def fetch_annotations(params: dict) -> list[dict]:
    params.setdefault("limit", 1000)
    qs = "&".join(f"{k}={v}" for k, v in params.items())
    return api_get(f"/api/annotations?{qs}")  # type: ignore[return-value]


def delete_annotations(annotations: list[dict], dry_run: bool) -> None:
    for ann in annotations:
        ann_id = ann["id"]
        label = ann.get("text", "").strip() or "(no label)"
        if dry_run:
            print(f"would delete id={ann_id} label={label}", file=sys.stderr)
            continue
        api_delete(f"/api/annotations/{ann_id}")
        print(f"Deleted id={ann_id} label={label}", file=sys.stderr)
        time.sleep(1)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Delete Grafana annotations",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  # delete all annotations on the configured dashboard\n"
            "  %(prog)s --dashboard\n\n"
            "  # preview without deleting\n"
            "  %(prog)s --dashboard --dry-run\n\n"
            "  # delete a specific annotation by id\n"
            "  %(prog)s --id 4\n\n"
            "  # delete all annotations with a given tag\n"
            "  %(prog)s --tag annotation\n\n"
            "  # delete all annotations before a timestamp\n"
            "  %(prog)s --before 2026-03-26T00:00:00\n\n"
            "environment variables:\n\n"
            "  GRAFANA_URL       Grafana instance URL (default: https://taylormonacelli1.grafana.net)\n"
            "  GRAFANA_TOKEN     Service account token (required)\n"
            "  DASHBOARD_UID     Dashboard UID (default: tatmmtv)\n"
        ),
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--id", type=int, metavar="N", help="delete a single annotation by id")
    group.add_argument("--dashboard", action="store_true", help="delete all annotations on the configured dashboard")
    group.add_argument("--tag", metavar="TAG", help="delete all annotations with this tag")
    group.add_argument("--before", metavar="TIMESTAMP", help="delete all annotations before this ISO 8601 timestamp")
    group.add_argument("--all", dest="all_", action="store_true", help="delete every annotation (use with caution)")
    parser.add_argument("--dry-run", action="store_true", help="print what would be deleted without deleting")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.id is not None:
        if args.dry_run:
            print(f"would delete id={args.id}", file=sys.stderr)
            return
        api_delete(f"/api/annotations/{args.id}")
        print(f"Deleted id={args.id}", file=sys.stderr)
        return

    if args.dashboard:
        annotations = fetch_annotations({"dashboardUID": DASHBOARD_UID})
    elif args.tag:
        annotations = fetch_annotations({"tags": args.tag})
    elif args.before:
        end_ms = to_epoch_ms(args.before)
        annotations = fetch_annotations({"to": end_ms})
    else:
        annotations = fetch_annotations({})

    delete_annotations(annotations, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
