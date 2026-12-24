"""通过真实路由验证 B、C、D 的协作，只使用测试临时目录。"""
import secrets

from fastapi.testclient import TestClient

from app.core.database import get_engine, get_session_factory, reset_engine
from app.main import create_app
from app.models.base import Base
from app.scripts.seed_synthetic_data import seed_synthetic_data


def test_student_flow(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + (tmp_path / "flow.db").as_posix())
    reset_engine()
    password = secrets.token_urlsafe(20)
    try:
        Base.metadata.create_all(get_engine())
        for _ in range(2):
            with get_session_factory()() as db:
                seed_synthetic_data(db, seed_password=password)
        with TestClient(create_app()) as client:
            assert client.get("/api/health").json()["database_ready"]
            login = {"username": "student_alice", "password": password}
            headers = {"X-CSRF-Token": client.get("/api/auth/csrf").json()["csrf_token"]}
            assert client.post("/api/auth/login", json=login, headers=headers).status_code == 200
            headers["X-CSRF-Token"] = client.get("/api/auth/csrf").json()["csrf_token"]
            created = client.post("/api/conversations", json={}, headers=headers)
            assert created.status_code == 201
            path = "/api/conversations/" + created.json()["id"]
            payload = dict(request_id="r1", question="校园卡在哪里补办？")
            first = client.post(path + "/messages", json=payload, headers=headers).json()
            assert first["status"] == "ANSWERED"
            assert first["citations"][0]["chunk_id"] == "card_1"
            assert first["answer"] == first["citations"][0]["excerpt"]
            assert client.post(path + "/messages", json=payload, headers=headers).json() == first
            other = dict(request_id="r2", question="图书馆几点关门？")
            second = client.post(path + "/messages", json=other, headers=headers).json()
            assert second["status"] == "NO_EVIDENCE" and second["citations"] == []
            assert client.get(path).json()["turns"] == [first, second]
            assert client.post("/api/auth/logout", json={}, headers=headers).status_code == 200
            assert client.get(path).status_code == 401
    finally:
        reset_engine()
