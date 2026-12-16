# 创建研究，选取曲线，并为加入的参与者分配任务。

from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.auth import issue_session, password_hash, verify_password
from src.models import Curve, EvaluationTask, Participant, Study
from src.schemas import JoinStudy, StudyConfig, StudyCreate


def get_study(db: Session, study_id: int, lock: bool = False) -> Study:
    query = select(Study).where(Study.id == study_id)
    if lock:
        query = query.with_for_update()
    study = db.scalar(query)
    if study is None:
        raise HTTPException(404, "Study not found")
    return study


def select_curves(db: Session, data: StudyConfig) -> list[int]:
    # 每轮从各个方法中各取一条曲线，直到达到研究要求的总数。
    curves_by_method = []
    max_rounds = 0
    for method in data.methods:
        curve_ids = db.scalars(
            select(Curve.id)
            .where(Curve.method == method)
            .order_by(Curve.sample_key, Curve.id)
            .limit(data.curve_count)
        ).all()
        if not curve_ids:
            raise HTTPException(422, "Selected method has no curves")
        curves_by_method.append(curve_ids)
        max_rounds = max(max_rounds, len(curve_ids))

    # 第一轮取每组的第 0 条，第二轮取第 1 条。某组取完后跳过它。
    selected_ids = []
    for index in range(max_rounds):
        for curve_ids in curves_by_method:
            if index >= len(curve_ids):
                continue
            selected_ids.append(curve_ids[index])
            if len(selected_ids) == data.curve_count:
                return selected_ids
    raise HTTPException(422, "Not enough curves for the requested count")


def create_study(db: Session, data: StudyCreate) -> Study:
    # 把管理者填写的配置保存为一项研究。
    study = Study(
        title=data.title,
        curve_count=data.curve_count,
        methods=data.methods,
        rating_scale=[option.model_dump() for option in data.rating_scale],
        password_hash=password_hash(data.password.get_secret_value()),
        curve_ids=select_curves(db, data),
    )
    db.add(study)
    db.commit()
    return study


def join_study(db: Session, study_id: int, data: JoinStudy):
    # 验证密码和 UID，再保存参与者及其任务列表。
    # 锁住研究记录，避免同一 UID 并发加入时重复分配任务。
    study = get_study(db, study_id, lock=True)
    if not verify_password(data.password.get_secret_value(), study.password_hash):
        raise HTTPException(401, "Incorrect study password")
    existing = db.scalar(
        select(Participant).where(Participant.study_id == study_id, Participant.uid == data.uid)
    )
    if existing is not None:
        raise HTTPException(409, "UID already joined; resume with the original session token")

    if study.started_at is None:
        study.started_at = datetime.now(UTC)
    participant = Participant(study_id=study.id, uid=data.uid)
    db.add(participant)
    db.flush()  # 取得数据库生成的参与者编号，下面保存任务时要使用。
    for position, curve_id in enumerate(study.curve_ids, start=1):
        db.add(EvaluationTask(participant_id=participant.id, curve_id=curve_id, position=position))
    token = issue_session(db, "participant", participant)
    db.commit()
    return token
