"""Run the temperature panel's query over a fixed past window."""

import datetime

import common
import polars

PANEL_TITLE = "Sourdough temperature"
WINDOW_START = datetime.datetime(2026, 12, 12, 0, 0, tzinfo=datetime.UTC)
WINDOW_END = datetime.datetime(2026, 12, 12, 6, 0, tzinfo=datetime.UTC)


def rows(grafana: common.Grafana) -> polars.DataFrame:
    board = common.read_export("dashboard")
    panel = next(p for p in board["panels"] if p["title"] == PANEL_TITLE)
    start = str(int(WINDOW_START.timestamp() * 1000))
    end = str(int(WINDOW_END.timestamp() * 1000))
    # The browser normally expands these two dashboard variables.
    target = dict(panel["targets"][0])
    target["url"] = target["url"].replace("${__from}", start).replace("${__to}", end)
    payload = {"queries": [target], "from": start, "to": end}
    result = grafana.post("/api/ds/query", payload)["results"][target["refId"]]
    if result.get("error"):
        raise RuntimeError(f"{grafana.base_url}: {result['error']}")
    frames = []
    for frame in result["frames"]:
        columns = {}
        for field, values in zip(frame["schema"]["fields"], frame["data"]["values"]):
            labels = ",".join(f"{k}={v}" for k, v in sorted(field.get("labels", {}).items()))
            columns[f"{field['name']}{{{labels}}}" if labels else field["name"]] = values
        if columns:
            frames.append(polars.DataFrame(columns, strict=False))
    if not frames:
        return polars.DataFrame()
    table = polars.concat(frames, how="diagonal")
    return table.select(sorted(table.columns)).sort(sorted(table.columns))
