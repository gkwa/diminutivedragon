"""Read the dashboard and everything it depends on from any Grafana instance.

Only the fields named here are kept, so user identity fields never reach disk.
"""

import common

ANNOTATION_LIMIT = 5000
DATASOURCE_FIELDS = ("uid", "name", "type", "access", "url", "basicAuth", "isDefault", "jsonData")


def dashboard(grafana: common.Grafana) -> dict:
    found = grafana.get(f"/api/dashboards/uid/{common.DASHBOARD_UID}")["dashboard"]
    return {key: value for key, value in found.items() if key not in ("id", "version")}


def datasource_uids(board: dict) -> list[str]:
    found: set[str] = set()
    pending: list[object] = [board]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        pending.extend(node.values())
        reference = node.get("datasource")
        if isinstance(reference, dict) and reference.get("type") != "grafana":
            found.add(reference["uid"])
    return sorted(found)


def datasources(grafana: common.Grafana, board: dict) -> list[dict]:
    result = []
    for uid in datasource_uids(board):
        found = grafana.get(f"/api/datasources/uid/{uid}")
        entry = {key: found[key] for key in DATASOURCE_FIELDS}
        entry["secureJsonFields"] = sorted(found.get("secureJsonFields", {}))
        result.append(entry)
    return result


def plugins(grafana: common.Grafana, board: dict, sources: list[dict]) -> list[dict]:
    wanted = {("datasource", source["type"]) for source in sources}
    wanted |= {("panel", panel["type"]) for panel in board["panels"]}
    installed = {(p["type"], p["id"]): p for p in grafana.get("/api/plugins")}
    result = []
    for kind, plugin_id in sorted(wanted):
        found = installed[(kind, plugin_id)]
        core = found.get("signature") == "internal"
        version = None if core else found["info"]["version"]
        result.append({"id": plugin_id, "type": kind, "core": core, "version": version})
    return result


def _all_annotations(grafana: common.Grafana) -> list[dict]:
    """Raise the limit until the answer is shorter than it, so nothing is cut off.

    Paging by time is unsafe: one long range annotation hides the rows before it.
    """
    limit = ANNOTATION_LIMIT
    while True:
        rows = grafana.get(f"/api/annotations?limit={limit}")
        if len(rows) < limit:
            return rows
        limit *= 2


def _require_complete(grafana: common.Grafana, tags: set[str], rows: list[dict]) -> None:
    """Count each tag a second way, in case the server caps the listing silently."""
    answer = grafana.get("/api/annotations/tags?limit=100000")["result"]["tags"]
    counted = {entry["tag"]: entry["count"] for entry in answer}
    for tag in sorted(tags):
        listed = sum(tag in row["tags"] for row in rows)
        if listed != counted.get(tag, 0):
            raise RuntimeError(
                f"{grafana.base_url}: listed {listed} annotations tagged {tag}, "
                f"but it counts {counted.get(tag, 0)}"
            )


def annotation_tags(board: dict) -> set[str]:
    queries = board["annotations"]["list"]
    return {tag for query in queries for tag in query.get("target", {}).get("tags", [])}


def annotations(grafana: common.Grafana, board: dict) -> list[dict]:
    tags = annotation_tags(board)
    listed = _all_annotations(grafana)
    _require_complete(grafana, tags, listed)
    rows = [
        {
            "time": row["time"],
            "timeEnd": row["timeEnd"],
            "text": row["text"],
            "tags": sorted(row["tags"]),
            "dashboardUID": row.get("dashboardUID"),
        }
        for row in listed
        if row.get("dashboardUID") == common.DASHBOARD_UID or tags & set(row["tags"])
    ]
    return sorted(rows, key=lambda r: (r["time"], r["timeEnd"], r["text"], r["tags"]))


def take(grafana: common.Grafana) -> dict[str, object]:
    board = dashboard(grafana)
    sources = datasources(grafana, board)
    return {
        "grafana": {"version": grafana.get("/api/health")["version"]},
        "dashboard": board,
        "datasources": sources,
        "plugins": plugins(grafana, board, sources),
        "annotations": annotations(grafana, board),
    }
