import datetime
import json
import subprocess
import sys
import time


def query_probe(probe: str, cutoff: int) -> list[dict]:
    result = subprocess.run(
        [
            "aws", "dynamodb", "query",
            "--table-name", "temp1_telemetry",
            "--key-condition-expression", "device_id = :dev AND #ts > :cut",
            "--expression-attribute-names", '{"#ts": "timestamp"}',
            "--expression-attribute-values",
            json.dumps({":dev": {"S": probe}, ":cut": {"N": str(cutoff)}}),
            "--no-scan-index-forward",
            "--output", "json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(result.stdout)
    now = time.time()
    rows = []
    for item in data.get("Items", []):
        ts = int(item["timestamp"]["N"])
        temp = float(item["temperature"]["N"])
        iso = datetime.datetime.fromtimestamp(ts, tz=datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"
        )
        d = int(now - ts)
        h, r = divmod(d, 3600)
        m, s = divmod(r, 60)
        ago = f"{h}h{m:02d}m" if h else f"{m}m{s:02d}s" if m else f"{s}s"
        rows.append({"probe": probe, "iso_time": iso, "ago": ago, "temperature_c": temp})
    return rows


def main() -> None:
    cutoff = int(time.time()) - 1800
    probes = [
        "temp1_kitchen_probe0",
        "temp1_kitchen_probe1",
        "temp1_kitchen_probe2",
        "temp1_kitchen_probe3",
    ]
    all_rows: list[dict] = []
    for probe in probes:
        all_rows.extend(query_probe(probe, cutoff))
    latest: dict[str, dict] = {}
    for row in all_rows:
        if row["probe"] not in latest or row["iso_time"] > latest[row["probe"]]["iso_time"]:
            latest[row["probe"]] = row
    result = sorted(latest.values(), key=lambda r: r["probe"])
    json.dump(result, sys.stdout, indent=2)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
