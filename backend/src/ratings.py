# 查询个人进度、读取盲评任务和提交评分。

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models import Curve, EvaluationTask, Participant, Study, Submission
from src.schemas import ParticipantTaskRead, ProgressRead, SubmissionWrite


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


def participant_tasks(db: Session, participant: Participant) -> list[ParticipantTaskRead]:
    # 只返回自己的任务。盲评时隐藏方法名和插补标记。
    study = db.get(Study, participant.study_id)
    # 左连接保留未评分任务，这些任务的分数、评论和提交时间为 None。
    rows = db.execute(
        select(
            EvaluationTask.id.label("task_id"),
            EvaluationTask.position,
            Curve.points,
            Submission.score,
            Submission.comment,
            Submission.submitted_at,
        )
        .select_from(EvaluationTask)
        .join(Curve, Curve.id == EvaluationTask.curve_id)
        .outerjoin(Submission, Submission.task_id == EvaluationTask.id)
        .where(EvaluationTask.participant_id == participant.id)
        .order_by(EvaluationTask.position)
    ).mappings()
    tasks = []
    for row in rows:
        task = ParticipantTaskRead(
            task_id=row["task_id"],
            position=row["position"],
            total=study.curve_count,
            points=row["points"],
            rating_scale=study.rating_scale,
            score=row["score"],
            comment=row["comment"],
            submitted_at=row["submitted_at"],
        )
        tasks.append(task)
    return tasks


def submit_batch(
    db: Session, participant: Participant, ratings: list[SubmissionWrite]
) -> list[Submission]:
    # 允许任意顺序、只提交已评分的曲线；整批通过校验后一起保存。
    db.scalar(select(Participant).where(Participant.id == participant.id).with_for_update())
    study = db.get(Study, participant.study_id)
    allowed_scores = {option["score"] for option in study.rating_scale}

    # 返回结果按请求顺序排列，只有新增评分需要写入数据库。
    result = []
    new_submissions = []
    for rating in ratings:
        task = db.get(EvaluationTask, rating.task_id)
        if task is None or task.participant_id != participant.id:
            raise HTTPException(404, "Task not found")
        if rating.score not in allowed_scores:
            raise HTTPException(422, "Score is not part of this study's rating scale")
        existing = db.scalar(select(Submission).where(Submission.task_id == rating.task_id))
        if existing is None:
            submission = Submission(
                task_id=rating.task_id,
                score=rating.score,
                comment=rating.comment,
            )
            new_submissions.append(submission)
            result.append(submission)
            continue

        if existing.score != rating.score or existing.comment != rating.comment:
            raise HTTPException(409, "Submitted ratings are final; no changes saved")
        # 网络重试相同内容时返回原结果，不重复写入。
        result.append(existing)

    db.add_all(new_submissions)
    db.commit()
    return result
