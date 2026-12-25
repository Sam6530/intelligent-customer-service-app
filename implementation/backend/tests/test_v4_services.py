import os
import re
import secrets
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx

from app.factory import ROUTERS, create_app


def test_route_partition():
    default = Path(__file__).resolve().parents[2] / "frontend/nginx.conf"
    config_path = Path(os.environ.get("TEST_NGINX_CONFIG", str(default)))
    assert config_path.is_file(), "请挂载真实的 frontend/nginx.conf，并通过 TEST_NGINX_CONFIG 指定路径。"
    config = config_path.read_text(encoding="utf-8")
    rules = re.findall(r"~([\^]/api/\S+) (\w+):8000;", config)
    combined = create_app().openapi()["paths"]
    seen = set()
    for domain in ROUTERS:
        for path, methods in create_app(domain).openapi()["paths"].items():
            if path == "/api/health":
                continue
            assert path not in seen
            assert [host for pattern, host in rules if re.match(pattern, path)] == [domain]
            assert methods == combined[path]
            seen.add(path)
    assert seen == set(combined) - {"/api/health"}


def test_four_processes(clean_env_and_db, monkeypatch):
    from app.scripts.seed_synthetic_data import seed_all
    password = secrets.token_urlsafe(24)
    for role in ("ADMIN", "STAFF", "STUDENT"):
        monkeypatch.setenv(f"SEED_{role}_PASSWORD", password)
    monkeypatch.setenv("IDENTITY_COOKIE_SECURE", "0")
    seed_all()
    processes, urls = {}, {}
    with httpx.Client(trust_env=False) as client:
        try:
            for name in ROUTERS:
                with socket.socket() as sock:
                    sock.bind(("127.0.0.1", 0))
                    port = sock.getsockname()[1]
                urls[name] = f"http://127.0.0.1:{port}/api"
                processes[name] = subprocess.Popen([
                    sys.executable, "-B", "-m", "uvicorn", f"app.{name}_api:app",
                    "--host", "127.0.0.1", "--port", str(port),
                ], cwd=Path(__file__).resolve().parents[1])
            for name, process in processes.items():
                deadline = time.monotonic() + 45
                while True:
                    assert process.poll() is None and time.monotonic() < deadline
                    try:
                        result = client.get(urls[name] + "/health", timeout=1).json()
                        assert result["database_ready"] and result["component"] == name
                        break
                    except (httpx.ConnectError, httpx.TimeoutException):
                        time.sleep(.2)
            auth = urls["identity"] + "/auth"
            def headers():
                return {"X-CSRF-Token": client.get(auth + "/csrf").json()["csrf_token"]}
            assert client.post(auth + "/login", headers=headers(), json={
                "username": "staff_academic", "password": password}).status_code == 200
            assert client.get(urls["knowledge"] + "/knowledge").status_code == 200
            assert client.get(urls["knowledge"] + "/auth/me").status_code == 404
            chat = urls["qa"] + "/conversations"
            assert client.post(chat, json={"title": "选课"}).status_code == 403
            assert client.post(chat, headers=headers(), json={"title": "选课"}).status_code == 201
            processes["qa"].terminate()
            processes["qa"].wait(timeout=10)
            tickets = urls["tickets"] + "/staff/tickets?category=ACADEMIC"
            assert client.get(tickets).status_code == 200
            old = httpx.Cookies(client.cookies)
            client.post(auth + "/logout", headers=headers()).raise_for_status()
            client.cookies = old
            assert client.get(tickets).status_code == 401
        finally:
            for process in processes.values():
                if process.poll() is None:
                    process.terminate()
                process.wait(timeout=10)
