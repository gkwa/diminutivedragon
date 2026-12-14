"""Constants, HTTP client and secret lookup shared by the grafana scripts."""

import dataclasses
import json
import os
import pathlib
import ssl
import urllib.error
import urllib.request

import boto3
import certifi

LIVE_URL = "https://taylormonacelli1.grafana.net"
LOCAL_PORT = 3300
LOCAL_URL = f"http://127.0.0.1:{LOCAL_PORT}"
DASHBOARD_UID = "tatmmtv"
CONTAINER = "diminutivedragon-grafana-test"
AWS_REGION = "us-west-2"

ROOT = pathlib.Path(__file__).resolve().parent
EXPORT_DIR = ROOT / "export"
BUILD_DIR = ROOT / ".build"


@dataclasses.dataclass(frozen=True)
class Grafana:
    base_url: str
    token: str = dataclasses.field(default="", repr=False)

    def get(self, path: str) -> object:
        return self._send(path, None)

    def post(self, path: str, payload: dict) -> object:
        return self._send(path, json.dumps(payload).encode())

    def _send(self, path: str, data: bytes | None) -> object:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers)
        context = ssl.create_default_context(cafile=certifi.where())
        try:
            with urllib.request.urlopen(request, context=context, timeout=90) as response:
                return json.loads(response.read())
        except urllib.error.HTTPError as error:
            detail = error.read()[:200].decode(errors="replace")
            raise RuntimeError(f"{self.base_url}{path} returned {error.code}: {detail}") from None


def live() -> Grafana:
    token = os.environ.get("GRAFANA_TOKEN", "")
    if token:
        return Grafana(LIVE_URL, token)
    ssm = boto3.client("ssm", region_name=AWS_REGION)
    parameter = ssm.get_parameter(Name="/diminutivedragon/grafana_token", WithDecryption=True)
    return Grafana(LIVE_URL, parameter["Parameter"]["Value"])


def local() -> Grafana:
    return Grafana(LOCAL_URL)


def infinity_api_key() -> str:
    """The x-api-key the proxy Lambda expects, read from its own configuration."""
    key = os.environ.get("INFINITY_API_KEY", "")
    if key:
        return key
    client = boto3.client("lambda", region_name=AWS_REGION)
    configuration = client.get_function_configuration(FunctionName="temp1_grafana_proxy")
    return configuration["Environment"]["Variables"]["API_KEY"]


def read_export(name: str) -> object:
    return json.loads((EXPORT_DIR / f"{name}.json").read_text())


def write_export(name: str, value: object) -> None:
    EXPORT_DIR.mkdir(exist_ok=True)
    text = json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)
    (EXPORT_DIR / f"{name}.json").write_text(text + "\n")
