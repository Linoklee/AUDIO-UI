# 管理员登录、曲线查询、研究管理和结果查询。

import secrets

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import func, select

from src.auth import Db, Manager, issue_session
from src.models import Curve, ImputationMethod, Study
from src.results import get_feedback, study_statistics
from src.schemas import (
    CurvePage,
    FeedbackPage,
    MethodDefinition,
    PasswordInput,
    SessionRead,
    StudyCreate,
    StudyRead,
    StudyStatistics,
)
from src.studies import create_study, get_study

router = APIRouter(prefix="/api/v1")


# 登录成功后，其他管理接口通过 _manager 参数检查管理员权限。
@router.post("/admin/session", response_model=SessionRead, tags=["manager access"])
def manager_login(data: PasswordInput, db: Db, request: Request, response: Response):
    manager_password = request.app.state.manager_password
    if not manager_password:
        raise HTTPException(503, "Manager password has not been configured")
    if not secrets.compare_digest(
        data.password.get_secret_value().encode(),
        manager_password.get_secret_value().encode(),
    ):
        raise HTTPException(401, "Incorrect manager password")
    token = issue_session(db, "manager")
    db.commit()
    response.headers["Cache-Control"] = "no-store"  # 禁止缓存登录响应
    return token


@router.get("/admin/methods", response_model=list[MethodDefinition], tags=["manager methods"])
def methods(_manager: Manager, db: Db):
    return db.scalars(select(ImputationMethod).order_by(ImputationMethod.key)).all()


@router.get("/curves", response_model=CurvePage, tags=["manager curves"])
def list_curves(
    _manager: Manager,
    db: Db,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    total = db.scalar(select(func.count(Curve.id)))
    items = db.scalars(select(Curve).order_by(Curve.id).offset(offset).limit(limit)).all()
    return {"total": total, "items": items}


@router.get("/admin/studies", response_model=list[StudyRead], tags=["manager studies"])
def studies(_manager: Manager, db: Db):
    return db.scalars(select(Study).order_by(Study.id)).all()


@router.post("/admin/studies", response_model=StudyRead, status_code=201, tags=["manager studies"])
def add_study(data: StudyCreate, _manager: Manager, db: Db):
    return create_study(db, data)


@router.get(
    "/admin/studies/{study_id}/statistics",
    response_model=StudyStatistics,
    tags=["manager results"],
)
def statistics(study_id: int, _manager: Manager, db: Db):
    study = get_study(db, study_id)
    return study_statistics(db, study)


@router.get(
    "/admin/studies/{study_id}/feedback",
    response_model=FeedbackPage,
    tags=["manager results"],
)
def feedback(
    study_id: int,
    _manager: Manager,
    db: Db,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return get_feedback(db, study_id, limit, offset)
