#!/usr/bin/env -S uv run --no-active --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["boto3", "certifi", "polars"]
# ///
"""Check the local rebuild against the committed export and the live Grafana.

Exit status: 0 all match, 1 the rebuild is wrong, 2 only live has drifted
from the committed export.
"""

import sys

import common
import compare
import snapshot
import temperature

# The local image is the published tag nearest live, so versions are checked apart.
NAMES = ["dashboard", "datasources", "plugins", "annotations"]


def without_default_flag(taken: dict) -> dict:
    """Grafana forces a lone data source to be the default, so ignore the flag.

    Every panel names its data source by uid, so no panel depends on it.
    """
    sources = [{k: v for k, v in s.items() if k != "isDefault"} for s in taken["datasources"]]
    return {**taken, "datasources": sources}


def rebuild_problems(exported: dict, live: common.Grafana) -> list[str]:
    local = common.local()
    actual = snapshot.take(local)
    found = compare.snapshots(without_default_flag(exported), without_default_flag(actual), NAMES)
    wanted = exported["grafana"]["version"].split("-")[0]
    if actual["grafana"]["version"].split("-")[0] != wanted:
        found.append(f"local Grafana is {actual['grafana']['version']}, wanted {wanted}")
    expected_rows = temperature.rows(live)
    try:
        actual_rows = temperature.rows(local)
    except RuntimeError as error:
        return [*found, f"local temperature query failed: {error}"]
    if expected_rows.is_empty():
        found.append("live temperature query returned no rows, so nothing was proven")
    if not expected_rows.equals(actual_rows):
        found.append(f"temperature rows differ: live {expected_rows.shape}, local {actual_rows.shape}")
    return found


def main() -> None:
    exported = {name: common.read_export(name) for name in ["grafana", *NAMES]}
    live = common.live()
    broken = rebuild_problems(exported, live)
    drifted = compare.snapshots(exported, snapshot.take(live), ["grafana", *NAMES])
    for line in broken:
        print(f"mismatch: {line}", file=sys.stderr)
    for line in drifted:
        print(f"drift: {line}", file=sys.stderr)
    if broken:
        sys.exit(1)
    if drifted:
        sys.exit(2)


if __name__ == "__main__":
    main()
