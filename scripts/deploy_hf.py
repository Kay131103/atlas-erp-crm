"""Deploy Atlas to a Hugging Face Space (Docker SDK).

    $env:HF_TOKEN = "<hf write token>"; .venv\\Scripts\\python.exe scripts\\deploy_hf.py

Creates {user}/atlas-erp-crm as a public Docker Space and uploads only the
files the container needs (never the token, .venv, or docs).
"""

from __future__ import annotations

import os

from huggingface_hub import HfApi

ALLOWED = [
    "guardrails.py",
    "server_http.py",
    "requirements.txt",
    "mock_erp/*",
    "mcp_server/*",
]


def main() -> None:
    token = os.environ.get("HF_TOKEN")
    if not token:
        sys_exit("Set HF_TOKEN first.")

    api = HfApi(token=token)
    user = api.whoami()["name"]
    repo_id = f"{user}/atlas-erp-crm"

    url = api.create_repo(
        repo_id,
        repo_type="space",
        space_sdk="docker",
        private=False,
        exist_ok=True,
    )
    print(f"Space: {url}")

    api.upload_folder(
        folder_path=".",
        repo_id=repo_id,
        repo_type="space",
        allow_patterns=ALLOWED,
        commit_message="Deploy Atlas MCP server",
    )
    api.upload_file(
        path_or_fileobj="hf-space/space_readme.md",
        path_in_repo="README.md",
        repo_id=repo_id,
        repo_type="space",
        commit_message="Set Space metadata (docker, app_port 7860)",
    )
    print(f"Deployed. Build takes 2-5 min: https://huggingface.co/spaces/{repo_id}")


def sys_exit(message: str) -> None:
    raise SystemExit(message)


if __name__ == "__main__":
    main()
