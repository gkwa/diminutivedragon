"""Read the dashboard and everything it depends on from any Grafana instance.

Only the fields named here are kept, so user identity fields never reach disk.
"""

import common

ANNOTATION_PAGE = 5000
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
    """Page backwards through time until nothing new arrives, so no limit truncates."""
    seen: dict[int, dict] = {}
    window = ""
    while True:
        page = grafana.get(f"/api/annotations?limit={ANNOTATION_PAGE}{window}")
        fresh = [row for row in page if row["id"] not in seen]
        if not fresh:
            return list(seen.values())
        seen.update({row["id"]: row for row in fresh})
        oldest = min(row["time"] for row in seen.values())
        window = f"&from=1&to={oldest}"


def annotation_tags(board: dict) -> set[str]:
    queries = board["annotations"]["list"]
    return {tag for query in queries for tag in query.get("target", {}).get("tags", [])}


def annotations(grafana: common.Grafana, board: dict) -> list[dict]:
    tags = annotation_tags(board)
    rows = [
        {
            "time": row["time"],
            "timeEnd": row["timeEnd"],
            "text": row["text"],
            "tags": sorted(row["tags"]),
            "dashboardUID": row.get("dashboardUID"),
        }
        for row in _all_annotations(grafana)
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
