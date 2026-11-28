"""Create/verify the Atlas service on Render via API and wait for a live deploy.

    $env:RENDER_API_KEY = "<key>"; .venv\\Scripts\\python.exe scripts\\deploy_render.py

Idempotent: if a service named atlas-erp-crm-mcp already exists, it just
reports its URL and latest deploy. Config mirrors render.yaml.
Set TRIGGER_DEPLOY=1 to also trigger a fresh deploy (needed because
public-repo services get no auto-deploys from pushes).
"""

from __future__ import annotations

import json
import os
import time
import urllib.request

API = "https://api.render.com/v1"
SERVICE_NAME = "atlas-erp-crm-mcp"
REPO = "https://github.com/Kay131103/atlas-erp-crm"
BRANCH = "main"


def api(key: str, method: str, path: str, body: dict | None = None):
    req = urllib.request.Request(
        f"{API}{path}",
        data=json.dumps(body).encode() if body else None,
        method=method,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")
        raise SystemExit(f"HTTP {e.code} on {method} {path}: {detail}")


def main() -> None:
    key = os.environ.get("RENDER_API_KEY")
    if not key:
        raise SystemExit("Set RENDER_API_KEY first.")

    owners = api(key, "GET", "/owners")  # paginated list of dicts
    owner_id = owners[0]["owner"]["id"] if isinstance(owners[0], dict) and "owner" in owners[0] else owners[0]["id"]
    print(f"owner: {owner_id}")

    services = api(key, "GET", "/services")
    existing = next((s["service"] for s in services if isinstance(s, dict) and "service" in s
                     and s["service"]["name"] == SERVICE_NAME), None)

    if existing:
        service = existing
        print(f"service exists: {service['id']}")
    else:
        body = {
            "type": "web_service",
            "name": SERVICE_NAME,
            "ownerId": owner_id,
            "repo": REPO,
            "branch": BRANCH,
            "autoDeploy": "yes",
            "envVars": [{"key": "PYTHON_VERSION", "value": "3.12.0"}],
            "serviceDetails": {
                "runtime": "python",
                "plan": "free",
                "healthCheckPath": "/health",
                "envSpecificDetails": {
                    "buildCommand": "pip install -r requirements.txt",
                    "startCommand": "python server_http.py",
                },
            },
        }
        service = api(key, "POST", "/services", body)
        if "id" not in service and "service" in service:
            service = service["service"]  # new API wraps in {"service": ...}
        print(f"created service: {service['id']}")

    details = service.get("serviceDetails", service)
    url = details.get("url") or service.get("url")
    print(f"url: {url}")

    # Wait for the latest deploy to go live (first create auto-deploys).
    if os.environ.get("TRIGGER_DEPLOY"):
        deploys = api(key, "POST", f"/services/{service['id']}/deploys", {"clearCache": "do_not_clear"})
        deploy = deploys["deploy"] if "deploy" in deploys else deploys
        print(f"triggered deploy: {deploy['id']}")
    for _ in range(60):
        deploys = api(key, "GET", f"/services/{service['id']}/deploys")
        deploy = deploys[0]["deploy"] if deploys and isinstance(deploys[0], dict) and "deploy" in deploys[0] else None
        if deploy:
            status = deploy["status"]
            print(f"deploy {deploy['id']}: {status}")
            if status == "live":
                print(f"LIVE: {url}")
                return
            if status == "build_failed":
                raise SystemExit(f"build failed: {deploy.get('trigger', {}).get('commitMessage', '')}")
        time.sleep(15)
    raise SystemExit("deploy did not go live within 15 minutes")


if __name__ == "__main__":
    main()
