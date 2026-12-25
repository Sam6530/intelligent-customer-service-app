import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.database import short_transaction
from app.factory import create_app
from app.models.identity import User, UserRole
from app.models.knowledge import KnowledgeDocument
from app.scripts import nbu_kb


def test_create_admin_without_terminal(clean_env_and_db):
    command = [sys.executable, "-m", "app.scripts.create_admin", "--username", "course_admin"]
    cwd = Path(__file__).resolve().parents[1]
    for password, expected in (("LocalTest123!\r", False), ("LocalTest123!", True)):
        result = subprocess.run(command, cwd=cwd, env=dict(os.environ, ICS_ADMIN_PASSWORD=password),
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=15)
        assert (result.returncode == 0) is expected
    with short_transaction() as db:
        user = db.scalar(select(User).where(User.username == "course_admin"))
        assert user is not None
        assert db.scalar(select(UserRole.role_code).where(UserRole.user_id == user.id)) == "admin"


def test_qa_configuration(monkeypatch, clean_env_and_db):
    from app.core.config import get_settings
    monkeypatch.setenv("AI_PROVIDER", "real")
    monkeypatch.delenv("AI_API_KEY", raising=False)
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    get_settings.cache_clear()
    with TestClient(create_app("qa")) as client:
        result = client.get("/api/health").json()
        assert result["database_ready"] and not result["model_configured"]
        assert result["status"] == "degraded"
        monkeypatch.setenv("DEEPSEEK_API_KEY", "local-placeholder")
        result = client.get("/api/health").json()
        assert result["model_configured"] and result["status"] == "ok"
        assert "local-placeholder" not in str(result)


def test_seed_preserves_conflicts_and_adds_new(monkeypatch, clean_env_and_db, capsys):
    import json
    scopes = json.loads((nbu_kb.ROOT / "visibility.json").read_text(encoding="utf8"))
    rows = [dict(id=k, chunk_id=f"chunk_{i}", text="原文", title="指南",
                 source="学校", url="https://example.org/", category="ACADEMIC")
            for i, k in enumerate([*scopes, "NBU-NEW"])]
    monkeypatch.setattr(nbu_kb, "active_index", lambda: SimpleNamespace(rows=rows[:-1]))
    nbu_kb.install()
    rows[0]["text"] = "新版"
    monkeypatch.setattr(nbu_kb, "active_index", lambda: SimpleNamespace(rows=rows))
    nbu_kb.install()
    assert rows[0]["id"] in capsys.readouterr().out
    with short_transaction() as db:
        assert db.get(KnowledgeDocument, rows[0]["id"]).content == "原文"
        assert db.get(KnowledgeDocument, "NBU-NEW") is not None
