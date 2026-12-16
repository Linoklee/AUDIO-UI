# 参与者加入研究、查看任务和提交评分。

from fastapi import APIRouter, Response

from src.auth import CurrentParticipant, Db
from src.ratings import participant_tasks, progress, submit_batch
from src.schemas import (
    JoinStudy,
    ParticipantTaskRead,
    ProgressRead,
    SessionRead,
    SubmissionBatch,
    SubmissionRead,
)
from src.studies import join_study

router = APIRouter(prefix="/api/v1")


# 加入后，CurrentParticipant 从令牌中识别参与者。
@router.post(
    "/studies/{study_id}/join",
    response_model=SessionRead,
    status_code=201,
    tags=["participant access"],
)
def join(study_id: int, data: JoinStudy, db: Db, response: Response):
    token = join_study(db, study_id, data)
    response.headers["Cache-Control"] = "no-store"
    return token


@router.get("/participant/progress", response_model=ProgressRead, tags=["participant evaluation"])
def participant_progress(participant: CurrentParticipant, db: Db):
    return progress(db, participant)


@router.get(
    "/participant/tasks",
    response_model=list[ParticipantTaskRead],
    tags=["participant evaluation"],
)
def list_participant_tasks(participant: CurrentParticipant, db: Db):
    return participant_tasks(db, participant)


@router.post(
    "/participant/ratings/batch",
    response_model=list[SubmissionRead],
    status_code=201,
    tags=["participant evaluation"],
)
def participant_rating_batch(data: SubmissionBatch, participant: CurrentParticipant, db: Db):
    return submit_batch(db, participant, data.ratings)
