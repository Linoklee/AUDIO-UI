# 创建 FastAPI 应用，连接数据库并注册两组接口。

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from src.admin import router as admin_router
from src.auth import Authenticated, Db
from src.config import Settings
from src.database import make_engine, make_session_factory
from src.models import Study
from src.participant import router as participant_router


def create_app(settings: Settings | None = None) -> FastAPI:
    # 测试可以传入独立配置，正常启动时读取环境变量。
    if settings is None:
        settings = Settings()
    engine = make_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(
        title="AUDIO-UI Backend",
        version="0.3.0",
        description=(
            "Password-protected studies with anonymous participants. "
            "Obtain a manager or participant session, then use Authorize with its access_token. "
            "Submitted ratings are final."
        ),
        lifespan=lifespan,
    )
    app.state.manager_password = settings.manager_password
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.get("/health", tags=["system"])
    def health(db: Db):
        # 查询研究表，同时检查数据库连接和表是否存在。
        try:
            db.execute(select(Study.id).limit(1))
        except SQLAlchemyError as exc:
            raise HTTPException(503, "Database is unavailable or migrations are missing") from exc
        return {"status": "ok"}

    @app.delete("/api/v1/session", status_code=204, tags=["sessions"])
    def logout(auth: Authenticated, db: Db):
        db.delete(auth)
        db.commit()

    app.include_router(admin_router)
    app.include_router(participant_router)
    return app
