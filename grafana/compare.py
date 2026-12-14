"""Describe how two snapshots of the dashboard differ."""

import polars

ANNOTATION_KEYS = ["time", "timeEnd", "text", "tags"]


def _paths(expected: object, actual: object, path: str) -> list[str]:
    if isinstance(expected, dict) and isinstance(actual, dict):
        found = []
        for key in sorted(expected.keys() | actual.keys()):
            if key not in expected or key not in actual:
                found.append(f"{path}.{key} only in {'expected' if key in expected else 'actual'}")
                continue
            found += _paths(expected[key], actual[key], f"{path}.{key}")
        return found
    if isinstance(expected, list) and isinstance(actual, list) and len(expected) == len(actual):
        found = []
        for index, pair in enumerate(zip(expected, actual)):
            found += _paths(*pair, f"{path}[{index}]")
        return found
    if expected == actual:
        return []
    return [f"{path}: expected {expected!r:.80} got {actual!r:.80}"]


def _count(rows: list[dict], name: str) -> polars.DataFrame:
    schema = {
        "time": polars.Int64,
        "timeEnd": polars.Int64,
        "text": polars.String,
        "tags": polars.String,
    }
    data = [{**{k: row[k] for k in ANNOTATION_KEYS}, "tags": ",".join(sorted(row["tags"]))} for row in rows]
    return polars.DataFrame(data, schema=schema).group_by(ANNOTATION_KEYS).len(name)


def annotations(expected: list[dict], actual: list[dict]) -> list[str]:
    joined = _count(expected, "expected").join(
        _count(actual, "actual"), on=ANNOTATION_KEYS, how="full", coalesce=True
    )
    changed = joined.with_columns(polars.col("expected", "actual").fill_null(0))
    changed = changed.filter(polars.col("expected") != polars.col("actual")).sort("time")
    if changed.is_empty():
        return []
    shown = [f"annotation {row}" for row in changed.head(5).iter_rows(named=True)]
    return [f"{changed.height} annotation keys differ", *shown]


def snapshots(expected: dict, actual: dict, names: list[str]) -> list[str]:
    found = []
    for name in names:
        if name == "annotations":
            found += annotations(expected[name], actual[name])
            continue
        found += _paths(expected[name], actual[name], name)[:10]
    return found
