# 定义数据库表结构 参与者表，任务表，评分表
from datetime import datetime

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class Curve(Base):
    __tablename__ = "curves"
    __table_args__ = (UniqueConstraint("sample_key", "method", name="uq_curve_sample_method"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    external_id: Mapped[str] = mapped_column(String(100), unique=True)
    sample_key: Mapped[str] = mapped_column(String(100), index=True)
    method: Mapped[str] = mapped_column(String(100), index=True)
    points: Mapped[list[dict]] = mapped_column(JSON)
    metrics: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)


class Rating(Base):
    """Archived v0.1 data; retained for database compatibility, without API endpoints."""

    __tablename__ = "ratings"
    __table_args__ = (
        UniqueConstraint("curve_id", "evaluator_id", name="uq_rating_curve_evaluator"),
        CheckConstraint("score >= 1 AND score <= 5", name="ck_rating_score"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    curve_id: Mapped[int] = mapped_column(ForeignKey("curves.id"), index=True)
    evaluator_id: Mapped[str] = mapped_column(String(100), index=True)
    score: Mapped[int]
    comment: Mapped[str | None] = mapped_column(String(2000))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ImputationMethod(Base):
    __tablename__ = "imputation_methods"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(String(2000), default="")


class Study(Base):
    __tablename__ = "studies"
    __table_args__ = (CheckConstraint("curve_count > 0", name="ck_study_curve_count"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    password_hash: Mapped[str] = mapped_column(String(200))
    curve_count: Mapped[int]
    methods: Mapped[list[str]] = mapped_column(JSON)
    curve_ids: Mapped[list[int]] = mapped_column(JSON)
    rating_scale: Mapped[list[dict]] = mapped_column(JSON)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Participant(Base):
    __tablename__ = "participants"
    __table_args__ = (UniqueConstraint("study_id", "uid", name="uq_participant_study_uid"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    study_id: Mapped[int] = mapped_column(ForeignKey("studies.id"), index=True)
    uid: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AccessSession(Base):
    __tablename__ = "access_sessions"
    __table_args__ = (
        CheckConstraint(
            "(role = 'manager' AND participant_id IS NULL) OR "
            "(role = 'participant' AND participant_id IS NOT NULL)",
            name="ck_access_session_role",
        ),
    )

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    role: Mapped[str] = mapped_column(String(20))
    participant_id: Mapped[int | None] = mapped_column(ForeignKey("participants.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvaluationTask(Base):
    __tablename__ = "evaluation_tasks"
    __table_args__ = (
        UniqueConstraint("participant_id", "position", name="uq_task_participant_position"),
        UniqueConstraint("participant_id", "curve_id", name="uq_task_participant_curve"),
        CheckConstraint("position > 0", name="ck_task_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    participant_id: Mapped[int] = mapped_column(ForeignKey("participants.id"), index=True)
    curve_id: Mapped[int] = mapped_column(ForeignKey("curves.id"), index=True)
    position: Mapped[int]


class Submission(Base):
    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("evaluation_tasks.id"), unique=True)
    score: Mapped[int]
    comment: Mapped[str | None] = mapped_column(String(2000))
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
