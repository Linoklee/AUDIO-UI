# 创建研究、分配任务、提交评分、计算统计
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from src.auth import issue_session, password_hash, verify_password
from src.models import AccessSession, Curve, EvaluationTask, Participant, Study, Submission
from src.schemas import (
    JoinStudy,
    MethodStatistics,
    ParticipantStatistics,
    ParticipantTaskRead,
    ProgressRead,
    StudyConfig,
    StudyCreate,
    StudyStatistics,
    SubmissionWrite,
    TaskRead,
)


def get_study(db: Session, study_id: int, lock: bool = False) -> Study:
    query = select(Study).where(Study.id == study_id)
    if lock:
        query = query.with_for_update()
    study = db.scalar(query)
    if study is None:
        raise HTTPException(404, "Study not found")
    return study


def select_curves(db: Session, data: StudyConfig) -> list[int]:

    pools = []
    for method in data.methods:
        curves = list(
            db.scalars(
                select(Curve.id).where(Curve.method == method).order_by(Curve.sample_key, Curve.id)
            )
        )
        if not curves:
            raise HTTPException(422, "Selected method has no curves")
        pools.append(curves)

    if data.curve_count > sum(len(pool) for pool in pools):
        raise HTTPException(422, "Not enough curves for the requested count")

    result = []
    while len(result) < data.curve_count:
        for pool in pools:
            if pool:
                result.append(pool.pop(0))
            if len(result) == data.curve_count:
                break
    return result


def create_study(db: Session, data: StudyCreate) -> Study:
    """把管理者填写的配置保存为一项研究。"""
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


def update_study(db: Session, study_id: int, data: StudyConfig) -> Study:
    """有人加入后不再修改配置，避免同一研究使用不同规则。"""
    study = get_study(db, study_id, lock=True)
    if study.started_at is not None:
        raise HTTPException(
            409, "Study has started; create a new study to change its configuration"
        )
    study.curve_ids = select_curves(db, data)
    study.title = data.title
    study.curve_count = data.curve_count
    study.methods = data.methods
    study.rating_scale = [option.model_dump() for option in data.rating_scale]
    db.commit()
    return study


def join_study(db: Session, study_id: int, data: JoinStudy):
    """验证密码和 UID，再保存参与者及其任务列表。"""
    # 加入和修改配置锁住同一项研究，避免两者同时改变任务列表。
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


def recover_session(db: Session, study_id: int, uid: str):
    """管理员核对参与者身份后重新发令牌，旧令牌同时失效。"""
    participant = db.scalar(
        select(Participant)
        .where(Participant.study_id == study_id, Participant.uid == uid)
        .with_for_update()
    )
    if participant is None:
        raise HTTPException(404, "Participant not found in this study")

    db.execute(delete(AccessSession).where(AccessSession.participant_id == participant.id))
    token = issue_session(db, "participant", participant)
    db.commit()
    return token


def next_task(db: Session, participant_id: int) -> EvaluationTask | None:
    """按顺序找出第一条还没有评分的任务。"""
    return db.scalar(
        select(EvaluationTask)
        .outerjoin(Submission, Submission.task_id == EvaluationTask.id)
        .where(EvaluationTask.participant_id == participant_id, Submission.id.is_(None))
        .order_by(EvaluationTask.position)
        .limit(1)
    )


def progress(db: Session, participant: Participant) -> ProgressRead:
    study = db.get(Study, participant.study_id)
    completed = db.scalar(
        select(func.count(Submission.id))
        .join(EvaluationTask)
        .where(EvaluationTask.participant_id == participant.id)
    )
    return ProgressRead(
        study_id=study.id,
        title=study.title,
        uid=participant.uid,
        total=study.curve_count,
        completed=completed,
        finished=completed == study.curve_count,
        rating_scale=study.rating_scale,
    )


def task_view(db: Session, participant: Participant) -> TaskRead | None:
    study = db.get(Study, participant.study_id)
    task = next_task(db, participant.id)
    if task is None:
        return None
    curve = db.get(Curve, task.curve_id)
    return TaskRead(
        task_id=task.id,
        position=task.position,
        total=study.curve_count,
        points=curve.points,
        rating_scale=study.rating_scale,
    )


def participant_tasks(db: Session, participant: Participant) -> list[ParticipantTaskRead]:
    """返回自己的全部任务，供前端切图；不返回方法名或插补标记。"""
    study = db.get(Study, participant.study_id)
    rows = db.execute(
        select(EvaluationTask, Curve, Submission)
        .join(Curve, Curve.id == EvaluationTask.curve_id)
        .outerjoin(Submission, Submission.task_id == EvaluationTask.id)
        .where(EvaluationTask.participant_id == participant.id)
        .order_by(EvaluationTask.position)
    ).all()
    result = []
    for task, curve, submission in rows:
        result.append(
            ParticipantTaskRead(
                task_id=task.id,
                position=task.position,
                total=study.curve_count,
                points=curve.points,
                rating_scale=study.rating_scale,
                score=submission.score if submission else None,
                comment=submission.comment if submission else None,
                submitted_at=submission.submitted_at if submission else None,
            )
        )
    return result


def submit(db: Session, participant: Participant, data: SubmissionWrite) -> Submission:
    """只允许提交自己的当前任务，且分值必须在研究尺度中。"""
    # 同一个人的单条和批量提交依次执行，避免同时保存相同任务。
    db.scalar(select(Participant).where(Participant.id == participant.id).with_for_update())
    study = db.get(Study, participant.study_id)
    task = db.get(EvaluationTask, data.task_id)
    if task is None or task.participant_id != participant.id:
        raise HTTPException(404, "Task not found")
    current = next_task(db, participant.id)
    if current is None or current.id != task.id:
        raise HTTPException(
            409, "Only the current unrated task can be submitted; ratings are final"
        )
    if data.score not in {option["score"] for option in study.rating_scale}:
        raise HTTPException(422, "Score is not part of this study's rating scale")
    submission = Submission(task_id=data.task_id, score=data.score, comment=data.comment)
    db.add(submission)
    db.commit()
    return submission


def submit_batch(
    db: Session, participant: Participant, ratings: list[SubmissionWrite]
) -> list[Submission]:
    """允许任意顺序、只提交已评分的曲线；整批通过校验后一起保存。"""
    db.scalar(select(Participant).where(Participant.id == participant.id).with_for_update())
    study = db.get(Study, participant.study_id)
    allowed_scores = {option["score"] for option in study.rating_scale}

    result = []
    for rating in ratings:
        task = db.get(EvaluationTask, rating.task_id)
        if task is None or task.participant_id != participant.id:
            raise HTTPException(404, "Task not found")
        if rating.score not in allowed_scores:
            raise HTTPException(422, "Score is not part of this study's rating scale")
        existing = db.scalar(select(Submission).where(Submission.task_id == rating.task_id))
        if existing is not None:
            if existing.score != rating.score or existing.comment != rating.comment:
                raise HTTPException(409, "Submitted ratings are final; no changes saved")
            # 网络重试相同内容时返回原结果，不重复写入。
            result.append(existing)
        else:
            result.append(
                Submission(task_id=rating.task_id, score=rating.score, comment=rating.comment)
            )

    db.add_all(result)
    db.commit()
    return result


def study_statistics(db: Session, study: Study, uid: str | None = None) -> StudyStatistics:
    participants = list(
        db.scalars(
            select(Participant).where(Participant.study_id == study.id).order_by(Participant.uid)
        )
    )
    if uid is not None:
        participants = [participant for participant in participants if participant.uid == uid]
        if not participants:
            raise HTTPException(404, "Participant not found in this study")
    participant_ids = [participant.id for participant in participants]
    scores = [option["score"] for option in study.rating_scale]
    # 一行对应一条评分，使用字段名读取，避免 row[0]、row[1] 难以辨认。
    rows = db.execute(
        select(
            Participant.id.label("participant_id"),
            Curve.id.label("curve_id"),
            Curve.method,
            Submission.score,
        )
        .select_from(Submission)
        .join(EvaluationTask)
        .join(Participant)
        .join(Curve)
        .where(Participant.id.in_(participant_ids))
    ).all()

    curves = db.scalars(select(Curve).where(Curve.id.in_(study.curve_ids))).all()
    methods = []
    for method in study.methods:
        method_curves = [curve for curve in curves if curve.method == method]
        ratings = [row for row in rows if row.method == method]
        method_scores = [row.score for row in ratings]
        methods.append(
            MethodStatistics(
                method=method,
                curve_count=len(method_curves),
                sample_count=len({curve.sample_key for curve in method_curves}),
                rated_curve_count=len({row.curve_id for row in ratings}),
                evaluator_count=len({row.participant_id for row in ratings}),
                rating_count=len(ratings),
                mean_score=sum(method_scores) / len(method_scores) if method_scores else None,
                distribution={score: method_scores.count(score) for score in scores},
            )
        )
    user_stats = []
    for participant in participants:
        ratings = [row.score for row in rows if row.participant_id == participant.id]
        user_stats.append(
            ParticipantStatistics(
                uid=participant.uid,
                assigned_count=study.curve_count,
                completed_count=len(ratings),
                finished=len(ratings) == study.curve_count,
                mean_score=sum(ratings) / len(ratings) if ratings else None,
                distribution={score: ratings.count(score) for score in scores},
            )
        )
    return StudyStatistics(
        study_id=study.id,
        rating_scale=study.rating_scale,
        participant_count=len(participants),
        methods=methods,
        participants=user_stats,
    )
