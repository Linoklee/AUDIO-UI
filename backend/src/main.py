# 创建应用，注册前端可以调用的 API，连接各模块；访问哪个url就执行哪个函数
import secrets
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from src.auth import Authenticated, CurrentParticipant, Db, Manager, issue_session
from src.config import Settings
from src.database import make_engine, make_session_factory
from src.models import (
    Curve,
    EvaluationTask,
    ImputationMethod,
    Participant,
    Study,
    Submission,
)
from src.schemas import (
    CurvePage,
    CurveRead,
    FeedbackPage,
    JoinStudy,
    MethodDefinition,
    MethodPackage,
    ParticipantTaskRead,
    PasswordInput,
    ProgressRead,
    SessionRead,
    StudyConfig,
    StudyCreate,
    StudyRead,
    StudyStatistics,
    SubmissionBatch,
    SubmissionRead,
    SubmissionWrite,
    TaskRead,
)
from src.services import import_method_package
from src.studies import (
    create_study,
    get_study,
    join_study,
    participant_tasks,
    progress,
    recover_session,
    study_statistics,
    submit,
    submit_batch,
    task_view,
    update_study,
)


def create_app(settings: Settings | None = None) -> FastAPI:
    # 创建应用，注册前端可以调用的 API
    settings = settings or Settings()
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
    app.state.engine = engine
    app.state.session_factory = make_session_factory(engine)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.get("/health", tags=["system"])
    def health(db: Db):
        try:
            db.execute(select(Study.id).limit(1))
        except SQLAlchemyError as exc:
            raise HTTPException(503, "Database is unavailable or migrations are missing") from exc
        return {"status": "ok"}

    @app.post("/api/v1/admin/session", response_model=SessionRead, tags=["manager access"])
    def manager_login(data: PasswordInput, db: Db, response: Response):
        if not settings.manager_password or not settings.manager_password.get_secret_value():
            raise HTTPException(503, "Manager password has not been configured")
        if not secrets.compare_digest(
            data.password.get_secret_value().encode(),
            settings.manager_password.get_secret_value().encode(),
        ):
            raise HTTPException(401, "Incorrect manager password")
        token = issue_session(db, "manager")
        db.commit()
        response.headers["Cache-Control"] = "no-store"
        return token

    @app.delete("/api/v1/session", status_code=204, tags=["sessions"])
    def logout(auth: Authenticated, db: Db):
        db.delete(auth)
        db.commit()

    @app.get(
        "/api/v1/admin/methods", response_model=list[MethodDefinition], tags=["manager methods"]
    )
    def methods(_manager: Manager, db: Db):
        return db.scalars(select(ImputationMethod).order_by(ImputationMethod.key)).all()

    @app.post("/api/v1/admin/methods/import", tags=["manager methods"])
    def import_method(data: MethodPackage, _manager: Manager, db: Db):
        try:
            inserted, skipped = import_method_package(db, data)
            db.commit()
        except (ValueError, IntegrityError) as exc:
            db.rollback()
            raise HTTPException(
                409, "Import conflicts with existing curves; no changes saved"
            ) from exc
        return {"method": data.method.key, "imported": inserted, "skipped": skipped}

    @app.get("/api/v1/curves", response_model=CurvePage, tags=["manager curves"])
    def list_curves(
        _manager: Manager,
        db: Db,
        method: str | None = None,
        sample_key: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        stmt = select(Curve)
        if method is not None:
            stmt = stmt.where(Curve.method == method)
        if sample_key is not None:
            stmt = stmt.where(Curve.sample_key == sample_key)
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        items = db.scalars(stmt.order_by(Curve.id).offset(offset).limit(limit)).all()
        return {"total": total, "items": items}

    @app.get("/api/v1/curves/{curve_id}", response_model=CurveRead, tags=["manager curves"])
    def get_curve(curve_id: int, _manager: Manager, db: Db):
        curve = db.get(Curve, curve_id)
        if curve is None:
            raise HTTPException(404, "Curve not found")
        return curve

    @app.get("/api/v1/admin/studies", response_model=list[StudyRead], tags=["manager studies"])
    def studies(_manager: Manager, db: Db):
        return db.scalars(select(Study).order_by(Study.id)).all()

    @app.post(
        "/api/v1/admin/studies", response_model=StudyRead, status_code=201, tags=["manager studies"]
    )
    def add_study(data: StudyCreate, _manager: Manager, db: Db):
        return create_study(db, data)

    @app.get("/api/v1/admin/studies/{study_id}", response_model=StudyRead, tags=["manager studies"])
    def study_detail(study_id: int, _manager: Manager, db: Db):
        return get_study(db, study_id)

    @app.put("/api/v1/admin/studies/{study_id}", response_model=StudyRead, tags=["manager studies"])
    def change_study(study_id: int, data: StudyConfig, _manager: Manager, db: Db):
        return update_study(db, study_id, data)

    @app.post(
        "/api/v1/admin/studies/{study_id}/participants/{uid}/session",
        response_model=SessionRead,
        tags=["manager access"],
    )
    def restore_participant_session(
        study_id: int, uid: str, _manager: Manager, db: Db, response: Response
    ):
        token = recover_session(db, study_id, uid)
        response.headers["Cache-Control"] = "no-store"
        return token

    @app.get(
        "/api/v1/admin/studies/{study_id}/statistics",
        response_model=StudyStatistics,
        tags=["manager results"],
    )
    def statistics(study_id: int, _manager: Manager, db: Db, uid: str | None = None):
        return study_statistics(db, get_study(db, study_id), uid)

    @app.get(
        "/api/v1/admin/studies/{study_id}/feedback",
        response_model=FeedbackPage,
        tags=["manager results"],
    )
    def feedback(
        study_id: int,
        _manager: Manager,
        db: Db,
        uid: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        get_study(db, study_id)
        stmt = (
            select(
                Participant.uid,
                EvaluationTask.id.label("task_id"),
                Curve.external_id,
                Curve.method,
                Submission.score,
                Submission.comment,
                Submission.submitted_at,
            )
            .select_from(Submission)
            .join(EvaluationTask)
            .join(Participant)
            .join(Curve)
            .where(Participant.study_id == study_id)
        )
        if uid is not None:
            stmt = stmt.where(Participant.uid == uid)
        total = db.scalar(select(func.count()).select_from(stmt.subquery()))
        items = (
            db.execute(stmt.order_by(Submission.id).offset(offset).limit(limit)).mappings().all()
        )
        return {"total": total, "items": [dict(item) for item in items]}

    @app.post(
        "/api/v1/studies/{study_id}/join",
        response_model=SessionRead,
        status_code=201,
        tags=["participant access"],
    )
    def join(study_id: int, data: JoinStudy, db: Db, response: Response):
        token = join_study(db, study_id, data)
        response.headers["Cache-Control"] = "no-store"
        return token

    @app.get(
        "/api/v1/participant/progress", response_model=ProgressRead, tags=["participant evaluation"]
    )
    def participant_progress(participant: CurrentParticipant, db: Db):
        return progress(db, participant)

    @app.get(
        "/api/v1/participant/next", response_model=TaskRead | None, tags=["participant evaluation"]
    )
    def participant_next(participant: CurrentParticipant, db: Db):
        return task_view(db, participant)

    @app.get(
        "/api/v1/participant/tasks",
        response_model=list[ParticipantTaskRead],
        tags=["participant evaluation"],
    )
    def list_participant_tasks(participant: CurrentParticipant, db: Db):
        return participant_tasks(db, participant)

    @app.post(
        "/api/v1/participant/ratings/batch",
        response_model=list[SubmissionRead],
        status_code=201,
        tags=["participant evaluation"],
    )
    def participant_rating_batch(data: SubmissionBatch, participant: CurrentParticipant, db: Db):
        return submit_batch(db, participant, data.ratings)

    @app.post(
        "/api/v1/participant/ratings",
        response_model=SubmissionRead,
        status_code=201,
        tags=["participant evaluation"],
    )
    def participant_rating(data: SubmissionWrite, participant: CurrentParticipant, db: Db):
        return submit(db, participant, data)

    return app
