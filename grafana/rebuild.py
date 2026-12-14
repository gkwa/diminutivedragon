#!/usr/bin/env -S uv run --no-active --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["boto3", "certifi"]
# ///
"""Destroy the local Grafana, create an empty one and load the committed export."""

import argparse

import common
import container


def load() -> None:
    grafana = common.local()
    board = common.read_export("dashboard")
    grafana.post("/api/dashboards/db", {"dashboard": {**board, "id": None}})
    for annotation in common.read_export("annotations"):
        grafana.post("/api/annotations", annotation)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destroy-only", action="store_true", help="remove the container and stop")
    args = parser.parse_args()
    container.destroy()
    if args.destroy_only:
        return
    container.create()
    container.wait_until_healthy()
    load()


if __name__ == "__main__":
    main()
