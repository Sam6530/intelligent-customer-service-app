from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta
import os
from pathlib import Path
import secrets
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.ai.stub import ContractStubAIService, set_ai_service_override
from app.core.config import get_settings
from app.core.database import get_engine, reset_db_engine, short_transaction
from app.core.ids import new_opaque_id
from app.core.time import utc_now
from app.identity.deps import hash_session_token, set_identity_provider
from app.main import create_app
from app.models import Base
from app.models.identity import StaffTicketScope, User, UserRole, UserSession


@pytest.fixture(scope="session")
def require_mysql_url() -> Generator[str, None, None]:
    raw = os.environ.get("TEST_MYSQL_URL", "").strip()
    if not raw:
        pytest.fail("请设置独立测试实例 TEST_MYSQL_URL，禁止使用业务库。")
    url = make_url(raw)
    if url.drivername != "mysql+pymysql" or url.database or url.query:
        pytest.fail("TEST_MYSQL_URL 须使用 mysql+pymysql，且不能指定库名或查询参数。")
    schema = "ics_test_" + secrets.token_hex(12)
    server = create_engine(url)
    try:
        with server.begin() as conn:
            conn.exec_driver_sql(f"CREATE DATABASE {schema} CHARACTER SET utf8mb4")
        try:
            target = url.set(database=schema).render_as_string(hide_password=False)
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                           cwd=Path(__file__).resolve().parents[1], check=True,
                           env=dict(os.environ, DATABASE_URL=target))
            yield target
        finally:
            reset_db_engine()
            with server.begin() as conn:
                conn.exec_driver_sql(f"DROP DATABASE {schema}")
    finally:
        server.dispose()


@pytest.fixture()
def clean_env_and_db(
    require_mysql_url: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[ContractStubAIService, None, None]:
    upload_dir = tmp_path / "controlled_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DATABASE_URL", require_mysql_url)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_BYTES", str(2 * 1024 * 1024))  # 2 MB for fast limit test
    monkeypatch.setenv("AI_PROVIDER", "stub")
    monkeypatch.setenv("ALLOW_AI_STUB", "true")
    monkeypatch.setenv("ENFORCE_CSRF", "true")

    get_settings.cache_clear()
    reset_db_engine()
    set_identity_provider(None)

    stub_ai = ContractStubAIService(auto_process_index_tasks=False)
    set_ai_service_override(stub_ai)

    engine = get_engine()
    # 保证表已由 Alembic 迁移创建，仅清空各业务表行数据以隔离用例
    with engine.begin() as conn:
        expected = make_url(require_mysql_url).database
        if not expected.startswith("ics_test_") or conn.scalar(text("SELECT DATABASE()")) != expected:
            pytest.fail("当前连接未指向本次创建的临时测试库。")
        conn.execute(text("SET FOREIGN_KEY_CHECKS = 0"))
        try:
            for table in reversed(Base.metadata.sorted_tables):
                conn.execute(text(f"TRUNCATE TABLE `{table.name}`"))
        finally:
            conn.execute(text("SET FOREIGN_KEY_CHECKS = 1"))

    yield stub_ai

    set_ai_service_override(None)
    set_identity_provider(None)
    reset_db_engine()
    get_settings.cache_clear()


@pytest.fixture()
def app_instance(clean_env_and_db: ContractStubAIService):
    return create_app()


def create_seeded_session_client(
    app,
    *,
    username: str,
    display_name: str,
    roles: list[str],
    staff_scopes: list[str] | None = None,
    expires_delta_seconds: int = 3600,
    revoked: bool = False,
    is_active: bool = True,
) -> tuple[TestClient, str, str]:
    """在统一身份会话表中创建合成测试会话，返回 (TestClient, user_id, csrf_token)。"""
    raw_session_token = f"tok_{secrets.token_urlsafe(24)}"
    csrf_token = f"csrf_{secrets.token_urlsafe(24)}"
    now = utc_now()

    with short_transaction() as db:
        user = User(
            id=new_opaque_id("usr"),
            username=username,
            display_name=display_name,
            password_hash="scrypt$synthetic_test_only",
            is_active=is_active,
        )
        db.add(user)
        db.flush()

        for role_code in roles:
            db.add(UserRole(user_id=user.id, role_code=role_code))
        for scope_code in staff_scopes or []:
            db.add(StaffTicketScope(user_id=user.id, scope_code=scope_code))

        session_row = UserSession(
            id=new_opaque_id("ses"),
            session_token_hash=hash_session_token(raw_session_token),
            csrf_token=csrf_token,
            user_id=user.id,
            expires_at=now + timedelta(seconds=expires_delta_seconds),
            revoked_at=now if revoked else None,
        )
        db.add(session_row)
        user_id = user.id

    client = TestClient(app)
    client.cookies.set(get_settings().session_cookie_name, raw_session_token)
    return client, user_id, csrf_token
