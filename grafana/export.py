#!/usr/bin/env -S uv run --no-active --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["boto3", "certifi"]
# ///
"""Export the live dashboard and its dependencies to grafana/export/."""

import common
import snapshot


def main() -> None:
    for name, value in snapshot.take(common.live()).items():
        common.write_export(name, value)


if __name__ == "__main__":
    main()
