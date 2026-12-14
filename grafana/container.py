"""Create and destroy the throwaway local Grafana container."""

import json
import os
import subprocess
import time
import urllib.error

import common

SECRET_VARIABLE = "INFINITY_API_KEY"


def destroy() -> None:
    result = subprocess.run(
        ["docker", "rm", "--force", "--volumes", common.CONTAINER],
        capture_output=True,
        check=False,
        text=True,
    )
    if result.returncode and "No such container" not in result.stderr:
        raise RuntimeError(result.stderr.strip())


def _write_datasource_provisioning() -> None:
    """JSON is valid YAML. The secret stays a $__env reference on disk."""
    sources = []
    for source in common.read_export("datasources"):
        entry = dict(source)
        fields = entry.pop("secureJsonFields")
        if len(fields) > 1:
            raise RuntimeError(f"only one secret per data source is handled: {fields}")
        entry["secureJsonData"] = {field: f"$__env{{{SECRET_VARIABLE}}}" for field in fields}
        sources.append(entry)
    common.BUILD_DIR.mkdir(exist_ok=True)
    text = json.dumps({"apiVersion": 1, "datasources": sources}, indent=2)
    (common.BUILD_DIR / "datasources.yaml").write_text(text + "\n")


def create() -> None:
    _write_datasource_provisioning()
    tag = common.read_export("grafana")["version"].split("-")[0]
    preinstall = ",".join(
        f"{plugin['id']}@{plugin['version']}"
        for plugin in common.read_export("plugins")
        if not plugin["core"]
    )
    environment = {
        "GF_AUTH_ANONYMOUS_ENABLED": "true",
        "GF_AUTH_ANONYMOUS_ORG_ROLE": "Admin",
        "GF_AUTH_DISABLE_LOGIN_FORM": "true",
        "GF_PLUGINS_PREINSTALL_SYNC": preinstall,
    }
    command = ["docker", "run", "--detach", "--name", common.CONTAINER]
    command += ["--publish", f"127.0.0.1:{common.LOCAL_PORT}:3000"]
    mount = f"{common.BUILD_DIR}:/etc/grafana/provisioning/datasources:ro"
    command += ["--volume", mount]
    for name, value in environment.items():
        command += ["--env", f"{name}={value}"]
    # Name only, so docker copies the value from our environment and not argv.
    command += ["--env", SECRET_VARIABLE, f"grafana/grafana:{tag}"]
    result = subprocess.run(
        command,
        env={**os.environ, SECRET_VARIABLE: common.infinity_api_key()},
        capture_output=True,
        check=False,
        text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip())


def wait_until_healthy(timeout_seconds: int = 180) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            common.local().get("/api/health")
            return
        except (urllib.error.URLError, ConnectionError, RuntimeError):
            time.sleep(2)
    raise RuntimeError(f"local Grafana not healthy, see: docker logs {common.CONTAINER}")
