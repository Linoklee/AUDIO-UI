#定义api输入输出结构，评分请求需要哪些字段，返回什么数据

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictInt


class APIModel(BaseModel):
    # 允许把数据库对象转换成接口返回数据。
    model_config = ConfigDict(from_attributes=True)


class Point(APIModel):
    frequency_hz: float = Field(gt=0)
    value_db: float | None
    origin: Literal["measured", "missing", "imputed"]


class CurveImport(APIModel):
    external_id: str
    sample_key: str
    method: str
    points: list[Point] = Field(min_length=1)
    metrics: dict[str, float] = Field(default_factory=dict)


class CurveRead(CurveImport):
    id: int


class CurvePage(APIModel):
    total: int
    items: list[CurveRead]


class PasswordInput(APIModel):
    password: SecretStr = Field(min_length=1)


class JoinStudy(PasswordInput):
    uid: str = Field(min_length=1, max_length=100)


class MethodDefinition(APIModel):
    key: str
    display_name: str
    description: str = ""


class MethodPackage(APIModel):
    method: MethodDefinition
    curves: list[CurveImport] = Field(min_length=1)


class ScaleOption(APIModel):
    score: StrictInt
    label: str


class StudyConfig(APIModel):
    title: str = Field(min_length=1)
    curve_count: int = Field(gt=0)
    methods: list[str] = Field(min_length=1)
    rating_scale: list[ScaleOption] = Field(min_length=2)


class StudyCreate(StudyConfig):
    password: SecretStr = Field(min_length=1)


class StudyRead(StudyConfig):
    id: int
    curve_ids: list[int]
    started_at: datetime | None


class SessionRead(APIModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    uid: str | None = None
    study_id: int | None = None


class ProgressRead(APIModel):
    study_id: int
    title: str
    uid: str
    total: int
    completed: int
    finished: bool
    rating_scale: list[ScaleOption]


class TaskRead(APIModel):
    task_id: int
    position: int
    total: int
    points: list[Point]
    rating_scale: list[ScaleOption]

#规定前端可以提交什么
class SubmissionWrite(APIModel):
    task_id: int
    score: StrictInt
    comment: str | None = None


class SubmissionRead(APIModel):
    task_id: int
    score: int
    submitted_at: datetime


class MethodStatistics(APIModel):
    method: str
    curve_count: int
    sample_count: int
    rated_curve_count: int
    evaluator_count: int
    rating_count: int
    mean_score: float | None
    distribution: dict[int, int]


class ParticipantStatistics(APIModel):
    uid: str
    assigned_count: int
    completed_count: int
    finished: bool
    mean_score: float | None
    distribution: dict[int, int]


class StudyStatistics(APIModel):
    study_id: int
    rating_scale: list[ScaleOption]
    participant_count: int
    methods: list[MethodStatistics]
    participants: list[ParticipantStatistics]


class FeedbackRead(APIModel):
    uid: str
    task_id: int
    external_id: str
    method: str
    score: int
    comment: str | None
    submitted_at: datetime


class FeedbackPage(APIModel):
    total: int
    items: list[FeedbackRead]
