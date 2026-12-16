# 按方法汇总研究评分，查询评分和评论明细。

from statistics import mean

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models import Curve, EvaluationTask, Participant, Study, Submission
from src.schemas import MethodStatistics, StudyStatistics
from src.studies import get_study


def study_statistics(db: Session, study: Study) -> StudyStatistics:
    # 统计研究总人数和各方法的评分，未评分的参与者也计入总人数。
    participant_count = db.scalar(
        select(func.count(Participant.id)).where(Participant.study_id == study.id)
    )
    rating_rows = db.execute(
        select(Curve.method, Submission.score)
        .select_from(Submission)
        .join(EvaluationTask)
        .join(Participant)
        .join(Curve)
        .where(Participant.study_id == study.id)
    ).all()

    # 曲线数按研究选中的曲线计算，同一条曲线可以有多人的评分。
    curve_methods = db.scalars(select(Curve.method).where(Curve.id.in_(study.curve_ids))).all()
    method_stats = []
    for method in study.methods:
        method_scores = [row.score for row in rating_rows if row.method == method]
        method_stats.append(
            MethodStatistics(
                method=method,
                curve_count=curve_methods.count(method),
                rating_count=len(method_scores),
                mean_score=mean(method_scores) if method_scores else None,
            )
        )
    return StudyStatistics(
        study_id=study.id,
        rating_scale=study.rating_scale,
        participant_count=participant_count,
        methods=method_stats,
    )


def get_feedback(db: Session, study_id: int, limit: int, offset: int):
    # 查询评分和评论。总数按研究计算，分页只影响返回的明细。
    get_study(db, study_id)
    query = (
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
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    items = db.execute(query.order_by(Submission.id).offset(offset).limit(limit)).mappings().all()
    return {"total": total, "items": items}
