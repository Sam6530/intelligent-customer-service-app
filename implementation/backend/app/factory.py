from __future__ import annotations

import importlib


from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import short_transaction
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestIdMiddleware
from app.core.time import utc_now

ROUTERS = {
    "identity": ("app.identity.router",),
    "knowledge": ("app.business.routers.knowledge", "app.business.routers.admin_knowledge"),
    "qa": ("app.business.routers.conversations",),
    "tickets": ("app.business.routers.tickets", "app.business.routers.staff_tickets"),
}


def create_app(service: str = "all") -> FastAPI:
    if service != "all" and service not in ROUTERS:
        raise ValueError(f"未知服务 {service}")
    configure_logging()
    settings = get_settings()

    app = FastAPI(
        title="智能客服或校园事务问答系统",
        description="校园公开办事指南查询、带来源引用的智能问答、历史反馈与人工工单闭环后端API",
        version="4.0.0",
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", settings.csrf_header_name, "X-Request-ID"],
            expose_headers=["X-Request-ID"],
        )

    app.add_middleware(RequestIdMiddleware)
    register_exception_handlers(app)

    @app.get("/api/health", tags=["运行健康检查"], summary="服务运行与数据库连接状态检查")
    def health_check() -> dict[str, object]:
        db_ok = False
        try:
            with short_transaction() as db:
                db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False
        result = {
            "service": "智能客服或校园事务问答系统",
            "component": service,
            "status": "ok" if db_ok else "degraded",
            "database_ready": db_ok,
            "timestamp": utc_now().isoformat(),
        }
        if service in ("qa", "all") and settings.ai_provider != "stub":
            from app.ai.model import APIModel
            try:
                APIModel()
                result["model_configured"] = True
            except ValueError:
                result["model_configured"] = False
                result["status"] = "degraded"
        return result

    for domain, modules in ROUTERS.items():
        if service in ("all", domain):
            for module in modules:
                app.include_router(importlib.import_module(module).router)
    return app
