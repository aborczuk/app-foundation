"""Provision the saved dashboard through the pinned local Langfuse API."""

import base64
import json
from pathlib import Path
from typing import Any
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DIRECTORY = Path(__file__).resolve().parent
DEFINITION = DIRECTORY / "dashboard.json"
DASHBOARDS = "/api/public/unstable/dashboards"
BASE_URL = "http://127.0.0.1:3000"


class _NoRedirect(HTTPRedirectHandler):
    """Keep private project credentials on the loopback endpoint."""

    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        """Reject every redirect from the pinned host."""
        return None


class LocalLangfuse:
    """Use the self-hosted project's Compose credentials for dashboard operations."""

    def __init__(self) -> None:
        """Load credentials without exporting or printing them."""
        values = dict(
            line.split("=", 1)
            for line in (DIRECTORY / ".env.local").read_text().splitlines()
            if "=" in line and not line.startswith("#")
        )
        key = values["LANGFUSE_INIT_PROJECT_PUBLIC_KEY"] + ":" + values["LANGFUSE_INIT_PROJECT_SECRET_KEY"]
        auth = base64.b64encode(key.encode()).decode()
        self.headers = {
            "Authorization": "Basic " + auth,
            "Content-Type": "application/json",
            "x-langfuse-ingestion-version": "4",
        }
        self.opener = build_opener(ProxyHandler({}), _NoRedirect())

    def request(self, path: str, *, method: str = "GET", body: dict[str, Any] | None = None) -> Any:
        """Read or write JSON against the private API with a bounded wait."""
        if not path.startswith("/api/public/"):
            raise ValueError("Expected a Langfuse public API path")
        data = json.dumps(body).encode() if body is not None else None
        req = Request(BASE_URL + path, data=data, headers=self.headers, method=method)
        with self.opener.open(req, timeout=15) as response:
            return json.load(response)

    def list_dashboards(self) -> list[dict[str, Any]]:
        """Find saved dashboards regardless of how many the project contains."""
        result = []
        page = 1
        while True:
            payload = self.request(f"{DASHBOARDS}?page={page}")
            result.extend(payload["data"])
            if page >= payload["meta"]["totalPages"]:
                return result
            page += 1

    def provision(self, definition: dict[str, Any]) -> str:
        """Create the versioned dashboard once or update it in place."""
        matches = [item for item in self.list_dashboards() if item["name"] == definition["name"]]
        if len(matches) > 1:
            raise ValueError(f"Multiple dashboards are named {definition['name']!r}")
        if not matches:
            return self.request(DASHBOARDS, method="POST", body=definition)["id"]
        saved = matches[0]
        if {key: saved[key] for key in definition} != definition:
            self.request(f"{DASHBOARDS}/{saved['id']}", method="PATCH", body=definition)
        return saved["id"]


if __name__ == "__main__":
    print(LocalLangfuse().provision(json.loads(DEFINITION.read_text())))
