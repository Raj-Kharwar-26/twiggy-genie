"""Run from backend/ against the local development API with the same database."""
import json
import secrets
import shutil
import subprocess
from uuid import uuid4

import httpx
from sqlalchemy import delete

from app.db import engine
from app.models import User

base = "http://127.0.0.1:8000"


def inspector(token, *args):
    command = [shutil.which("npx.cmd") or "npx", "--offline", "@modelcontextprotocol/inspector",
               "--cli", base + "/mcp", "--transport", "http", "--header",
               "Authorization: Bearer " + token, "--method", *args]
    run = subprocess.run(command, capture_output=True, encoding="utf-8")
    try:
        return json.loads(run.stdout)
    except ValueError:
        raise RuntimeError((run.stderr + run.stdout).replace(token, "[redacted]")[:400]) from None


def main():
    tokens, emails = [], []
    try:
        with httpx.Client(base_url=base, trust_env=False) as client:
            for _ in range(2):
                email = f"mcp-{uuid4().hex}@example.com"
                response = client.post("/api/auth/signup", json=dict(
                    email=email, password=secrets.token_urlsafe(24),
                    profile=dict(display_name="MCP Check", address="Sample", latitude=12.97,
                                 longitude=77.59, city="Bengaluru", diet="veg", budget=500,
                                 allergens=["peanut"])))
                response.raise_for_status()
                emails.append(email)
                tokens.append(response.json()["token"])
            subprocess.run(["node", "tests/mcp_client.mjs"], input=json.dumps(tokens),
                           text=True, check=True)
            assert len(inspector(tokens[0], "tools/list")["tools"]) == 8
            call = ("tools/call", "--tool-name", "view_cart")
            added = inspector(tokens[0], "tools/call", "--tool-name", "add_to_cart",
                              "--tool-arg", "dish_id=D0001")["structuredContent"]
            assert added["total_paise"] == 34300
            assert inspector(tokens[0], *call)["structuredContent"] == added
            assert inspector(tokens[1], *call)["structuredContent"]["items"] == []
            assert inspector(tokens[1], *call, "--tool-arg", "user_id=other")["isError"]
            print("Inspector passed discovery, valid and invalid calls, reconnect and isolation")
    finally:
        with engine.begin() as db:
            db.execute(delete(User).where(User.email.in_(emails)))


if __name__ == "__main__":
    main()
